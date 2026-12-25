"""STEP 5: the proven best answer for small circuits.
Run:  .venv/bin/python -m steps.step5_optimal
Code: routing/optimal.py"""
from routing.chips import grid, line
from routing.circuits import example, qft, random_circuit
from routing.optimal import fewest_by_brute_force, optimal
from routing.result import check_quantum_state, summary
from routing.sabre import sabre

for qc, chip in ((example(), line(4)), (qft(5), line(5)), (qft(5), grid(2, 3)),
                 (random_circuit(5, 16, 1), line(5))):
    best = optimal(qc, chip)
    check_quantum_state(qc, best, chip)
    guess = sabre(qc, chip)
    check_quantum_state(qc, guess, chip)
    print(f"\n{qc.name} on {chip.name}")
    print("  ", summary(qc, best))
    print("  ", summary(qc, guess))
    print("   brute force also says the minimum is", fewest_by_brute_force(qc, chip), "SWAPs")
