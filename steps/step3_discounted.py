"""STEP 3: normal SABRE next to SABRE with discounted lookahead.
Run:  .venv/bin/python -m steps.step3_discounted
Code: VARIANTS in routing/sabre.py"""
from routing.chips import grid
from routing.circuits import qaoa, qft
from routing.result import check, summary
from routing.sabre import VARIANTS, sabre

print("How much does an upcoming gate count, if it is d steps ahead?")
print(f"{'':<18}" + "".join(f"d={d:<6}" for d in (1, 2, 5, 10, 20)) + "gates looked at")
for name, s in VARIANTS.items():
    print(f"{name:<18}" + "".join(f"{s.gamma ** d:<8.2f}" for d in (1, 2, 5, 10, 20))
          + f"up to {s.lookahead_size}")

chip = grid(4, 4)
for qc in (qft(16), qaoa(16, layers=1, seed=1)):
    print(f"\n{qc.name} on {chip.name}")
    for name in VARIANTS:
        r = sabre(qc, chip, name)
        check(qc, r, chip)
        print("  ", summary(qc, r))
print("\nThis is ONE seed on TWO circuits. Do not conclude anything yet; see step 6.")
