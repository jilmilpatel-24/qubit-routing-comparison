"""STEP 5 - THE PUBLISHED TOOLS: LightSABRE AND QMAP
===============================================
For these two we call the software written by the authors themselves, not our own copy.
A fair comparison must use the real tool: a home-made copy could be worse than the
original, and then we would be reporting our mistakes as theirs.

Each function only translates our circuit in and the answer back out.
"""
import time

from qiskit import QuantumCircuit
from qiskit.transpiler import CouplingMap, PassManager

from .result import Routed


# ------------------------------------------------------------ LightSABRE (in Qiskit)
def _two_way(chip):
    """Qiskit and QMAP want every connection written in both directions."""
    return [e for a, b in chip.edges for e in ((a, b), (b, a))]


def lightsabre(circuit, chip, seed=0, trials=5):
    """LightSABRE (Zou, Treinish, Hartman, Ivrii, Lishman, arXiv 2409.08368).

    trials=5, max_iterations=1 and swap_trials=1 ask for the same effort as our sabre():
    5 starts, each forwards, backwards, forwards. (Qiskit may add a few starting layouts
    of its own to the random ones.) People normally run it with more trials, so its
    best possible results are better than the ones shown here.
    """
    from qiskit.transpiler.passes import SabreLayout

    t = time.perf_counter()
    pm = PassManager([SabreLayout(CouplingMap(_two_way(chip)), seed=seed, max_iterations=1,
                                  layout_trials=trials, swap_trials=1)])
    out = pm.run(circuit)
    seconds = time.perf_counter() - t
    # The pass records which physical qubit each circuit qubit was given.
    layout = pm.property_set["layout"]
    start = [layout[q] for q in circuit.qubits]
    return Routed(_plain(out), start, "LightSABRE", seconds, {"trials": trials})


def lightsabre_route_from(circuit, chip, layout, seed=0):
    """LightSABRE, routing only: the starting layout is given."""
    from qiskit.transpiler.passes import SabreSwap

    placed = QuantumCircuit(chip.n).compose(circuit, qubits=layout)
    t = time.perf_counter()
    pm = PassManager([SabreSwap(CouplingMap(_two_way(chip)), heuristic="decay",
                                seed=seed, trials=1)])
    out = pm.run(placed)
    return Routed(_plain(out), list(layout), "LightSABRE", time.perf_counter() - t)


def _plain(circuit):
    """Copy the gates into a simple circuit with one numbered wire per physical qubit."""
    out = QuantumCircuit(circuit.num_qubits)
    for inst in circuit.data:
        out.append(inst.operation, [circuit.find_bit(q).index for q in inst.qubits])
    return out


# ------------------------------------------------------------------------ QMAP (A*)
def qmap(circuit, chip, seed=None):
    """QMAP's heuristic mapper: A* search (Zulehner, Paler, Wille, arXiv 1712.04722;
    current software: Wille, Burgholzer, arXiv 2301.11935). Runs once, no random seed.

    Two settings differ from QMAP's defaults: its extra gate clean-up before and after
    mapping is OFF, because no other method here gets such help.

    Two things we found with our checker:
      * QMAP's routed circuits are correct, but the STARTING layout it reports is
        sometimes wrong. So we do not use it. We let QMAP add measurements, which show
        where each qubit ENDS, and undo the SWAPs one by one to find where it began.
      * If we fix the starting layout, QMAP may still change it. So QMAP takes part in
        the full comparison only, not in the "same starting layout" one.
    """
    from mqt.qmap.plugins.qiskit.sc.compile import compile_
    from mqt.qmap.sc import Architecture, InitialLayout, Method

    arch = Architecture(chip.n, set(_two_way(chip)))
    t = time.perf_counter()
    out, _ = compile_(circuit, arch, method=Method.heuristic,
                      initial_layout=InitialLayout.dynamic,
                      pre_mapping_optimizations=False, post_mapping_optimizations=False,
                      add_measurements_to_mapped_circuit=True)
    seconds = time.perf_counter() - t

    routed = QuantumCircuit(chip.n)
    end = {}                                  # end[v] = physical qubit where v is measured
    for inst in out.data:
        q = [out.find_bit(x).index for x in inst.qubits]
        if inst.operation.name == "measure":
            end[out.find_bit(inst.clbits[0]).index] = q[0]
        elif inst.operation.name != "barrier":
            routed.append(inst.operation, q)
    place = [end[v] for v in range(circuit.num_qubits)]
    for inst in reversed(routed.data):        # walk back in time through the SWAPs
        if inst.operation.name == "swap":
            a, b = (routed.find_bit(x).index for x in inst.qubits)
            place = [b if p == a else a if p == b else p for p in place]
    return Routed(routed, place, "QMAP A*", seconds)
