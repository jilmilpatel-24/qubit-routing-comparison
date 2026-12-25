"""Automatic checks. Run with:  .venv/bin/python -m pytest -q"""
import networkx as nx
import pytest
from qiskit import QuantumCircuit

from routing.chips import Chip, as_networkx, grid, heavy_hex, line
from routing.circuits import example, qaoa, qft, random_circuit
from routing.optimal import fewest_by_brute_force, optimal
from routing.result import Routed, check, check_quantum_state, measure, two_qubit_depth
from routing.sabre import (VARIANTS, Dependencies, Settings, extended_set, route_from,
                           sabre)
from routing.tools import lightsabre, lightsabre_route_from, qmap

SMALL = [(example(), line(4)), (qft(5), line(5)), (qft(5), grid(2, 3)),
         (qaoa(8, 1, 2), grid(3, 3)), (qaoa(8, 2, 0), line(8)),
         (random_circuit(5, 16, 1), grid(2, 3)), (random_circuit(8, 20, 2), grid(3, 3)),
         (random_circuit(6, 20, 3), line(8))]
LARGE = [(qft(16), grid(4, 4)), (qaoa(16, 1, 1), grid(4, 4)), (qaoa(16, 2, 3), heavy_hex()),
         (random_circuit(16, 48, 0), grid(4, 4)), (random_circuit(8, 20, 5), heavy_hex())]
names = lambda x: getattr(x, "name", None)


# ---------------------------------------------------------------- the basic pieces
@pytest.mark.parametrize("chip", [line(8), grid(3, 3), grid(4, 4), heavy_hex()], ids=names)
def test_distances_agree_with_networkx(chip):
    d = dict(nx.all_pairs_shortest_path_length(as_networkx(chip)))
    assert all(chip.distance[i][j] == d[i][j] for i in range(chip.n) for j in range(chip.n))


def test_disconnected_chip_is_refused():
    with pytest.raises(ValueError):
        Chip("broken", 4, [(0, 1), (2, 3)])


def test_circuits_have_the_expected_number_of_cnots():
    assert qft(8).count_ops()["cx"] == 2 * (8 * 7 // 2)
    assert qaoa(8, 1).count_ops()["cx"] == 2 * (3 * 8 // 2)
    assert qaoa(8, 2).count_ops()["cx"] == 4 * (3 * 8 // 2)
    assert random_circuit(8, 20).count_ops()["cx"] == 20


def test_qft_is_really_the_fourier_transform():
    """Compare with the mathematical definition. Leaving out the final SWAPs means the
    output bits come out in reverse order, so we reverse them before comparing."""
    import numpy as np
    from qiskit.quantum_info import Operator
    n, size = 4, 16
    got = Operator(qft(n)).data
    want = np.exp(2j * np.pi * np.outer(range(size), range(size)) / size) / np.sqrt(size)
    reverse = [int(f"{i:0{n}b}"[::-1], 2) for i in range(size)]
    assert Operator(got[reverse]).equiv(Operator(want))


def test_depth_and_cost_by_hand():
    qc = QuantumCircuit(3)
    qc.cx(0, 1)
    qc.swap(1, 2)       # 3 more steps on the same qubit
    assert two_qubit_depth(qc) == 4
    original = QuantumCircuit(3)
    original.cx(0, 1)
    m = measure(original, Routed(qc, [0, 1, 2]))
    assert (m["swaps"], m["added_2q_gates"], m["total_2q_gates"]) == (1, 3, 4)


# -------------------------------- the checker must catch mistakes (or it is worthless)
def test_checker_catches_every_kind_of_mistake():
    qc, chip = example(), line(4)
    good = sabre(qc, chip)
    check_quantum_state(qc, good, chip)

    def broken(change):
        data = list(good.circuit.data)
        out = QuantumCircuit(4)
        for inst in change(data):
            out.append(inst.operation, [good.circuit.find_bit(q).index for q in inst.qubits])
        return Routed(out, good.initial_layout)

    is_swap = [i.operation.name == "swap" for i in good.circuit.data]
    s, g = is_swap.index(True), is_swap.index(False)
    with pytest.raises(AssertionError):                     # a SWAP is missing
        check(qc, broken(lambda d: d[:s] + d[s + 1:]), chip)
    with pytest.raises(AssertionError):                     # a gate is missing
        check(qc, broken(lambda d: d[:g] + d[g + 1:]), chip)
    with pytest.raises(AssertionError):                     # a gate is doubled
        check(qc, broken(lambda d: d[:g + 1] + d[g:]), chip)
    with pytest.raises(AssertionError):                     # wrong starting layout
        check(qc, Routed(good.circuit, good.initial_layout[::-1]), chip)
    with pytest.raises(AssertionError):                     # not routed at all
        check(qc, Routed(qc, [0, 1, 2, 3]), chip)
    wrong_angle = qft(4)
    routed = sabre(wrong_angle, chip)
    other = QuantumCircuit(4)
    for inst in routed.circuit.data:
        op = inst.operation
        q = [routed.circuit.find_bit(x).index for x in inst.qubits]
        other.rz(op.params[0] + 0.1, q[0]) if op.name == "rz" else other.append(op, q)
    with pytest.raises(AssertionError):
        check(wrong_angle, Routed(other, routed.initial_layout), chip)


# --------------------------------------------------------------- details of SABRE
def test_front_layer_and_extended_set_by_hand():
    dag = Dependencies([(0, 1), (0, 2), (1, 3), (0, 3), (2, 3), (0, 2)])
    assert dag.first_front_layer() == [0]
    assert dag.successors[0] == [1, 2]
    full = extended_set(dag, [0], dag.num_waiting_for, 20)
    assert full == [(1, 1), (2, 1), (3, 2), (4, 3), (5, 4)]
    assert extended_set(dag, [0], dag.num_waiting_for, 3) == full[:3]
    assert extended_set(dag, [0], dag.num_waiting_for, 0) == []


def test_score_matches_equation_2_by_hand():
    """Example circuit on line4, first decision. Swap Q1,Q2 gives q0-q2: 1, q1-q3: 1
    (average 1). E = (0,3),(2,3),(0,2) -> 3, 2, 1 (average 2). Score = 1 + 0.5*2 = 2."""
    lines = []
    route_from(example(), line(4), [0, 1, 2, 3], trace=lines.append)
    first = next(x for x in lines if "score" in x)
    assert "SWAP Q1,Q2" in first and "2.0000" in first


def test_discount_changes_the_score_as_expected():
    """Same decision, but depths are 1, 2, 3 and gamma = 0.9."""
    lines = []
    route_from(example(), line(4), [0, 1, 2, 3], "SABRE discounted", trace=lines.append)
    score = next(x for x in lines if "SWAP Q1,Q2" in x).split()[3]
    assert float(score) == pytest.approx(1 + 0.5 * (0.9 * 3 + 0.81 * 2 + 0.729 * 1) / 3, abs=1e-4)


def test_no_swaps_when_none_are_needed():
    qc = QuantumCircuit(5)
    for i in range(4):
        qc.cx(i, i + 1)
    for v in VARIANTS:
        assert route_from(qc, line(5), list(range(5)), v).circuit.count_ops()["cx"] == 4
        assert "swap" not in route_from(qc, line(5), list(range(5)), v).circuit.count_ops()


def test_same_seed_same_answer():
    a, b = (sabre(qft(8), line(8), seed=7) for _ in range(2))
    assert a.circuit == b.circuit and a.initial_layout == b.initial_layout


@pytest.mark.parametrize("patience", [0, 0.25, 0.5])
def test_safety_net_gives_a_correct_circuit(monkeypatch, patience):
    """Make SABRE impatient (0, 2 or 4 SWAPs instead of 80), so the safety net is used."""
    monkeypatch.setitem(VARIANTS, "impatient", Settings(patience=patience))
    qc, chip = random_circuit(8, 30, 0), line(8)
    lines = []
    r = route_from(qc, chip, [0, 7, 1, 6, 2, 5, 3, 4], "impatient", trace=lines.append)
    assert "  safety net used" in lines
    check_quantum_state(qc, r, chip)


# --------------------------------------------- every method, checked in two ways
FULL = {**{v: (lambda c, h, v=v: sabre(c, h, v)) for v in VARIANTS},
        "LightSABRE": lightsabre, "QMAP": qmap}
FIXED = {**{v: (lambda c, h, l, v=v: route_from(c, h, l, v)) for v in VARIANTS},
         "LightSABRE": lightsabre_route_from}


@pytest.mark.parametrize("method", FULL)
@pytest.mark.parametrize("qc,chip", SMALL, ids=names)
def test_full_small(method, qc, chip):
    check_quantum_state(qc, FULL[method](qc, chip), chip)


@pytest.mark.parametrize("method", FULL)
@pytest.mark.parametrize("qc,chip", LARGE, ids=names)
def test_full_large(method, qc, chip):
    check(qc, FULL[method](qc, chip), chip)


@pytest.mark.parametrize("method", FIXED)
@pytest.mark.parametrize("qc,chip", SMALL + LARGE, ids=names)
def test_fixed_start(method, qc, chip):
    import random
    start = random.Random(3).sample(range(chip.n), qc.num_qubits)
    r = FIXED[method](qc, chip, start)
    assert r.initial_layout == start
    (check_quantum_state if chip.n < 10 else check)(qc, r, chip)


# ----------------------------------------------------------- the optimal solver
@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("chip", [line(5), grid(2, 3)], ids=names)
def test_optimal_agrees_with_brute_force(seed, chip):
    qc = random_circuit(5, 12, seed)
    r = optimal(qc, chip)
    check_quantum_state(qc, r, chip)
    best = r.circuit.count_ops().get("swap", 0)
    assert best == fewest_by_brute_force(qc, chip)
    for method in FULL.values():                 # nobody may beat the proven minimum
        assert measure(qc, method(qc, chip))["swaps"] >= best
