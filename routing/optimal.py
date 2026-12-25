"""STEP 6 - THE BEST POSSIBLE ANSWER (small circuits only)
=======================================================
All other methods make good guesses. This one PROVES the smallest number of SWAPs, so we
can say how far the others are from perfect. The price: it is only possible for small
circuits (here 5 qubits).

Idea, following OLSQ2 (Lin, Kimko, Tan, Bjorner, Cong, DAC 2023): do not search for a
routing step by step. Describe what a correct routing IS as yes/no statements, and let a
solver (Z3) find values that make them all true.

This is our own small version of that idea, not the OLSQ2 authors' program.

We cut the routed program into blocks with exactly one SWAP between two blocks:

    block 0  --SWAP-->  block 1  --SWAP-->  block 2  ...

With S SWAPs there are S+1 blocks. We ask "is it possible with S = 0?", then 1, then 2...
The first "yes" is the minimum, because every smaller number was proven impossible.
"""
import time

import z3

from .result import Routed
from .sabre import Dependencies, _fill, _pairs, build_circuit


def _ask(pairs, n, chip, S, ms_left):
    """Can the circuit be routed with exactly S SWAPs? Returns (answer, layout, steps)."""
    solver = z3.Solver()
    solver.set("timeout", max(1, int(ms_left)))
    blocks = range(S + 1)
    # at[b][v][p]  : in block b, logical qubit v sits on physical qubit p
    at = [[[z3.Bool(f"at_{b}_{v}_{p}") for p in range(chip.n)] for v in range(n)]
          for b in blocks]
    # sw[b][e]     : the SWAP between block b and b+1 is on connection e
    sw = [[z3.Bool(f"sw_{b}_{e}") for e in range(len(chip.edges))] for b in range(S)]
    # run[i][b]    : gate i runs in block b
    run = [[z3.Bool(f"run_{i}_{b}") for b in blocks] for i in range(len(pairs))]

    def exactly_one(xs):
        solver.add(z3.PbEq([(x, 1) for x in xs], 1))

    # Statement 1: each logical qubit is in one place; no place holds two of them.
    for b in blocks:
        for v in range(n):
            exactly_one(at[b][v])
        for p in range(chip.n):
            solver.add(z3.PbLe([(at[b][v][p], 1) for v in range(n)], 1))

    # Statement 2: one SWAP between blocks. It moves the two qubits on it, nothing else.
    for b in range(S):
        exactly_one(sw[b])
        for e, (x, y) in enumerate(chip.edges):
            for v in range(n):
                solver.add(z3.Implies(sw[b][e], at[b + 1][v][y] == at[b][v][x]))
                solver.add(z3.Implies(sw[b][e], at[b + 1][v][x] == at[b][v][y]))
                for p in range(chip.n):
                    if p not in (x, y):
                        solver.add(z3.Implies(sw[b][e], at[b + 1][v][p] == at[b][v][p]))

    # Statement 3: each gate runs once, in a block where its qubits are neighbours.
    for i, (u, v) in enumerate(pairs):
        exactly_one(run[i])
        for b in blocks:
            for p in range(chip.n):
                solver.add(z3.Implies(z3.And(run[i][b], at[b][u][p]),
                                      z3.Or([at[b][v][q] for q in chip.neighbours[p]])))

    # Statement 4: the order of the circuit is kept. If j waits for i, then i is in the
    # same block as j or an earlier one.
    dag = Dependencies(pairs)
    for i, successors in enumerate(dag.successors):
        for j in successors:
            for b in blocks:
                solver.add(z3.Implies(run[j][b], z3.Or(run[i][:b + 1])))

    answer = solver.check()
    if answer != z3.sat:
        return answer, None, None
    m = solver.model()

    def true(x):
        return z3.is_true(m.eval(x, model_completion=True))

    layout = [next(p for p in range(chip.n) if true(at[0][v][p])) for v in range(n)]
    steps = []
    for b in blocks:
        # Inside a block, the original order is always a correct order.
        steps += [("gate", i) for i in range(len(pairs)) if true(run[i][b])]
        if b < S:
            steps.append(("swap", *next(e for k, e in enumerate(chip.edges) if true(sw[b][k]))))
    return answer, layout, steps


def optimal(circuit, chip, time_limit=300, max_swaps=50):
    """Fewest possible SWAPs, starting layout included. None if time runs out."""
    t = time.perf_counter()
    pairs = _pairs(circuit)
    for S in range(max_swaps + 1):
        left = time_limit - (time.perf_counter() - t)
        if left <= 0:
            return None
        answer, layout, steps = _ask(pairs, circuit.num_qubits, chip, S, left * 1000)
        if answer == z3.sat:
            out = build_circuit(circuit, chip, _fill(layout, chip), steps)
            return Routed(out, layout, "Optimal (exact)", time.perf_counter() - t)
        if answer == z3.unknown:
            return None               # ran out of time: we may NOT claim an optimum
    return None


def fewest_by_brute_force(circuit, chip, max_added=50):
    """The same minimum found in a completely different way, to double-check the solver.

    Start from EVERY possible layout at once. In each round, add one more SWAP in every
    possible way and keep all situations (layout, gates already run). Running a gate as
    soon as possible never hurts, so we always do. The first round in which some
    situation is finished gives the minimum. Only the number is returned.
    """
    from itertools import permutations

    pairs = _pairs(circuit)
    n = circuit.num_qubits
    todo = [[i for i, p in enumerate(pairs) if v in p] for v in range(n)]

    def waiting(done):
        """Gates that are next in line on BOTH of their qubits."""
        nxt = [todo[v][done[v]] if done[v] < len(todo[v]) else None for v in range(n)]
        return [nxt[v] for v in range(n)
                if nxt[v] is not None and pairs[nxt[v]][0] == v
                and nxt[pairs[nxt[v]][1]] == nxt[v]]

    def after_gate(done, i):
        return tuple(d + (v in pairs[i]) for v, d in enumerate(done))

    def run_all(layout, done):
        while True:
            ready = [i for i in waiting(done)
                     if chip.connected(layout[pairs[i][0]], layout[pairs[i][1]])]
            if not ready:
                return done
            for i in ready:
                done = after_gate(done, i)

    finished = tuple(len(t) for t in todo)
    now = {(L, run_all(L, (0,) * n)) for L in permutations(range(chip.n), n)}
    seen = set(now)
    for added in range(max_added + 1):
        if any(done == finished for _, done in now):
            return added
        following = set()
        for L, done in now:
            for x, y in chip.edges:                          # add one SWAP
                L2 = tuple(y if p == x else x if p == y else p for p in L)
                following.add((L2, run_all(L2, done)))
        now = following - seen
        seen |= now
    return None
