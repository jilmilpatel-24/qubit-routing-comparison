"""STEP 4: the published tools LightSABRE and QMAP.
Run:  .venv/bin/python -m steps.step4_tools
Code: routing/tools.py"""
from routing.chips import grid
from routing.circuits import qaoa, qft, random_circuit
from routing.result import check_quantum_state, summary
from routing.sabre import sabre
from routing.tools import lightsabre, qmap

chip = grid(3, 3)
for qc in (qft(8), qaoa(8, layers=1, seed=2), random_circuit(8, 30, seed=0)):
    print(f"\n{qc.name} on {chip.name}")
    for method in (sabre, lightsabre, qmap):
        r = method(qc, chip)
        check_quantum_state(qc, r, chip)
        print("  ", summary(qc, r))
print("\nEvery answer above passed both correctness checks.")
