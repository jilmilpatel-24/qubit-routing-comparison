"""STEP 6: compare everything.
Run:  .venv/bin/python -m steps.step6_compare            (about 1 minute)
      .venv/bin/python -m steps.step6_compare --seeds 30 (longer, less random noise)

Test A - FULL: each method also chooses its own starting layout.
Test B - SAME START: every method gets the same random starting layout, so only the
         routing is compared. (QMAP cannot do this, see routing/tools.py.)
Test C - SMALL: 4 and 5 qubits, compared with the proven minimum.

Every single result goes through the checker. One wrong circuit stops the program.
"""
import argparse
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from routing.chips import grid, heavy_hex, line
from routing.circuits import qaoa, qft, random_circuit
from routing.optimal import fewest_by_brute_force, optimal
from routing.result import check, check_quantum_state, measure
from routing.sabre import VARIANTS, route_from, sabre
from routing.tools import (lightsabre, lightsabre_route_from, qmap)

BASE = "SABRE (paper)"                   # everything is compared with this one


def family(name):
    return {"qft": "QFT", "ran": "random"}.get(name[:3]) or ("QAOA p2" if "_p2" in name else "QAOA p1")


def circuits(n, copies):
    """1 QFT, and `copies` different circuits of each other family."""
    return ([qft(n)] + [qaoa(n, 1, s) for s in range(copies)]
            + [qaoa(n, 2, s) for s in range(copies)]
            + [random_circuit(n, 4 * n, s) for s in range(copies)])


def verified(qc, chip, routed, small):
    """Check the answer, THEN measure it."""
    (check_quantum_state if small else check)(qc, routed, chip)
    return measure(qc, routed)


def run_case(job):
    """All methods on one circuit and one chip."""
    test, qc, chip, seeds = job
    small = chip.n <= 9                  # the quantum-state check is only fast on small chips
    rows = []

    def add(method, seed, routed):
        rows.append({"test": test, "chip": chip.name, "circuit": qc.name,
                     "family": family(qc.name), "method": method, "seed": seed,
                     **verified(qc, chip, routed, small)})

    if test == "C":
        best = optimal(qc, chip, time_limit=120)
        if best is not None:             # None = not proven in time; then no row is written
            add("Optimal (exact)", 0, best)
        rows_best = fewest_by_brute_force(qc, chip)
        if best is not None and best.circuit.count_ops().get("swap", 0) != rows_best:
            raise AssertionError("the two optimal methods disagree")

    if test in "AC":
        for seed in range(seeds):
            for v in VARIANTS:
                add(v, seed, sabre(qc, chip, v, seed))
            add("LightSABRE", seed, lightsabre(qc, chip, seed))
        add("QMAP A*", 0, qmap(qc, chip))  # has no random seed: once is enough
    else:
        for seed in range(seeds):
            start = [int(p) for p in np.random.default_rng(seed).permutation(chip.n)[:qc.num_qubits]]
            for v in VARIANTS:
                add(v, seed, route_from(qc, chip, start, v, seed))
            add("LightSABRE", seed, lightsabre_route_from(qc, chip, start, seed))

    if test == "C":
        for r in rows:
            r["min_added"] = 3 * rows_best
    return rows


def holm(p):
    """Holm correction: testing many methods makes lucky results likely, so be stricter."""
    order, out, worst = np.argsort(p), [0.0] * len(p), 0.0
    for rank, i in enumerate(order):
        worst = max(worst, min(1.0, (len(p) - rank) * p[i]))
        out[i] = worst
    return out


def compare(df):
    """One line per method. First average over seeds, so each circuit+chip counts once."""
    cases = df.groupby(["chip", "circuit", "method"])[["added_2q_gates", "depth_2q", "seconds"]].mean()
    added = cases["added_2q_gates"].unstack("method")
    depth, secs = cases["depth_2q"].unstack("method"), cases["seconds"].unstack("method")
    base = added[BASE]
    others = [m for m in added if m != BASE]
    p = dict(zip(others, holm([wilcoxon(added[m], base).pvalue if (added[m] != base).any()
                               else 1.0 for m in others])))
    out = []
    for m in added:
        diff = added[m] - base
        out.append({"method": m, "added 2q gates": round(added[m].mean(), 1),
                    "vs SABRE": f"{100 * (added[m].sum() / base.sum() - 1):+.1f}%",
                    "better/same/worse": f"{(diff < -1e-9).sum()}/{(diff.abs() <= 1e-9).sum()}/{(diff > 1e-9).sum()}",
                    "p (corrected)": "-" if m == BASE else f"{p[m]:.2g}",
                    "2q depth": round(depth[m].mean(), 1), "seconds": round(secs[m].mean(), 4)})
    return pd.DataFrame(out).sort_values("added 2q gates"), len(added)


def by_group(df):
    """Average added gates per circuit family and chip."""
    x = df.groupby(["chip", "family", "circuit", "method"])["added_2q_gates"].mean()
    return x.groupby(["chip", "family", "method"]).mean().unstack("method").round(1).T


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--copies", type=int, default=10, help="circuits per family")
    ap.add_argument("--workers", type=int, default=max(1, min(4, (os.cpu_count() or 2) // 2)))
    a = ap.parse_args()

    big = [(qc, chip) for n, chips in ((8, (line(8), grid(3, 3))), (16, (grid(4, 4), heavy_hex())))
           for chip in chips for qc in circuits(n, a.copies)]
    small = [(qc, chip) for chip in (line(5), grid(2, 3))
             for qc in [qft(4), qft(5)] + [random_circuit(5, 14, s) for s in range(a.copies)]]
    jobs = ([("A", *c, a.seeds) for c in big] + [("B", *c, a.seeds) for c in big]
            + [("C", *c, a.seeds) for c in small])
    print(f"{len(big)} circuit+chip cases (tests A and B), {len(small)} small cases (test C), "
          f"{a.seeds} seeds, {a.workers} processes")

    t, rows = time.time(), []
    with ProcessPoolExecutor(a.workers) as pool:
        for k, r in enumerate(pool.map(run_case, jobs), 1):
            rows += r
            if k % 25 == 0 or k == len(jobs):
                print(f"  {k}/{len(jobs)} cases done, {time.time() - t:.0f} s", flush=True)
    df = pd.DataFrame(rows)

    lines = ["# Comparison of all methods", "",
             f"{len(df)} routed circuits, every one passed the correctness check. "
             f"{a.seeds} seeds, {a.copies} circuits per random family.", "",
             "Lower is better everywhere. Seconds: our two SABRE rows are Python, the tools are "
             "compiled code, so do not compare speed between them.", ""]
    for test, title in (("A", "Test A - full (own starting layout)"),
                        ("B", "Test B - routing only (same starting layout for all)")):
        table, n = compare(df[df.test == test])
        lines += [f"## {title}: {n} cases", "", table.to_markdown(index=False), "",
                  "Average added two-qubit gates by chip and circuit family:", "",
                  by_group(df[df.test == test]).T.to_markdown(), ""]

    c = df[df.test == "C"]
    rows = []
    for m, g in c.groupby("method"):
        per = g.groupby(["chip", "circuit"])[["added_2q_gates", "min_added"]].mean()
        rows.append({"method": m, "cases": len(per),
                     "added 2q gates": round(per.added_2q_gates.mean(), 2),
                     "above the minimum": f"{100 * (per.added_2q_gates.sum() / per.min_added.sum() - 1):+.1f}%",
                     "runs that hit the minimum": f"{100 * (g.added_2q_gates == g.min_added).mean():.0f}%"})
    lines += ["## Test C - distance from the proven minimum (4-5 qubits)", "",
              pd.DataFrame(rows).sort_values("added 2q gates").to_markdown(index=False), ""]

    out = Path("results")
    out.mkdir(exist_ok=True)
    df.to_csv(out / "all_runs.csv", index=False)
    (out / "summary.md").write_text("\n".join(lines))
    print("\n" + "\n".join(lines))
    print(f"Saved results/all_runs.csv and results/summary.md  ({time.time() - t:.0f} s)")


if __name__ == "__main__":
    main()
