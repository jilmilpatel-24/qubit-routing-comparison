"""STEP 2: SABRE, one decision at a time.
Run:  .venv/bin/python -m steps.step2_sabre
Code: routing/sabre.py"""
from routing.chips import line
from routing.circuits import example
from routing.result import check_quantum_state, summary
from routing.sabre import route_from, sabre

qc, chip = example(), line(4)

print("PART A - one pass, starting with q0 on Q0, q1 on Q1, q2 on Q2, q3 on Q3")
print("(the LOWEST score wins)\n")
r = route_from(qc, chip, [0, 1, 2, 3], trace=print)
print("\nThe routed circuit (wires are now PHYSICAL qubits):")
print(r.circuit.draw(output="text"))
end = check_quantum_state(qc, r, chip)       # raises an error if anything is wrong
print("Both correctness checks passed. Final places:",
      ", ".join(f"q{v} on Q{p}" for v, p in enumerate(end)))
print(summary(qc, r))

print("\nPART B - full SABRE: it may also choose the start (5 trials, 3 passes each)")
r = sabre(qc, chip)
check_quantum_state(qc, r, chip)
print("Start:", ", ".join(f"q{v} on Q{p}" for v, p in enumerate(r.initial_layout)))
print(summary(qc, r))
print("\nA better starting layout alone saves SWAPs.")
