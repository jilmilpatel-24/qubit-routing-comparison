"""STEP 1: the chip, the circuit, and why routing is needed.
Run:  .venv/bin/python -m steps.step1_basics
Code: routing/chips.py, routing/circuits.py, routing/result.py"""
from routing.chips import grid, heavy_hex, line
from routing.circuits import example, qaoa, qft, random_circuit
from routing.result import two_qubit_depth

chip, qc = line(4), example()

print("THE CHIP: 4 physical qubits in a row,  Q0 - Q1 - Q2 - Q3")
print("Distance matrix D (row Qi, column Qj):")
for row in chip.distance:
    print("   ", row)

print("\nTHE CIRCUIT:")
print(qc.draw(output="text"))

print("Put q0 on Q0, q1 on Q1, ... Which CNOTs can run?")
for inst in qc.data:
    if inst.operation.name == "cx":
        a, b = (qc.find_bit(q).index for q in inst.qubits)
        d = chip.distance[a][b]
        print(f"    CNOT q{a},q{b}: distance {d} ->", "OK" if d == 1 else "NOT possible, needs routing")

print("\nChips and circuits used in the final comparison:")
for c in (line(8), grid(3, 3), grid(4, 4), heavy_hex()):
    print("   ", c)
for c in (qft(8), qaoa(8, 1), qaoa(8, 2), random_circuit(8, 30)):
    print(f"    {c.name:<16} {c.count_ops()['cx']} CNOTs, two-qubit depth {two_qubit_depth(c)}")
