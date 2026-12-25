"""STEP 2 - THE CIRCUITS
=====================
Every circuit uses only four gates: h, rz, rx (one qubit) and cx (= CNOT, two qubits).
Using one small gate set for everything means every router gets exactly the same input.

No circuit here contains a SWAP gate. So every SWAP we see after routing was added
by the router, and counting them is safe.
"""
import networkx as nx
import numpy as np
from qiskit import QuantumCircuit


def _controlled_phase(qc, angle, a, b):
    """Controlled-phase gate from 2 CNOTs and 3 rz (exact up to a global phase,
    which has no physical effect)."""
    qc.rz(angle / 2, a)
    qc.cx(a, b)
    qc.rz(-angle / 2, b)
    qc.cx(a, b)
    qc.rz(angle / 2, b)


def qft(n):
    """Quantum Fourier Transform: EVERY pair of qubits interacts (2 CNOTs per pair).

    The textbook QFT ends by reversing the qubit order with SWAPs. We leave that out,
    as is common in routing studies: it is only a relabelling of the outputs.
    """
    qc = QuantumCircuit(n, name=f"qft{n}")
    for target in reversed(range(n)):
        qc.h(target)
        for control in reversed(range(target)):
            _controlled_phase(qc, np.pi / 2 ** (target - control), control, target)
    return qc


def qaoa(n, layers=1, seed=0):
    """QAOA for MaxCut on a random graph where each qubit has 3 partners.

    Only the partners interact, so this circuit is SPARSE (unlike the QFT).
    With layers=2 the same pairs interact twice, so it is also REPETITIVE.
    """
    rng = np.random.default_rng(seed)
    graph = nx.random_regular_graph(3, n, seed=seed)
    pairs = sorted(tuple(sorted(e)) for e in graph.edges())
    qc = QuantumCircuit(n, name=f"qaoa{n}_p{layers}_s{seed}")
    qc.h(range(n))
    for _ in range(layers):
        gamma, beta = rng.uniform(0, np.pi, size=2)
        for a, b in pairs:
            qc.cx(a, b)
            qc.rz(2 * gamma, b)
            qc.cx(a, b)
        qc.rx(2 * beta, range(n))
    return qc


def random_circuit(n, num_cx, seed=0):
    """num_cx CNOTs on random pairs, with a random rotation on each qubit after each CNOT."""
    rng = np.random.default_rng(seed)
    # Draw again in the rare case that some qubit gets no CNOT at all, because an
    # unused qubit would make the circuit smaller than its name says.
    while True:
        pairs = [rng.choice(n, size=2, replace=False) for _ in range(num_cx)]
        if len({int(q) for pair in pairs for q in pair}) == n:
            break
        if 2 * num_cx < n:
            raise ValueError("too few CNOTs to use every qubit")
    qc = QuantumCircuit(n, name=f"random{n}_{num_cx}_s{seed}")
    for a, b in pairs:
        qc.cx(int(a), int(b))
        qc.rx(float(rng.uniform(0, 2 * np.pi)), int(a))
        qc.rz(float(rng.uniform(0, 2 * np.pi)), int(b))
    return qc


def example():
    """The tiny 4-qubit circuit used to explain every step."""
    qc = QuantumCircuit(4, name="example")
    qc.h(0)
    for a, b in [(0, 1), (0, 2), (1, 3), (0, 3), (2, 3), (0, 2)]:
        qc.cx(a, b)
    return qc


def gate_list(circuit):
    """Turn a Qiskit circuit into a simple list: (name, angles, qubit numbers)."""
    out = []
    for inst in circuit.data:
        name = inst.operation.name
        if name not in ("h", "rz", "rx", "cx"):
            raise ValueError(f"unexpected gate '{name}': only h, rz, rx and cx are allowed")
        qubits = tuple(circuit.find_bit(q).index for q in inst.qubits)
        out.append((name, tuple(float(p) for p in inst.operation.params), qubits))
    return out
