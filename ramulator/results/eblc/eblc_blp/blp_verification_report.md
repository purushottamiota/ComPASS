# `E-BLC` Rank-Level Parallelism (`eblc_blp`) Verification Report

- Scipy available: `True` | Bootstrap seed: `42` (`10,000` resamples)

## Automated Validation Gates

| Regime | `GATE_BASELINE` | `GATE_SAFETY` | `GATE_DRAM` | `GATE_COUNTERS` | `GATE_QOS` | `BLP Ch Min..Max` | `PIM_BLP` | `UselessACT Ratio` | `CAS Diff` |
|---|---|---|---|---|---|---|---|---|---|
| `spec2006_2.15` | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | `60274..63038` | `1600` | `0.000` | `1.24%` |
| `spec2006_3.0` | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | `44469..46221` | `128` | `0.000` | `1.57%` |
| `spec2026_2.15` | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | `16548..43514` | `2720` | `0.000` | `0.17%` |
| `spec2026_1.75` | **PASS** | **PASS** | **PASS** | **PASS** | **PASS** | `26016..57546` | `4000` | `0.000` | `0.78%` |

## Attribution Waterfall (`Slowdown_Pct`)

> **Architectural Scope Note:** ComPASS §5.1 models channel-wide `PIM-ACT` (`pim_scope = channel`). Independent per-rank mode tracking (`pim_scope = rank`, separate `CS0`/`CS1` `PREA` domains) is an explicit architectural assumption evaluated via the `Delta_Scope` (`AT-BLC (rank) - AT-BLC (ch)`) vs. `Delta_BLP` (`E-BLC (BLP) - AT-BLC (rank)`) decomposition below.

| Regime | `AT-BLC (ch)` | `AT-BLC (rank)` | `E-BLC (BLP only)` | `E-BLC (BLP+Lend32)` | `Delta_Scope (pp)` | `Delta_BLP (pp)` | `Delta_Lend (pp)` | `Total Delta (pp)` |
|---|---|---|---|---|---|---|---|---|
| `spec2006_2.15` | `9.5241` (`40.93%`) | `9.3803` (`41.82%`) | `10.3564` (`35.77%`) | `10.5066` (`34.84%`) | `+0.89` | `-6.05` | `-0.93` | `-6.09` |
| `spec2006_3.0` | `10.9481` (`32.10%`) | `10.9606` (`32.02%`) | `11.5607` (`28.30%`) | `11.6142` (`27.97%`) | `-0.08` | `-3.72` | `-0.33` | `-4.13` |
| `spec2026_2.15` | `39.5019` (`12.87%`) | `39.9113` (`11.96%`) | `40.6768` (`10.26%`) | `40.5932` (`10.45%`) | `-0.91` | `-1.70` | `+0.19` | `-2.42` |
| `spec2026_1.75` | `38.1562` (`15.95%`) | `38.7112` (`14.77%`) | `39.6222` (`12.71%`) | `39.7208` (`12.48%`) | `-1.18` | `-2.06` | `-0.23` | `-3.47` |

## Causal Mechanism & DRAM Metrics Table

| Regime | Variant | `Slowdown` | `HrmSpd` | `WstCore` | `HostLat(ns)` | `ACT/HLine` | `WstACT/Sw` | `ModePRA` | `StallCyc` | `UselessACT` | `HostBLP (chMin..Max)` | `PIM_BLP` | `Lent(C/G)` | `WinHBW+PIMBW` | `PerJobXtra` | `MeanBaseN` | `Stdy/Tgt` | `Wrst/Tgt` | `QoS%` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `spec2006_2.15` | AT-BLC (ch) | `40.93%` | `0.5223` | `56.57%` | `218.32` | `0.957` | `0.41` | `89745` | `9234584` | `20789` | `0` | `0` | `0/0` | `30.12` | `923895.0` | `46.61` | `0.9001` | `0.9096` | `100.00%` |
| `spec2006_2.15` | AT-BLC (rank) | `41.82%` | `0.5199` | `53.04%` | `219.40` | `0.938` | `0.28` | `58856` | `7091090` | `21429` | `0` | `0` | `0/0` | `30.00` | `915934.0` | `44.51` | `0.9012` | `0.9114` | `100.00%` |
| `spec2006_2.15` | E-BLC (BLP) | `35.77%` | `0.5727` | `50.34%` | `191.46` | `0.929` | `0.10` | `57934` | `6794355` | `0` | `244525 (60274..63038)` | `1600` | `0/0` | `31.76` | `844777.5` | `37.53` | `0.9094` | `0.9121` | `100.00%` |
| `spec2006_2.15` | E-BLC (BLP+L32) | `34.84%` | `0.5828` | `49.63%` | `192.24` | `0.931` | `0.14` | `56100` | `6392354` | `0` | `249526 (61826..63608)` | `704` | `8000/8030` | `32.16` | `816825.3` | `33.89` | `0.9033` | `0.9073` | `100.00%` |
| `spec2006_3.0` | AT-BLC (ch) | `32.10%` | `0.6296` | `45.08%` | `186.15` | `0.969` | `0.87` | `58175` | `6232112` | `23946` | `0` | `0` | `0/0` | `29.10` | `990137.6` | `81.92` | `0.9060` | `0.9142` | `100.00%` |
| `spec2006_3.0` | AT-BLC (rank) | `32.02%` | `0.6273` | `44.63%` | `186.10` | `0.951` | `0.79` | `38665` | `4739962` | `24377` | `0` | `0` | `0/0` | `28.95` | `1000998.0` | `81.63` | `0.9050` | `0.9084` | `100.00%` |
| `spec2006_3.0` | E-BLC (BLP) | `28.30%` | `0.6727` | `38.03%` | `163.21` | `0.933` | `0.28` | `34207` | `4018649` | `0` | `180287 (44469..46221)` | `128` | `0/0` | `30.87` | `855510.6` | `76.47` | `0.9063` | `0.9097` | `100.00%` |
| `spec2006_3.0` | E-BLC (BLP+L32) | `27.97%` | `0.6817` | `36.64%` | `164.30` | `0.932` | `0.27` | `33495` | `3920915` | `0` | `186246 (46227..47083)` | `0` | `5261/5274` | `31.48` | `831446.9` | `70.66` | `0.9032` | `0.9066` | `100.00%` |
| `spec2006_3.0` | E-BLC (BLP+L64) | `27.79%` | `0.6820` | `36.61%` | `164.92` | `0.931` | `0.25` | `33174` | `3914597` | `0` | `185279 (45960..47019)` | `64` | `6161/6184` | `31.51` | `818279.6` | `70.33` | `0.9031` | `0.9059` | `100.00%` |
| `spec2026_2.15` | AT-BLC (ch) | `12.87%` | `0.7847` | `53.55%` | `135.21` | `0.238` | `1.53` | `56650` | `5840890` | `2636` | `0` | `0` | `0/0` | `31.38` | `986333.2` | `64.65` | `0.9056` | `0.9156` | `100.00%` |
| `spec2026_2.15` | AT-BLC (rank) | `11.96%` | `0.7969` | `52.69%` | `129.89` | `0.206` | `1.60` | `36924` | `4471674` | `2396` | `0` | `0` | `0/0` | `32.12` | `957371.6` | `69.99` | `0.8880` | `0.9129` | `100.00%` |
| `spec2026_2.15` | E-BLC (BLP) | `10.26%` | `0.8195` | `50.95%` | `124.19` | `0.205` | `1.56` | `37088` | `4515864` | `0` | `121652 (16548..43514)` | `2720` | `0/0` | `33.63` | `898518.6` | `64.09` | `0.8827` | `0.9126` | `100.00%` |
| `spec2026_2.15` | E-BLC (BLP+L32) | `10.45%` | `0.8176` | `51.28%` | `125.79` | `0.206` | `1.59` | `37704` | `4575020` | `0` | `123400 (18114..44067)` | `2016` | `7448/7452` | `33.53` | `906054.4` | `57.00` | `0.8776` | `0.9091` | `100.00%` |
| `spec2026_2.15` | E-BLC (BLP+L64) | `10.44%` | `0.8191` | `50.70%` | `126.91` | `0.206` | `1.58` | `37246` | `4501085` | `0` | `129892 (18742..47307)` | `2240` | `8575/8581` | `33.77` | `893585.6` | `56.37` | `0.8789` | `0.9088` | `100.00%` |
| `spec2026_1.75` | AT-BLC (ch) | `15.95%` | `0.7237` | `63.64%` | `168.99` | `0.275` | `1.37` | `88708` | `8736022` | `2328` | `0` | `0` | `0/0` | `31.70` | `951976.8` | `32.49` | `0.9054` | `0.9189` | `100.00%` |
| `spec2026_1.75` | AT-BLC (rank) | `14.77%` | `0.7420` | `61.91%` | `159.91` | `0.226` | `1.43` | `54304` | `6416768` | `2220` | `0` | `0` | `0/0` | `32.46` | `919352.2` | `38.42` | `0.8954` | `0.9100` | `100.00%` |
| `spec2026_1.75` | E-BLC (BLP) | `12.71%` | `0.7718` | `60.75%` | `154.88` | `0.227` | `1.43` | `55436` | `6634700` | `0` | `164950 (26016..57546)` | `4000` | `0/0` | `33.90` | `885409.7` | `31.07` | `0.8957` | `0.9110` | `100.00%` |
| `spec2026_1.75` | E-BLC (BLP+L32) | `12.48%` | `0.7740` | `60.73%` | `153.74` | `0.227` | `1.42` | `55390` | `6644142` | `0` | `163398 (24012..57033)` | `4128` | `4744/4749` | `33.81` | `884131.5` | `29.53` | `0.8961` | `0.9103` | `100.00%` |

## Formal Statistical Hypothesis Tests (`H1–H5`)

| Hypothesis | Regime | `n` | Mean Delta | `95% Boot CI` | Cohen `d_z` | Paired-`t p` | Wilcoxon `p` | Holm `p_adj` | Details |
|---|---|---|---|---|---|---|---|---|---|
| `H1_Pure_BLP (BLP_only - ATBLC_rank)` | `spec2006_2.15` | 16 | `-5.471` | `[-6.586, -4.364]` | `-2.330` | `1.25165e-07` | `3.05176e-05` | `6.10352e-05` | IPC_chg=+10.34%, improved=16/16 |
| `H2_Rank+BLP (BLP_only - ATBLC_ch)` | `spec2006_2.15` | 16 | `-5.006` | `[-6.401, -3.874]` | `-1.849` | `2.22991e-06` | `3.05176e-05` | `6.10352e-05` | IPC_chg=+9.68%, attr(Scope=-17.2%, BLP=117.2%) |
| `H3_Fairness_Tail (BLP_only)` | `spec2006_2.15` | 16 | `-2.70 (WstCore vs rank)` | `[N/A, N/A]` | `N/A` | `N/A` | `N/A` | `N/A` | Hrm:0.5199->0.5727, MaxReg:-2.29pp, imp_vs_rank=16/16, imp_vs_ch=16/16, Wst:56.57%->53.04%->50.34% (H1 W_p=3.05176e-05) |
| `H4a_PIM_QoS (BLP_only vs ATBLC_rank)` | `spec2006_2.15` | 7 | `+0.0059T` | `[+0.0008T, +0.0106T]` | `+0.822` | `0.0724897` | `0.109375` | `0.4375` | Wrst/Tgt:0.9114->0.9121, NI(+0.02T)=PASS |
| `H4b_PIM_QoS (BLP+L32 vs ATBLC_rank)` | `spec2006_2.15` | 7 | `+0.0001T` | `[-0.0042T, +0.0040T]` | `+0.015` | `0.970286` | `0.9375` | `1` | Wrst/Tgt:0.9114->0.9073, NI(+0.02T)=PASS |
| `H5_Lending_Synergy (BLP+L32 - BLP_only)` | `spec2006_2.15` | 16 | `-0.970` | `[-1.426, -0.491]` | `-0.976` | `0.00141054` | `0.00335693` | `0.0201416` | dWstCore=-0.71pp, dPREA=-1834, dBaseN=-3.64 |
| `H1_Pure_BLP (BLP_only - ATBLC_rank)` | `spec2006_3.0` | 16 | `-4.382` | `[-5.251, -3.471]` | `-2.314` | `1.37028e-07` | `3.05176e-05` | `6.10352e-05` | IPC_chg=+7.14%, improved=16/16 |
| `H2_Rank+BLP (BLP_only - ATBLC_ch)` | `spec2006_3.0` | 16 | `-4.184` | `[-5.026, -3.357]` | `-2.337` | `1.20255e-07` | `3.05176e-05` | `6.10352e-05` | IPC_chg=+6.76%, attr(Scope=2.1%, BLP=97.9%) |
| `H3_Fairness_Tail (BLP_only)` | `spec2006_3.0` | 16 | `-6.60 (WstCore vs rank)` | `[N/A, N/A]` | `N/A` | `N/A` | `N/A` | `N/A` | Hrm:0.6273->0.6727, MaxReg:-0.55pp, imp_vs_rank=16/16, imp_vs_ch=16/16, Wst:45.08%->44.63%->38.03% (H1 W_p=3.05176e-05) |
| `H4a_PIM_QoS (BLP_only vs ATBLC_rank)` | `spec2006_3.0` | 4 | `+0.0005T` | `[-0.0031T, +0.0047T]` | `+0.106` | `0.845008` | `1` | `1` | Wrst/Tgt:0.9084->0.9097, NI(+0.02T)=PASS |
| `H4b_PIM_QoS (BLP+L32 vs ATBLC_rank)` | `spec2006_3.0` | 4 | `-0.0021T` | `[-0.0052T, +0.0009T]` | `-0.599` | `0.316644` | `0.625` | `1` | Wrst/Tgt:0.9084->0.9066, NI(+0.02T)=PASS |
| `H5_Lending_Synergy (BLP+L32 - BLP_only)` | `spec2006_3.0` | 16 | `-0.810` | `[-1.252, -0.280]` | `-0.784` | `0.00680967` | `0.00918579` | `0.045929` | dWstCore=-1.39pp, dPREA=-712, dBaseN=-5.80 |
| `H1_Pure_BLP (BLP_only - ATBLC_rank)` | `spec2026_2.15` | 26 | `-2.083` | `[-2.660, -1.503]` | `-1.369` | `2.57571e-07` | `8.34465e-07` | `3.33786e-06` | IPC_chg=+2.76%, improved=23/26 |
| `H2_Rank+BLP (BLP_only - ATBLC_ch)` | `spec2026_2.15` | 26 | `-3.172` | `[-4.001, -2.339]` | `-1.437` | `1.12466e-07` | `5.96046e-07` | `1.78814e-06` | IPC_chg=+4.29%, attr(Scope=34.9%, BLP=65.1%) |
| `H3_Fairness_Tail (BLP_only)` | `spec2026_2.15` | 26 | `-1.74 (WstCore vs rank)` | `[N/A, N/A]` | `N/A` | `N/A` | `N/A` | `N/A` | Hrm:0.7969->0.8195, MaxReg:+0.32pp, imp_vs_rank=23/26, imp_vs_ch=23/26, Wst:53.55%->52.69%->50.95% (H1 W_p=8.34465e-07) |
| `H4a_PIM_QoS (BLP_only vs ATBLC_rank)` | `spec2026_2.15` | 9 | `-0.0100T` | `[-0.0643T, +0.0455T]` | `-0.107` | `0.755989` | `0.820312` | `1` | Wrst/Tgt:0.9129->0.9126, NI(+0.02T)=CHECK |
| `H4b_PIM_QoS (BLP+L32 vs ATBLC_rank)` | `spec2026_2.15` | 10 | `-0.0050T` | `[-0.0236T, +0.0071T]` | `-0.181` | `0.581255` | `0.625` | `1` | Wrst/Tgt:0.9129->0.9091, NI(+0.02T)=PASS |
| `H5_Lending_Synergy (BLP+L32 - BLP_only)` | `spec2026_2.15` | 26 | `+0.196` | `[-0.115, +0.546]` | `+0.225` | `0.261609` | `0.455874` | `0.911749` | dWstCore=+0.33pp, dPREA=+616, dBaseN=-7.09 |
| `H1_Pure_BLP (BLP_only - ATBLC_rank)` | `spec2026_1.75` | 26 | `-2.579` | `[-3.483, -1.727]` | `-1.128` | `5.4229e-06` | `4.17233e-06` | `1.2517e-05` | IPC_chg=+3.77%, improved=21/26 |
| `H2_Rank+BLP (BLP_only - ATBLC_ch)` | `spec2026_1.75` | 26 | `-4.077` | `[-5.220, -2.920]` | `-1.351` | `3.22185e-07` | `1.78814e-07` | `7.15256e-07` | IPC_chg=+6.22%, attr(Scope=36.4%, BLP=63.6%) |
| `H3_Fairness_Tail (BLP_only)` | `spec2026_1.75` | 26 | `-1.16 (WstCore vs rank)` | `[N/A, N/A]` | `N/A` | `N/A` | `N/A` | `N/A` | Hrm:0.7420->0.7718, MaxReg:+0.45pp, imp_vs_rank=21/26, imp_vs_ch=24/26, Wst:63.64%->61.91%->60.75% (H1 W_p=4.17233e-06) |
| `H4a_PIM_QoS (BLP_only vs ATBLC_rank)` | `spec2026_1.75` | 15 | `+0.0012T` | `[-0.0013T, +0.0037T]` | `+0.223` | `0.402696` | `0.524475` | `1` | Wrst/Tgt:0.9100->0.9110, NI(+0.02T)=PASS |
| `H4b_PIM_QoS (BLP+L32 vs ATBLC_rank)` | `spec2026_1.75` | 15 | `+0.0009T` | `[-0.0005T, +0.0023T]` | `+0.311` | `0.248683` | `0.302795` | `1` | Wrst/Tgt:0.9100->0.9103, NI(+0.02T)=PASS |
| `H5_Lending_Synergy (BLP+L32 - BLP_only)` | `spec2026_1.75` | 26 | `-0.276` | `[-0.632, +0.039]` | `-0.309` | `0.128138` | `0.264343` | `0.793029` | dWstCore=-0.02pp, dPREA=-46, dBaseN=-1.54 |
| `H5_Lending_Synergy (BLP+L64 - BLP_only)` | `spec2006_3.0` | 16 | `-0.854` | `[-1.292, -0.299]` | `-0.798` | `0.00607121` | `0.0109863` | `0.045929` | Host_IPC=11.6432 (+1.33%), WstCore=36.61% (-1.42pp), dPREA=-1033, dBaseN=-6.13, m2_Holm=0.02197 |
| `H5_Lending_Synergy (BLP+L64 - BLP_only)` | `spec2026_2.15` | 26 | `+0.130` | `[-0.186, +0.483]` | `+0.148` | `0.457249` | `0.915803` | `0.915803` | Host_IPC=40.5980 (-0.10%), WstCore=50.70% (-0.25pp), dPREA=+158, dBaseN=-7.72, m2_Holm=0.9158 |

## Control Ablation: `protect_actq_banks` Alone vs. Cross-Rank BLP Bypasses

Isolates `protect_actq_banks` (bank-level `actq` conflict avoidance during normal host scheduling, `0` BLP bypasses) on `AT-BLC (rank)` so `Delta_PureBLP` (`E-BLC (BLP only) - AT-BLC (rank+protect_actq)`) measures the pure effect of cross-rank BLP bypasses without `Useless_ACT` confounding.

| Regime | `Gate` | `AT-BLC (ch)` (`IPC, SD, ACT, Usl`) | `AT-BLC (rank)` (`IPC, SD, ACT, Usl`) | `AT-BLC (rank+protect_actq)` (`IPC, SD, ACT, Usl`) | `E-BLC (BLP only)` (`IPC, SD, ACT, Usl`) | `Delta_Protect (pp)` | `agg ΔSD; paired (mean ΔSD, IPC%, W_p, Holm)` |
|---|---|---|---|---|---|---|---|
| `spec2006_2.15` | **PASS** | `9.5241` (`40.93%`, `1063037`, `20789`) | `9.3803` (`41.82%`, `1034501`, `21429`) | `9.5774` (`40.60%`, `1030430`, `0`) | `10.3564` (`35.77%`, `1036807`, `0`) | `-1.22` | `-4.83` pp (`-4.556` pp, `+8.51%`, `W_p=3.05e-05`, `Holm=6.1e-05`, `16/16`) |
| `spec2006_3.0` | **PASS** | `10.9481` (`32.10%`, `1074277`, `23946`) | `10.9606` (`32.02%`, `1053452`, `24377`) | `10.9791` (`31.91%`, `1037096`, `0`) | `11.5607` (`28.30%`, `1016722`, `0`) | `-0.11` | `-3.61` pp (`-3.952` pp, `+6.34%`, `W_p=3.05e-05`, `Holm=6.1e-05`, `16/16`) |
| `spec2026_2.15` | **PASS** | `39.5019` (`12.87%`, `207255`, `2636`) | `39.9113` (`11.96%`, `180016`, `2396`) | `39.9364` (`11.91%`, `176863`, `0`) | `40.6768` (`10.26%`, `178570`, `0`) | `-0.05` | `-1.65` pp (`-1.887` pp, `+2.46%`, `W_p=8.34e-07`, `Holm=2.5e-06`, `22/26`) |
| `spec2026_1.75` | **PASS** | `38.1562` (`15.95%`, `248445`, `2328`) | `38.7112` (`14.77%`, `202184`, `2220`) | `38.6437` (`14.92%`, `196804`, `0`) | `39.6222` (`12.71%`, `204415`, `0`) | `+0.15` | `-2.21` pp (`-2.706` pp, `+3.84%`, `W_p=4.17e-07`, `Holm=1.67e-06`, `24/26`) |

## Statistical & Parity Methodology Notes

- **Wilcoxon Signed-Rank Configuration:** Paired tests explicitly drop near-zero ties (`nz = [x for x in diffs if abs(x) > 1e-12]`) and enforce `scipy.stats.wilcoxon(nz, zero_method='wilcox', alternative='two-sided', method='exact')` (exact null distribution; falls back to pure-Python normal approximation only when SciPy is absent or `n < 2`).
- **Holm-Bonferroni & Schema Notes (`H3`–`H5`):** `H1` (`m=4`), `H2` (`m=4`), `H4a` (`m=4`), and `H4b` (`m=4`) each adjust two-sided Wilcoxon `p` within their family, while `H5` pools `BLP+L32` and `BLP+L64` (`m=6`, yielding `spec2006_3.0` `Holm_p=0.04593` vs. unpooled `m=2` `0.02197`, `spec2026_2.15` `Holm_p=0.9158` vs. unpooled `m=2` `0.9158`). `H3` summarizes tail/harmonic fairness descriptively (`N/A` in CI/`p`/Holm columns, referencing `H1` Wilcoxon `p` in `Note`), and `H4` evaluates non-inferiority (`CI_hi <= +0.02T`) separately in `Note`.
- **Channel-Scope No-Op Parity (`gate_channel_blp_noop`):** Comparing `ramulator/results/eblc/eblc_blp/gate_channel_blp_noop/exp_eblc.stats` (`--pim-scope channel --eblc-blp on --eblc-lending off`) against `ramulator/results/spec2006/target2.15/exp_atblc.stats` showed **0 differences across all 1,686 shared scalar keys** (**1,733 total shared keys** including `47` `*_vec` vector keys parsed by `verify_blp_results.py`), with `12` newly added counter keys (`0` non-zero).
