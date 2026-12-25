"""STEP 3 - ONE COMMON ANSWER FORMAT, A CHECKER, AND THE MEASUREMENTS
=================================================================
Every router returns a `Routed` object. The checker then REPLAYS the routed circuit
itself. It never trusts what a router says about its own answer.
"""
import math
from dataclasses import dataclass, field

import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from .circuits import gate_list


@dataclass
class Routed:
    circuit: QuantumCircuit   # the circuit on PHYSICAL qubits, with the added SWAPs
    initial_layout: list      # initial_layout[v] = physical qubit where logical v starts
    method: str = ""
    seconds: float = 0.0
    info: dict = field(default_factory=dict)


# ------------------------------------------------------------------------ CHECKER
def _same_angles(a, b):
    """Angles are equal if they differ by a multiple of 2*pi (only a global phase)."""
    return len(a) == len(b) and all(
        abs(math.remainder(x - y, 2 * math.pi)) < 1e-7 for x, y in zip(a, b))


def check(original, routed, chip):
    """Replay the routed circuit. Raise an error if ANYTHING is wrong.

    Returns the final layout (where each logical qubit ends up), as found by the replay.
    """
    n = original.num_qubits
    layout = list(routed.initial_layout)
    if len(layout) != n or len(set(layout)) != n or not all(0 <= p < chip.n for p in layout):
        raise AssertionError(f"invalid initial layout {layout}")
    if routed.circuit.num_qubits != chip.n:
        raise AssertionError("the routed circuit must have one wire per physical qubit")

    who = {p: v for v, p in enumerate(layout)}   # who[Q] = logical qubit now sitting on Q
    # todo[v] = the original gates on logical qubit v, still waiting, in order.
    gates = gate_list(original)
    todo = [[] for _ in range(n)]
    for i, (_, _, qubits) in enumerate(gates):
        for v in qubits:
            todo[v].append(i)
    position = [0] * n                            # how far we are along each todo list

    for inst in routed.circuit.data:
        name = inst.operation.name
        phys = [routed.circuit.find_bit(q).index for q in inst.qubits]

        # Rule 1: every two-qubit operation must use a real connection.
        for a, b in zip(phys, phys[1:]):
            if not chip.connected(a, b):
                raise AssertionError(f"{name} on Q{a},Q{b}, which are not connected")

        # A SWAP does no computing. It only changes who sits where.
        if name == "swap":
            a, b = phys
            va, vb = who.pop(a, None), who.pop(b, None)
            if vb is not None:
                who[a] = vb
            if va is not None:
                who[b] = va
            continue

        # Rule 2: it must be the NEXT waiting gate on every qubit it touches.
        if any(p not in who for p in phys):
            raise AssertionError(f"{name} acts on an empty physical qubit {phys}")
        logical = tuple(who[p] for p in phys)
        nxt = {todo[v][position[v]] if position[v] < len(todo[v]) else None for v in logical}
        if len(nxt) != 1 or None in nxt:
            raise AssertionError(f"{name} on logical {logical} is out of order")
        want_name, want_angles, want_qubits = gates[nxt.pop()]
        angles = tuple(float(p) for p in inst.operation.params)
        if (name, logical) != (want_name, want_qubits) or not _same_angles(angles, want_angles):
            raise AssertionError(f"expected {want_name}{want_qubits}, found {name}{logical}")
        for v in logical:
            position[v] += 1

    # Rule 3: nothing may be left over.
    if any(position[v] != len(todo[v]) for v in range(n)):
        raise AssertionError("some original gates are missing")
    where = {v: p for p, v in who.items()}
    return [where[v] for v in range(n)]


def check_quantum_state(original, routed, chip, seed=0):
    """An INDEPENDENT second check using quantum mechanics (small chips only).

    Give both circuits the same random input state. If routing is right, the outputs
    are identical once we account for where each qubit ended up.
    """
    final_layout = check(original, routed, chip)
    N = chip.n
    rng = np.random.default_rng(seed)
    angles = rng.uniform(0, 2 * np.pi, size=(original.num_qubits, 2))

    def with_input(body, places):
        """Random rotation on each logical qubit (at its place), then the circuit."""
        qc = QuantumCircuit(N)
        for v, p in enumerate(places):
            qc.ry(angles[v, 0], p)
            qc.rz(angles[v, 1], p)
        return qc.compose(body, qubits=range(body.num_qubits))

    # Routed: qubit v enters at initial_layout[v] and leaves at final_layout[v].
    got = Statevector(with_input(routed.circuit, routed.initial_layout)).data
    # Expected: place the original circuit directly on the FINAL positions.
    placed = QuantumCircuit(N).compose(original, qubits=final_layout)
    want = Statevector(with_input(placed, final_layout)).data
    overlap = abs(np.vdot(want, got))             # 1 means "same state"
    if abs(overlap - 1) > 1e-6:
        raise AssertionError(f"different quantum state (overlap {overlap:.6f})")
    return final_layout


# ------------------------------------------------------------------- MEASUREMENTS
def two_qubit_depth(circuit):
    """Number of time steps, counting only CNOTs. A SWAP counts as 3 CNOTs in a
    row. Gates on different qubits can share a time step."""
    free_at = [0] * circuit.num_qubits            # when each qubit is next free
    for inst in circuit.data:
        q = [circuit.find_bit(x).index for x in inst.qubits]
        name = inst.operation.name
        if len(q) == 2:
            a, b = q
            steps = 3 if name == "swap" else 1
            free_at[a] = free_at[b] = max(free_at[a], free_at[b]) + steps
    return max(free_at, default=0)


def measure(original, routed):
    """All numbers we compare. Call this only after check() has passed."""
    swaps = routed.circuit.count_ops().get("swap", 0)
    cx_before = original.count_ops().get("cx", 0)
    added = 3 * swaps                         # one SWAP = 3 CNOTs
    return {
        "added_2q_gates": added,                  # main number: extra CNOTs
        "swaps": swaps,
        "cx_before": cx_before,
        "total_2q_gates": cx_before + added,
        "depth_2q": two_qubit_depth(routed.circuit),
        "depth_2q_before": two_qubit_depth(original),
        "seconds": routed.seconds,
    }


def summary(original, routed):
    m = measure(original, routed)
    return (f"{routed.method:<22} SWAPs={m['swaps']:<3} "
            f"added 2q gates={m['added_2q_gates']:<4} total 2q gates={m['total_2q_gates']:<4} "
            f"2q depth={m['depth_2q']} (was {m['depth_2q_before']})")
