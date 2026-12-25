"""STEP 1 - THE CHIP
=================
A quantum chip is a graph: dots are physical qubits, lines are connections.
A two-qubit gate can only run on two qubits joined by a line.

Naming used in the whole project (same as the SABRE paper):
    q0, q1, ...  LOGICAL qubits  = the qubits written in the circuit
    Q0, Q1, ...  PHYSICAL qubits = the real qubits on the chip
"""
import networkx as nx
import numpy as np


class Chip:
    """Connections of a chip, plus the distance between every pair of qubits."""

    def __init__(self, name, num_qubits, edges):
        self.name = name
        self.n = num_qubits
        # Store each connection once, smaller number first. We treat connections
        # as two-way: a CNOT may point in either direction.
        self.edges = sorted({(min(a, b), max(a, b)) for a, b in edges})
        # neighbours[Q] = all physical qubits directly connected to Q
        self.neighbours = [[] for _ in range(num_qubits)]
        for a, b in self.edges:
            self.neighbours[a].append(b)
            self.neighbours[b].append(a)
        self.distance = self._floyd_warshall()

    def _floyd_warshall(self):
        """Distance matrix D: D[i][j] = fewest connections between Qi and Qj.

        This is the algorithm named in the SABRE paper (Section IV-A).
        Start with: 0 to itself, 1 to a neighbour, infinity to everything else.
        Then ask, for every qubit k: "is going through k shorter?"
        """
        D = np.full((self.n, self.n), np.inf)
        np.fill_diagonal(D, 0)
        for a, b in self.edges:
            D[a, b] = D[b, a] = 1
        for k in range(self.n):
            # D[:, k] + D[k, :] = length of every path i -> k -> j
            D = np.minimum(D, D[:, k, None] + D[None, k, :])
        if np.isinf(D).any():
            raise ValueError("the chip is not connected, so some gates could never run")
        # Plain Python integers are faster to read one at a time than numpy.
        return D.astype(int).tolist()

    def connected(self, a, b):
        return self.distance[a][b] == 1

    def __repr__(self):
        return f"Chip({self.name}, {self.n} qubits, {len(self.edges)} connections)"


def line(n):
    """Q0 - Q1 - Q2 - ... : the hardest layout, each qubit has at most 2 neighbours."""
    return Chip(f"line{n}", n, [(i, i + 1) for i in range(n - 1)])


def grid(rows, cols):
    """A rows x cols square grid. Qubits are numbered row by row."""
    edges = []
    for r in range(rows):
        for c in range(cols):
            q = r * cols + c
            if c + 1 < cols:
                edges.append((q, q + 1))      # connection to the right
            if r + 1 < rows:
                edges.append((q, q + cols))   # connection downwards
    return Chip(f"grid{rows}x{cols}", rows * cols, edges)


def heavy_hex():
    """A 19-qubit piece of heavy-hex, the pattern used by IBM chips.

    The connection list comes from Qiskit (code distance 3), so it is not hand-typed.
    """
    from qiskit.transpiler import CouplingMap

    cmap = CouplingMap.from_heavy_hex(3)
    return Chip("heavyhex19", cmap.size(), cmap.get_edges())


def as_networkx(chip):
    """The same graph as a networkx object (used only to double-check in the tests)."""
    g = nx.Graph()
    g.add_nodes_from(range(chip.n))
    g.add_edges_from(chip.edges)
    return g
