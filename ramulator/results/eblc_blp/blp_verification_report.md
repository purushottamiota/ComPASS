# `E-BLC` Rank-Level Parallelism (`eblc_blp`) Verification Report

- Scipy available: `True` | Bootstrap seed: `42` (`10,000` resamples)

## Automated Validation Gates

| Regime | `GATE_BASELINE` | `GATE_SAFETY` | `GATE_DRAM` | `GATE_COUNTERS` | `GATE_QOS` | `BLP Ch Min..Max` | `PIM_BLP` | `UselessACT Ratio` | `CAS Diff` |
|---|---|---|---|---|---|---|---|---|---|
| `spec2006_2.15` | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | `55146..55825` | `2112` | `0.000` | `0.20%` |
| `spec2006_3.0` | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | `42296..44730` | `128` | `0.000` | `2.10%` |
| `spec2026_2.15` | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | `14609..37917` | `2337` | `0.000` | `0.21%` |
| `spec2026_1.75` | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | `22419..50639` | `3072` | `0.000` | `0.67%` |

## Attribution Waterfall (`Slowdown_Pct`)

> **Architectural Scope Note:** ComPASS §5.1 models channel-wide `PIM-ACT` (`pim_scope = channel`). Independent per-rank mode tracking (`pim_scope = rank`, separate `CS0`/`CS1` `PREA` domains) is an explicit architectural assumption evaluated via the `Delta_Scope` (`AT-BLC (rank) - AT-BLC (ch)`) vs. `Delta_BLP` (`E-BLC (BLP) - AT-BLC (rank)`) decomposition below.

| Regime | `AT-BLC (ch)` | `AT-BLC (rank)` | `E-BLC (BLP only)` | `E-BLC (BLP+Lend32)` | `Delta_Scope (pp)` | `Delta_BLP (pp)` | `Delta_Lend (pp)` | `Total Delta (pp)` |
|---|---|---|---|---|---|---|---|---|
| `spec2006_2.15` | `10.2275` (`38.85%`) | `10.0761` (`39.76%`) | `10.9340` (`34.63%`) | `10.9809` (`34.35%`) | `+0.91` | `-5.13` | `-0.28` | `-4.50` |
| `spec2006_3.0` | `11.6362` (`30.43%`) | `11.5680` (`30.84%`) | `12.2058` (`27.03%`) | `12.1666` (`27.26%`) | `+0.41` | `-3.81` | `+0.23` | `-3.17` |
| `spec2026_2.15` | `39.7954` (`12.54%`) | `40.1188` (`11.82%`) | `40.8163` (`10.30%`) | `40.9425` (`10.01%`) | `-0.72` | `-1.52` | `-0.29` | `-2.53` |
| `spec2026_1.75` | `38.2478` (`16.09%`) | `38.7031` (`15.09%`) | `39.8751` (`12.47%`) | `39.9536` (`12.30%`) | `-1.00` | `-2.62` | `-0.17` | `-3.79` |

## Causal Mechanism & DRAM Metrics Table

| Regime | Variant | `Slowdown` | `HrmSpd` | `WstCore` | `HostLat(ns)` | `ACT/HLine` | `WstACT/Sw` | `ModePRA` | `StallCyc` | `UselessACT` | `HostBLP (chMin..Max)` | `PIM_BLP` | `Lent(C/G)` | `WinHBW+PIMBW` | `PerJobXtra` | `MeanBaseN` | `Stdy/Tgt` | `Wrst/Tgt` | `QoS%` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `spec2006_2.15` | AT-BLC (ch) | `38.85%` | `0.5416` | `53.25%` | `205.15` | `0.965` | `0.47` | `86190` | `7492381` | `10377` | `0` | `0` | `0/0` | `31.71` | `882137.8` | `49.20` | `0.9058` | `0.9180` | `100.00%` |
| `spec2006_2.15` | AT-BLC (rank) | `39.76%` | `0.5316` | `52.79%` | `206.18` | `0.945` | `0.33` | `57646` | `5816877` | `11050` | `0` | `0` | `0/0` | `31.22` | `901764.9` | `49.92` | `0.9040` | `0.9127` | `100.00%` |
| `spec2006_2.15` | E-BLC (BLP) | `34.63%` | `0.5805` | `50.46%` | `178.52` | `0.946` | `0.37` | `53546` | `5218012` | `0` | `221687 (55146..55825)` | `2112` | `0/0` | `33.06` | `827794.3` | `41.30` | `0.9049` | `0.9101` | `100.00%` |
| `spec2006_2.15` | E-BLC (BLP+L32) | `34.35%` | `0.5917` | `47.32%` | `182.67` | `0.949` | `0.42` | `54666` | `5243847` | `0` | `245824 (60720..62751)` | `448` | `5866/5896` | `33.56` | `800033.7` | `37.09` | `0.9059` | `0.9089` | `100.00%` |
| `spec2006_3.0` | AT-BLC (ch) | `30.43%` | `0.6448` | `42.10%` | `169.36` | `0.973` | `0.94` | `53342` | `4745648` | `14463` | `0` | `0` | `0/0` | `30.90` | `964838.5` | `88.70` | `0.9105` | `0.9122` | `100.00%` |
| `spec2006_3.0` | AT-BLC (rank) | `30.84%` | `0.6407` | `41.85%` | `171.42` | `0.956` | `0.87` | `35651` | `3604672` | `15336` | `0` | `0` | `0/0` | `30.60` | `970121.3` | `86.35` | `0.9071` | `0.9127` | `100.00%` |
| `spec2006_3.0` | E-BLC (BLP) | `27.03%` | `0.6855` | `36.12%` | `153.65` | `0.947` | `0.67` | `31283` | `3018525` | `0` | `172131 (42296..44730)` | `128` | `0/0` | `33.03` | `809442.0` | `78.86` | `0.9076` | `0.9098` | `100.00%` |
| `spec2006_3.0` | E-BLC (BLP+L32) | `27.26%` | `0.6823` | `36.57%` | `154.53` | `0.946` | `0.63` | `31247` | `3043530` | `0` | `172656 (42610..44144)` | `64` | `4286/4294` | `32.79` | `820799.8` | `75.58` | `0.9070` | `0.9089` | `100.00%` |
| `spec2006_3.0` | E-BLC (BLP+L64) | `27.62%` | `0.6817` | `36.35%` | `154.62` | `0.947` | `0.67` | `31281` | `3050664` | `0` | `173150 (42350..44007)` | `192` | `5204/5222` | `32.80` | `827554.0` | `75.54` | `0.9058` | `0.9075` | `100.00%` |
| `spec2026_2.15` | AT-BLC (ch) | `12.54%` | `0.7892` | `53.51%` | `126.47` | `0.237` | `1.55` | `56872` | `4932964` | `2002` | `0` | `0` | `0/0` | `33.22` | `934093.7` | `68.25` | `0.8800` | `0.9206` | `100.00%` |
| `spec2026_2.15` | AT-BLC (rank) | `11.82%` | `0.8001` | `52.16%` | `122.17` | `0.200` | `1.57` | `36458` | `3637190` | `1692` | `0` | `0` | `0/0` | `34.38` | `898157.7` | `74.90` | `0.8657` | `0.9077` | `100.00%` |
| `spec2026_2.15` | E-BLC (BLP) | `10.30%` | `0.8246` | `50.09%` | `114.72` | `0.198` | `1.57` | `34846` | `3512690` | `0` | `105658 (14609..37917)` | `2337` | `0/0` | `35.60` | `861133.0` | `69.25` | `0.8643` | `0.9125` | `100.00%` |
| `spec2026_2.15` | E-BLC (BLP+L32) | `10.01%` | `0.8263` | `50.27%` | `115.50` | `0.198` | `1.56` | `35204` | `3542430` | `0` | `105326 (15771..37355)` | `1856` | `9252/9255` | `35.55` | `863893.1` | `65.83` | `0.8675` | `0.9123` | `100.00%` |
| `spec2026_2.15` | E-BLC (BLP+L64) | `9.89%` | `0.8282` | `49.80%` | `116.46` | `0.198` | `1.57` | `35003` | `3503032` | `0` | `111974 (15352..41281)` | `2048` | `7826/7833` | `35.73` | `856814.9` | `63.22` | `0.8675` | `0.9082` | `100.00%` |
| `spec2026_1.75` | AT-BLC (ch) | `16.09%` | `0.7279` | `62.76%` | `151.86` | `0.265` | `1.39` | `82792` | `7089476` | `1706` | `0` | `0` | `0/0` | `33.37` | `911919.3` | `39.40` | `0.8972` | `0.9158` | `100.00%` |
| `spec2026_1.75` | AT-BLC (rank) | `15.09%` | `0.7416` | `62.00%` | `150.47` | `0.223` | `1.46` | `53480` | `5475747` | `1359` | `0` | `0` | `0/0` | `33.93` | `894133.9` | `42.06` | `0.9038` | `0.9126` | `100.00%` |
| `spec2026_1.75` | E-BLC (BLP) | `12.47%` | `0.7785` | `58.48%` | `138.76` | `0.217` | `1.49` | `49116` | `5094558` | `0` | `146354 (22419..50639)` | `3072` | `0/0` | `35.06` | `860606.5` | `32.25` | `0.9020` | `0.9096` | `100.00%` |
| `spec2026_1.75` | E-BLC (BLP+L32) | `12.30%` | `0.7812` | `58.39%` | `138.10` | `0.216` | `1.46` | `48882` | `5106400` | `0` | `147030 (22710..50432)` | `3232` | `5227/5232` | `35.02` | `859819.6` | `31.35` | `0.9022` | `0.9088` | `100.00%` |

## Formal Statistical Hypothesis Tests (`H1–H5`)

| Hypothesis | Regime | `n` | Mean Delta | `95% Boot CI` | Cohen `d_z` | Paired-`t p` | Wilcoxon `p` | Holm `p_adj` | Details |
|---|---|---|---|---|---|---|---|---|---|
| `H1_Pure_BLP (BLP_only - ATBLC_rank)` | `spec2006_2.15` | 16 | `-4.941` | `[-5.771, -4.082]` | `-2.752` | `1.39385e-08` | `3.05176e-05` | `6.10352e-05` | IPC_chg=+9.24%, improved=16/16 |
| `H2_Rank+BLP (BLP_only - ATBLC_ch)` | `spec2006_2.15` | 16 | `-3.950` | `[-4.987, -3.034]` | `-1.916` | `1.45569e-06` | `3.05176e-05` | `6.10352e-05` | IPC_chg=+7.26%, attr(Scope=-21.6%, BLP=121.6%) |
| `H3_Fairness_Tail (BLP_only)` | `spec2006_2.15` | 16 | `-2.33 (WstCore vs rank)` | `[N/A, N/A]` | `N/A` | `N/A` | `N/A` | `N/A` | Hrm:0.5316->0.5805, MaxReg:-1.87pp, imp_vs_rank=16/16, imp_vs_ch=16/16, Wst:53.25%->52.79%->50.46% (H1 W_p=3.05176e-05) |
| `H4a_PIM_QoS (BLP_only vs ATBLC_rank)` | `spec2006_2.15` | 7 | `+0.0014T` | `[-0.0024T, +0.0046T]` | `+0.278` | `0.490136` | `0.578125` | `1` | Wrst/Tgt:0.9127->0.9101, NI(+0.02T)=PASS |
| `H4b_PIM_QoS (BLP+L32 vs ATBLC_rank)` | `spec2006_2.15` | 7 | `+0.0018T` | `[-0.0006T, +0.0042T]` | `+0.511` | `0.22474` | `0.21875` | `0.875` | Wrst/Tgt:0.9127->0.9089, NI(+0.02T)=PASS |
| `H5_Lending_Synergy (BLP+L32 - BLP_only)` | `spec2006_2.15` | 16 | `-0.896` | `[-1.618, -0.061]` | `-0.540` | `0.047327` | `0.0155029` | `0.0930176` | dWstCore=-3.14pp, dPREA=+1120, dBaseN=-4.21 |
| `H1_Pure_BLP (BLP_only - ATBLC_rank)` | `spec2006_3.0` | 16 | `-4.346` | `[-5.002, -3.709]` | `-3.156` | `2.15306e-09` | `3.05176e-05` | `6.10352e-05` | IPC_chg=+6.89%, improved=16/16 |
| `H2_Rank+BLP (BLP_only - ATBLC_ch)` | `spec2006_3.0` | 16 | `-3.915` | `[-4.678, -3.160]` | `-2.439` | `6.9187e-08` | `3.05176e-05` | `6.10352e-05` | IPC_chg=+6.21%, attr(Scope=-12.1%, BLP=112.1%) |
| `H3_Fairness_Tail (BLP_only)` | `spec2006_3.0` | 16 | `-5.73 (WstCore vs rank)` | `[N/A, N/A]` | `N/A` | `N/A` | `N/A` | `N/A` | Hrm:0.6407->0.6855, MaxReg:-2.42pp, imp_vs_rank=16/16, imp_vs_ch=16/16, Wst:42.10%->41.85%->36.12% (H1 W_p=3.05176e-05) |
| `H4a_PIM_QoS (BLP_only vs ATBLC_rank)` | `spec2006_3.0` | 4 | `-0.0023T` | `[-0.0077T, +0.0023T]` | `-0.372` | `0.511217` | `0.625` | `1` | Wrst/Tgt:0.9127->0.9098, NI(+0.02T)=PASS |
| `H4b_PIM_QoS (BLP+L32 vs ATBLC_rank)` | `spec2006_3.0` | 4 | `-0.0012T` | `[-0.0061T, +0.0037T]` | `-0.197` | `0.719389` | `0.875` | `1` | Wrst/Tgt:0.9127->0.9089, NI(+0.02T)=PASS |
| `H5_Lending_Synergy (BLP+L32 - BLP_only)` | `spec2006_3.0` | 16 | `+0.293` | `[+0.074, +0.497]` | `+0.654` | `0.0195301` | `0.0155029` | `0.0930176` | dWstCore=+0.45pp, dPREA=-36, dBaseN=-3.28 |
| `H1_Pure_BLP (BLP_only - ATBLC_rank)` | `spec2026_2.15` | 26 | `-1.998` | `[-2.714, -1.293]` | `-1.058` | `1.34678e-05` | `1.00732e-05` | `3.02196e-05` | IPC_chg=+2.81%, improved=23/26 |
| `H2_Rank+BLP (BLP_only - ATBLC_ch)` | `spec2026_2.15` | 26 | `-2.948` | `[-3.788, -2.114]` | `-1.336` | `3.86027e-07` | `5.96046e-08` | `2.38419e-07` | IPC_chg=+4.19%, attr(Scope=32.1%, BLP=67.9%) |
| `H3_Fairness_Tail (BLP_only)` | `spec2026_2.15` | 26 | `-2.07 (WstCore vs rank)` | `[N/A, N/A]` | `N/A` | `N/A` | `N/A` | `N/A` | Hrm:0.8001->0.8246, MaxReg:+0.51pp, imp_vs_rank=23/26, imp_vs_ch=25/26, Wst:53.51%->52.16%->50.09% (H1 W_p=1.00732e-05) |
| `H4a_PIM_QoS (BLP_only vs ATBLC_rank)` | `spec2026_2.15` | 9 | `-0.0005T` | `[-0.0148T, +0.0114T]` | `-0.022` | `0.948321` | `0.820312` | `1` | Wrst/Tgt:0.9077->0.9125, NI(+0.02T)=PASS |
| `H4b_PIM_QoS (BLP+L32 vs ATBLC_rank)` | `spec2026_2.15` | 9 | `+0.0020T` | `[-0.0108T, +0.0128T]` | `+0.107` | `0.756919` | `0.496094` | `1` | Wrst/Tgt:0.9077->0.9123, NI(+0.02T)=PASS |
| `H5_Lending_Synergy (BLP+L32 - BLP_only)` | `spec2026_2.15` | 26 | `-0.329` | `[-0.661, -0.028]` | `-0.385` | `0.0609395` | `0.187501` | `0.375003` | dWstCore=+0.18pp, dPREA=+358, dBaseN=-3.42 |
| `H1_Pure_BLP (BLP_only - ATBLC_rank)` | `spec2026_1.75` | 26 | `-3.301` | `[-4.167, -2.455]` | `-1.454` | `9.15629e-08` | `4.17233e-07` | `1.66893e-06` | IPC_chg=+4.81%, improved=23/26 |
| `H2_Rank+BLP (BLP_only - ATBLC_ch)` | `spec2026_1.75` | 26 | `-4.492` | `[-5.618, -3.365]` | `-1.518` | `4.28755e-08` | `1.78814e-07` | `5.36442e-07` | IPC_chg=+6.73%, attr(Scope=27.6%, BLP=72.4%) |
| `H3_Fairness_Tail (BLP_only)` | `spec2026_1.75` | 26 | `-3.52 (WstCore vs rank)` | `[N/A, N/A]` | `N/A` | `N/A` | `N/A` | `N/A` | Hrm:0.7416->0.7785, MaxReg:+0.62pp, imp_vs_rank=23/26, imp_vs_ch=24/26, Wst:62.76%->62.00%->58.48% (H1 W_p=4.17233e-07) |
| `H4a_PIM_QoS (BLP_only vs ATBLC_rank)` | `spec2026_1.75` | 13 | `-0.0017T` | `[-0.0053T, +0.0022T]` | `-0.234` | `0.416206` | `0.414307` | `1` | Wrst/Tgt:0.9126->0.9096, NI(+0.02T)=PASS |
| `H4b_PIM_QoS (BLP+L32 vs ATBLC_rank)` | `spec2026_1.75` | 13 | `-0.0029T` | `[-0.0084T, +0.0031T]` | `-0.262` | `0.362773` | `0.414307` | `1` | Wrst/Tgt:0.9126->0.9088, NI(+0.02T)=PASS |
| `H5_Lending_Synergy (BLP+L32 - BLP_only)` | `spec2026_1.75` | 26 | `-0.205` | `[-0.595, +0.165]` | `-0.206` | `0.302799` | `0.426142` | `0.426142` | dWstCore=-0.09pp, dPREA=-234, dBaseN=-0.90 |
| `H5_Lending_Synergy (BLP+L64 - BLP_only)` | `spec2006_3.0` | 16 | `+0.411` | `[+0.132, +0.732]` | `+0.649` | `0.0202577` | `0.0249634` | `0.0930176` | Host_IPC=12.1066 (-0.57%), WstCore=36.35% (+0.23pp), dPREA=-2, dBaseN=-3.32, m2_Holm=0.04225 |
| `H5_Lending_Synergy (BLP+L64 - BLP_only)` | `spec2026_2.15` | 26 | `-0.461` | `[-0.773, -0.173]` | `-0.576` | `0.00698278` | `0.0211271` | `0.0930176` | Host_IPC=40.9919 (+0.56%), WstCore=49.80% (-0.29pp), dPREA=+157, dBaseN=-6.03, m2_Holm=0.04225 |

## Control Ablation: `protect_actq_banks` Alone vs. Cross-Rank BLP Bypasses

Isolates `protect_actq_banks` (bank-level `actq` conflict avoidance during normal host scheduling, `0` BLP bypasses) on `AT-BLC (rank)` so `Delta_PureBLP` (`E-BLC (BLP only) - AT-BLC (rank+protect_actq)`) measures the pure effect of cross-rank BLP bypasses without `Useless_ACT` confounding.

| Regime | `Gate` | `AT-BLC (ch)` (`IPC, SD, ACT, Usl`) | `AT-BLC (rank)` (`IPC, SD, ACT, Usl`) | `AT-BLC (rank+protect_actq)` (`IPC, SD, ACT, Usl`) | `E-BLC (BLP only)` (`IPC, SD, ACT, Usl`) | `Delta_Protect (pp)` | `agg ΔSD; paired (mean ΔSD, IPC%, W_p, Holm)` |
|---|---|---|---|---|---|---|---|
| `spec2006_2.15` | **PASS** | `10.2275` (`38.85%`, `1056724`, `10377`) | `10.0761` (`39.76%`, `1040766`, `11050`) | `10.0463` (`39.94%`, `1033201`, `0`) | `10.9340` (`34.63%`, `1039716`, `0`) | `+0.18` | `-5.31` pp (`-4.771` pp, `+8.82%`, `W_p=3.05e-05`, `Holm=6.1e-05`, `16/16`) |
| `spec2006_3.0` | **PASS** | `11.6362` (`30.43%`, `1079014`, `14463`) | `11.5680` (`30.84%`, `1054143`, `15336`) | `11.4335` (`31.64%`, `1046828`, `0`) | `12.2058` (`27.03%`, `1022517`, `0`) | `+0.80` | `-4.61` pp (`-4.911` pp, `+7.81%`, `W_p=3.05e-05`, `Holm=6.1e-05`, `16/16`) |
| `spec2026_2.15` | **PASS** | `39.7954` (`12.54%`, `206288`, `2002`) | `40.1188` (`11.82%`, `174725`, `1692`) | `40.1824` (`11.68%`, `172540`, `0`) | `40.8163` (`10.30%`, `172238`, `0`) | `-0.14` | `-1.38` pp (`-1.747` pp, `+2.45%`, `W_p=1.13e-06`, `Holm=3.4e-06`, `24/26`) |
| `spec2026_1.75` | **PASS** | `38.2478` (`16.09%`, `238100`, `1706`) | `38.7031` (`15.09%`, `200324`, `1359`) | `38.8907` (`14.67%`, `198012`, `0`) | `39.8751` (`12.47%`, `193724`, `0`) | `-0.42` | `-2.20` pp (`-2.860` pp, `+4.17%`, `W_p=4.17e-07`, `Holm=1.67e-06`, `24/26`) |

## Statistical & Parity Methodology Notes

- **Wilcoxon Signed-Rank Configuration:** Paired tests explicitly drop near-zero ties (`nz = [x for x in diffs if abs(x) > 1e-12]`) and enforce `scipy.stats.wilcoxon(nz, zero_method='wilcox', alternative='two-sided', method='exact')` (exact null distribution; falls back to pure-Python normal approximation only when SciPy is absent or `n < 2`).
- **Holm-Bonferroni & Schema Notes (`H3`–`H5`):** `H1` (`m=4`), `H2` (`m=4`), `H4a` (`m=4`), and `H4b` (`m=4`) each adjust two-sided Wilcoxon `p` within their family, while `H5` pools `BLP+L32` and `BLP+L64` (`m=6`, yielding `Holm_p = 0.0930` vs. unpooled `m=2` `0.0423` shown in `Note`). `H3` summarizes tail/harmonic fairness descriptively (`N/A` in CI/`p`/Holm columns, referencing `H1` Wilcoxon `p` in `Note`), and `H4` evaluates non-inferiority (`CI_hi <= +0.02T`) separately in `Note`.
- **Channel-Scope No-Op Parity (`gate_channel_blp_noop`):** Comparing `ramulator/results/eblc_blp/gate_channel_blp_noop/exp_eblc.stats` (`--pim-scope channel --eblc-blp on --eblc-lending off`) against frozen `ramulator/results/_raw_stats/baseline_stats.tar.gz::spec2006/target2.15/exp_atblc.stats` shows **0 differences across all 1,622 shared scalar keys** (**1,669 total shared keys** including `47` `*_vec` vector keys parsed by `verify_blp_results.py`), with only the four zero-valued `ramulator.eblc_pim_blp_bypasses_0..3` counters added.
