# Qubit routing comparison

Project for my MSQC course. I'm comparing a few SABRE-style routers with QMAP, to see if a longer but discounted lookahead helps SABRE add fewer SWAPs.

Quick background: on most chips a CNOT only works between connected qubits, so the compiler adds SWAPs to move qubits next to each other. One SWAP is 3 CNOTs, so fewer is better.

## Methods

- **SABRE (paper)** - written from the original paper ([1809.02573](https://arxiv.org/abs/1809.02573)), same parameters
- **SABRE discounted** - same code, but looks 100 gates ahead instead of 20, and a gate d steps away counts 0.9^d. The formula is from dSABRE ([2605.21960](https://arxiv.org/abs/2605.21960))
- **LightSABRE** - the Qiskit version ([2409.08368](https://arxiv.org/abs/2409.08368))
- **QMAP A\*** - from the mqt.qmap package ([1712.04722](https://arxiv.org/abs/1712.04722), [2301.11935](https://arxiv.org/abs/2301.11935))

There is also a small exact solver (Z3, idea from OLSQ2). It only works for around 5 qubits and is just there to see how far the others are from the real minimum.

## Setup

Needs Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Running

```bash
python -m pytest -q -n 4 tests       # tests, few seconds
python -m steps.step6_compare        # full comparison, about 1 min on my M2 Mac
```

Options for the comparison: `--seeds`, `--copies` (circuits per family), `--workers` (CPU processes). For example:

```bash
python -m steps.step6_compare --seeds 30 --copies 20 --workers 16
```

It overwrites `results/all_runs.csv` and `results/summary.md`.

`steps/` also has step1 to step5, which show each part separately. `step2_sabre` prints every SWAP decision with its score, so it's the easiest way to see what SABRE is doing.

## Files

- `routing/sabre.py` - SABRE and the discounted version
- `routing/tools.py` - calls LightSABRE and QMAP
- `routing/optimal.py` - exact solver
- `routing/result.py` - checks that a routed circuit is correct, and counts gates and depth
- `routing/chips.py`, `routing/circuits.py` - chips and test circuits
- `extra/` - tests for why the methods differ

## Results so far

Average added two-qubit gates over 124 circuit/chip cases, 10 seeds. Each method picks its own starting layout.

| Method | Added 2q gates | vs SABRE |
|---|---|---|
| SABRE discounted | 77.9 | -1.3% |
| SABRE (paper) | 79.0 | |
| LightSABRE (5 trials) | 82.8 | +4.9% |
| QMAP A* | 110.1 | +39.4% |

The gain is small. It is biggest on 2-layer QAOA on the 16+ qubit chips, and on 16-qubit QFT the discounted version is actually worse. Full tables are in `results/summary.md`.

## Why the results look like this

`extra/why_tests.py` changes one thing at a time, on new QAOA and random circuits (the QFT is always the same). Change in added gates compared with SABRE (paper):

| Change | Own start | Same start for all |
|---|---|---|
| 100 gates ahead, no discount | +0.9% | +1.4% |
| 20 gates ahead, with discount | -1.1% | -2.0% |
| 100 gates ahead, with discount | -1.5% | -2.7% |
| No lookahead | +38.7% | +28.7% |
| 20 trials instead of 5 | -7.4% | |

So the number of trials matters more than the discount. `extra/qmap_settings.py` tries a slower fading lookahead for QMAP, which helps it a bit.

```bash
python -m extra.why_tests results/why_tests.csv    # about 2 min
python -m extra.qmap_settings
```

## Notes

- Every routed circuit is checked before it is counted. On chips up to 9 qubits the output state is compared too.
- The SABRE versions all get 5 trials. LightSABRE normally runs with more and does better then. In Qiskit 2.6.3 it only looks one layer ahead by default, and with 3+ layers it is about the same as my SABRE. QMAP has no trials, it runs once.
- The gain comes from the discount, not the longer window. Looking 100 gates ahead without the discount did not help (see below).
- QMAP sometimes reports a wrong starting layout, so I work it out from where the measurements end up.
- Don't compare run times. My SABRE is Python, the other two are compiled.

## Still to do

- try more windows and discount values (only tested 20/100 gates and 0.9 so far)
- bigger circuits (30 to 100+ qubits)
- standard benchmark circuits, not only QFT / QAOA / random
- more trials for all SABRE versions
