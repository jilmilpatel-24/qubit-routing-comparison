"""STEP 4 - SABRE, WRITTEN FROM THE PAPER
======================================
Paper: Li, Ding, Xie, "Tackling the Qubit Mapping Problem for NISQ-Era Quantum
Devices", arXiv 1809.02573 (the PDF in this folder).

The whole idea in five lines:
    1. Run every waiting gate whose two qubits are already neighbours.
    2. If none can run, list the SWAPs that touch a waiting gate.
    3. Score each SWAP: how close does it bring the gates that are waiting now (F),
       and the gates that come soon after (E)?
    4. Do the SWAP with the LOWEST score. Go back to 1.
    5. Repeat forwards, backwards, forwards to also find a good starting layout.

The two SABRE versions we compare are this same code with different SETTINGS (see
VARIANTS), so any difference between them comes from the settings and nothing else.
"""
import time
from dataclasses import dataclass

import numpy as np
from qiskit import QuantumCircuit

from .circuits import gate_list
from .result import Routed


@dataclass(frozen=True)
class Settings:
    lookahead_size: int = 20      # |E|: how many upcoming gates to look at (paper: 20)
    lookahead_weight: float = 0.5 # W: importance of E compared with F (paper: 0.5)
    delta: float = 0.001          # penalty for swapping the same qubit again (paper: 0.001)
    decay_reset: int = 5          # forget the penalties after this many SWAPs (paper: 5)
    gamma: float = 1.0            # discount: a gate d steps ahead counts gamma**d (1 = off)
    patience: float = 10          # safety net after patience*N useless SWAPs (our addition)


VARIANTS = {
    # Equation 2 of the paper, with the paper's own numbers.
    "SABRE (paper)": Settings(),
    # Our research question: look much further ahead (100 gates, not 20), but let far gates
    # count less. The formula gamma**depth and the value 0.9 follow Eq. 2 of dSABRE (arXiv
    # 2605.21960). dSABRE itself is for several chips joined together; here only its
    # lookahead formula is used, on one chip.
    "SABRE discounted": Settings(lookahead_size=100, gamma=0.9),
}


# ------------------------------------------------------------- WHO WAITS FOR WHOM
class Dependencies:
    """The circuit as a graph (DAG): an arrow i -> j means gate j must wait for gate i.

    Only two-qubit gates are kept. One-qubit gates never need a SWAP; they are put back
    at the end by build_circuit().
    """

    def __init__(self, pairs):
        self.pairs = pairs                               # pairs[i] = (q, q') of gate i
        self.successors = [[] for _ in pairs]            # gates directly after gate i
        self.num_waiting_for = [0] * len(pairs)          # gates directly before gate i
        last_gate_on = {}
        for i, pair in enumerate(pairs):
            # A set, because the same earlier gate may be the last one on BOTH qubits.
            for before in {last_gate_on[q] for q in pair if q in last_gate_on}:
                self.successors[before].append(i)
                self.num_waiting_for[i] += 1
            for q in pair:
                last_gate_on[q] = i

    def first_front_layer(self):
        """F at the start: the gates that wait for nobody."""
        return [i for i, k in enumerate(self.num_waiting_for) if k == 0]


def extended_set(dag, front, waiting_for, size):
    """E: the closest gates after the front layer F, as a list of (gate, depth).

    We peel the circuit in layers. depth 1 = could run right after F, depth 2 = after
    those, and so on, until we have `size` gates.
    """
    found = []
    waiting = {}                  # private copy of the counts, only where we touch them
    layer, depth = front, 0
    while layer and len(found) < size:
        depth += 1
        next_layer = []
        for gate in layer:
            for s in dag.successors[gate]:
                waiting[s] = waiting.get(s, waiting_for[s]) - 1
                if waiting[s] == 0:
                    next_layer.append(s)
        found += [(g, depth) for g in next_layer]
        layer = next_layer
    return found[:size]


# ---------------------------------------------------------- ONE PASS (ALGORITHM 1)
def one_pass(dag, chip, start, settings, rng, trace=None):
    """Route once from a fixed starting layout.

    `start[q]` = physical qubit where q sits. It must cover ALL physical qubits: if the
    circuit is smaller than the chip, the extra numbers are empty "dummy" qubits.

    Returns (steps, final layout). `steps` is the routed program in order:
        ("gate", i)        run two-qubit gate number i
        ("swap", Qa, Qb)   exchange whatever sits on physical qubits Qa and Qb
    """
    D, N = chip.distance, chip.n
    pos = list(start)                      # pos[q] = Q      (the mapping "pi" in the paper)
    who = [0] * N                          # who[Q] = q      (the inverse, "pi^-1")
    for q, Q in enumerate(pos):
        who[Q] = q

    waiting_for = list(dag.num_waiting_for)
    front = dag.first_front_layer()        # F
    decay = [1.0] * N                      # one penalty per logical qubit
    steps = []
    swaps_in_a_row = 0                     # SWAPs since the last gate ran

    def swap(Qa, Qb):
        qa, qb = who[Qa], who[Qb]
        who[Qa], who[Qb] = qb, qa
        pos[qa], pos[qb] = Qb, Qa

    while front:                                                    # line 1
        # ---- Can any waiting gate run right now? (lines 2-16)
        ready = [g for g in front if D[pos[dag.pairs[g][0]]][pos[dag.pairs[g][1]]] == 1]
        if ready:
            for g in ready:
                front.remove(g)
                steps.append(("gate", g))
                if trace:
                    trace(f"  run gate {g}: CNOT q{dag.pairs[g][0]},q{dag.pairs[g][1]}")
                for s in dag.successors[g]:
                    waiting_for[s] -= 1
                    if waiting_for[s] == 0:                         # nothing left before it
                        front.append(s)
            decay = [1.0] * N              # paper: reset after a CNOT is executed
            swaps_in_a_row = 0
            continue

        # ---- Safety net (NOT in the paper). Rarely, SABRE can swap back and forth for
        # ever. After patience*N useless SWAPs we undo them and walk the closest pair
        # of waiting qubits together along a shortest path.
        if swaps_in_a_row >= settings.patience * N:
            useless = len(steps) - swaps_in_a_row        # where the useless SWAPs begin
            for _, Qa, Qb in reversed(steps[useless:]):
                swap(Qa, Qb)                             # a SWAP undoes itself
            del steps[useless:]
            a, b = min((dag.pairs[g] for g in front), key=lambda p: D[pos[p[0]]][pos[p[1]]])
            while D[pos[a]][pos[b]] > 1:
                here = pos[a]
                step = min(chip.neighbours[here], key=lambda Q: D[Q][pos[b]])
                swap(here, step)
                steps.append(("swap", here, step))
            swaps_in_a_row = 0
            decay = [1.0] * N
            if trace:
                trace("  safety net used")
            continue

        # ---- List the useful SWAPs: every connection touching a waiting qubit (line 19)
        candidates = sorted({(min(pos[q], Q), max(pos[q], Q))
                             for g in front for q in dag.pairs[g]
                             for Q in chip.neighbours[pos[q]]})

        # ---- Score each one with Equation 2 (lines 20-23)
        F = [dag.pairs[g] for g in front]
        E = [(dag.pairs[g], settings.gamma ** depth) for g, depth in
             extended_set(dag, front, waiting_for, settings.lookahead_size)]
        scores = []
        for Qa, Qb in candidates:
            swap(Qa, Qb)                                            # try it ...
            now = sum(D[pos[a]][pos[b]] for a, b in F) / len(F)
            soon = sum(w * D[pos[a]][pos[b]] for (a, b), w in E) / len(E) if E else 0.0
            swap(Qa, Qb)                                            # ... and take it back
            penalty = max(decay[who[Qa]], decay[who[Qb]])
            scores.append(penalty * (now + settings.lookahead_weight * soon))

        # ---- Take the lowest score; if several are equal, pick one at random (line 24)
        best = min(scores)
        ties = [i for i, s in enumerate(scores) if s <= best + 1e-10]
        choice = candidates[ties[rng.integers(len(ties))]]
        if trace:
            trace(f"  stuck. waiting now F={F}, coming soon E={[p for p, _ in E]}")
            for c, s in sorted(zip(candidates, scores), key=lambda t: t[1]):
                mark = "   <-- chosen" if c == choice else ""
                trace(f"     SWAP Q{c[0]},Q{c[1]}  score {s:.4f}{mark}")

        # ---- Do it (line 25), and make its two qubits slightly less attractive
        swap(*choice)
        steps.append(("swap", *choice))
        swaps_in_a_row += 1
        if swaps_in_a_row % settings.decay_reset == 0:
            decay = [1.0] * N
        else:
            for Q in choice:
                decay[who[Q]] += settings.delta

    return steps, pos


def count_swaps(steps):
    return sum(1 for s in steps if s[0] == "swap")


# --------------------------------------------------------- PUT THE CIRCUIT TOGETHER
def build_circuit(original, chip, start, steps):
    """Turn the list of steps into a real circuit, with the one-qubit gates put back."""
    gates = gate_list(original)
    two_qubit = [i for i, g in enumerate(gates) if len(g[2]) == 2]
    todo = [[] for _ in range(original.num_qubits)]      # gates on each qubit, in order
    for i, (_, _, qubits) in enumerate(gates):
        for q in qubits:
            todo[q].append(i)
    done = [0] * original.num_qubits
    pos = list(start)
    who = {Q: q for q, Q in enumerate(pos)}
    out = QuantumCircuit(chip.n)

    def one_qubit_gates(q):
        """Write the one-qubit gates on q that come before its next two-qubit gate."""
        while done[q] < len(todo[q]) and len(gates[todo[q][done[q]]][2]) == 1:
            name, angles, _ = gates[todo[q][done[q]]]
            getattr(out, name)(*angles, pos[q])          # for example out.rz(angle, Q)
            done[q] += 1

    for step in steps:
        if step[0] == "swap":
            _, Qa, Qb = step
            out.swap(Qa, Qb)
            qa, qb = who[Qa], who[Qb]
            who[Qa], who[Qb], pos[qa], pos[qb] = qb, qa, Qb, Qa
        else:
            a, b = gates[two_qubit[step[1]]][2]
            one_qubit_gates(a)
            one_qubit_gates(b)
            out.cx(pos[a], pos[b])
            done[a] += 1
            done[b] += 1
    for q in range(original.num_qubits):
        one_qubit_gates(q)
    return out


# ------------------------------------------------------------- THE TWO WAYS TO RUN IT
def _pairs(circuit):
    return [g[2] for g in gate_list(circuit) if len(g[2]) == 2]


def _fill(layout, chip):
    """Give the empty physical qubits a dummy logical number, so every place is taken."""
    used = set(layout)
    return list(layout) + [Q for Q in range(chip.n) if Q not in used]


def route_from(circuit, chip, layout, variant="SABRE (paper)", seed=0, trace=None):
    """ROUTING ONLY: the starting layout is given and may not be changed."""
    t = time.perf_counter()
    start = _fill(layout, chip)
    steps, _ = one_pass(Dependencies(_pairs(circuit)), chip, start, VARIANTS[variant],
                        np.random.default_rng(seed), trace)
    out = build_circuit(circuit, chip, start, steps)
    return Routed(out, start[:circuit.num_qubits], variant, time.perf_counter() - t)


def sabre(circuit, chip, variant="SABRE (paper)", seed=0, trials=5):
    """FULL SABRE: also find the starting layout (Section IV-C2 of the paper).

    One trial = random layout -> forwards -> backwards -> forwards. A circuit read
    backwards needs the same pairs of qubits, so the layout at the END of a backwards
    pass is a good START for the real circuit. The paper keeps the best of 5 trials.
    """
    t = time.perf_counter()
    rng = np.random.default_rng(seed)
    settings = VARIANTS[variant]
    pairs = _pairs(circuit)
    forwards, backwards = Dependencies(pairs), Dependencies(pairs[::-1])
    best = None
    for _ in range(trials):
        layout = [int(Q) for Q in rng.permutation(chip.n)]
        _, layout = one_pass(forwards, chip, layout, settings, rng)
        _, layout = one_pass(backwards, chip, layout, settings, rng)
        steps, _ = one_pass(forwards, chip, layout, settings, rng)
        if best is None or count_swaps(steps) < count_swaps(best[1]):
            best = (layout, steps)
    start, steps = best
    out = build_circuit(circuit, chip, start, steps)
    return Routed(out, start[:circuit.num_qubits], variant, time.perf_counter() - t,
                  {"trials": trials})
