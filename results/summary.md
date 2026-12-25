# Comparison of all methods

8332 routed circuits, every one passed the correctness check. 10 seeds, 10 circuits per random family.

Lower is better everywhere. Seconds: our two SABRE rows are Python, the tools are compiled code, so do not compare speed between them.

## Test A - full (own starting layout): 124 cases

| method           |   added 2q gates | vs SABRE   | better/same/worse   | p (corrected)   |   2q depth |   seconds |
|:-----------------|-----------------:|:-----------|:--------------------|:----------------|-----------:|----------:|
| SABRE discounted |             77.9 | -1.3%      | 74/15/35            | 0.00072         |       60.1 |    0.0566 |
| SABRE (paper)    |             79   | +0.0%      | 0/124/0             | -               |       60.1 |    0.0392 |
| LightSABRE       |             82.8 | +4.9%      | 25/8/91             | 1.7e-11         |       61.7 |    0.002  |
| QMAP A*          |            110.1 | +39.4%     | 2/0/122             | 1.4e-21         |       81.1 |    0.0077 |

Average added two-qubit gates by chip and circuit family:

|                           |   LightSABRE |   QMAP A* |   SABRE (paper) |   SABRE discounted |
|:--------------------------|-------------:|----------:|----------------:|-------------------:|
| ('grid3x3', 'QAOA p1')    |         11.2 |      16.2 |            10.7 |               10.5 |
| ('grid3x3', 'QAOA p2')    |         25   |      35.4 |            24   |               24   |
| ('grid3x3', 'QFT')        |         37.2 |      42   |            36.3 |               35.1 |
| ('grid3x3', 'random')     |         33.2 |      47.7 |            31.3 |               30.1 |
| ('grid4x4', 'QAOA p1')    |         35.8 |      53.7 |            32.5 |               32.1 |
| ('grid4x4', 'QAOA p2')    |         70.2 |     117.9 |            64.7 |               61.2 |
| ('grid4x4', 'QFT')        |        235.2 |     246   |           219.9 |              227.1 |
| ('grid4x4', 'random')     |        139.3 |     175.2 |           127   |              125   |
| ('heavyhex19', 'QAOA p1') |         66.7 |      91.2 |            63.5 |               62   |
| ('heavyhex19', 'QAOA p2') |        137.9 |     210.9 |           136.4 |              130.2 |
| ('heavyhex19', 'QFT')     |        350.1 |     384   |           359.1 |              375.6 |
| ('heavyhex19', 'random')  |        254.7 |     297.6 |           245.5 |              244.8 |
| ('line8', 'QAOA p1')      |         31.4 |      43.8 |            29.4 |               29   |
| ('line8', 'QAOA p2')      |         71.1 |      95.7 |            66.4 |               67.3 |
| ('line8', 'QFT')          |         72   |      75   |            69   |               69   |
| ('line8', 'random')       |         80.7 |     105   |            79.3 |               79.3 |

## Test B - routing only (same starting layout for all): 124 cases

| method           |   added 2q gates | vs SABRE   | better/same/worse   | p (corrected)   |   2q depth |   seconds |
|:-----------------|-----------------:|:-----------|:--------------------|:----------------|-----------:|----------:|
| SABRE discounted |            125.3 | -1.8%      | 86/5/33             | 6.2e-07         |       84.5 |    0.0065 |
| SABRE (paper)    |            127.6 | +0.0%      | 0/124/0             | -               |       85.3 |    0.0049 |
| LightSABRE       |            134.6 | +5.5%      | 7/3/114             | 8.1e-20         |       87.8 |    0.0028 |

Average added two-qubit gates by chip and circuit family:

|                           |   LightSABRE |   SABRE (paper) |   SABRE discounted |
|:--------------------------|-------------:|----------------:|-------------------:|
| ('grid3x3', 'QAOA p1')    |         26.5 |            24.4 |               23.8 |
| ('grid3x3', 'QAOA p2')    |         46.6 |            42   |               40.6 |
| ('grid3x3', 'QFT')        |         54.9 |            51.6 |               50.7 |
| ('grid3x3', 'random')     |         53.8 |            51.6 |               49.4 |
| ('grid4x4', 'QAOA p1')    |         76.6 |            71.9 |               72.3 |
| ('grid4x4', 'QAOA p2')    |        132.6 |           125.6 |              119.9 |
| ('grid4x4', 'QFT')        |        306.6 |           280.8 |              292.5 |
| ('grid4x4', 'random')     |        184.4 |           173.2 |              171   |
| ('heavyhex19', 'QAOA p1') |        149.4 |           142.3 |              140.9 |
| ('heavyhex19', 'QAOA p2') |        262.4 |           248   |              239.2 |
| ('heavyhex19', 'QFT')     |        536.7 |           520.8 |              521.1 |
| ('heavyhex19', 'random')  |        355.1 |           338.3 |              335.6 |
| ('line8', 'QAOA p1')      |         56.9 |            54.7 |               54.2 |
| ('line8', 'QAOA p2')      |        105.3 |           100   |               99.2 |
| ('line8', 'QFT')          |        111.6 |           114   |              116.7 |
| ('line8', 'random')       |        118.1 |           113.5 |              109.5 |

## Test C - distance from the proven minimum (4-5 qubits)

| method           |   cases |   added 2q gates | above the minimum   | runs that hit the minimum   |
|:-----------------|--------:|-----------------:|:--------------------|:----------------------------|
| Optimal (exact)  |      24 |            13.38 | +0.0%               | 100%                        |
| LightSABRE       |      24 |            14.45 | +8.0%               | 65%                         |
| SABRE (paper)    |      24 |            14.64 | +9.4%               | 69%                         |
| SABRE discounted |      24 |            15.05 | +12.5%              | 67%                         |
| QMAP A*          |      24 |            19    | +42.1%              | 12%                         |
