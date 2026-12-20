# `E-BLC` QoS Control (`eblc_qos`) — DRAM & Statistical Verification Report

- Study dir: `ramulator/results/eblc/qos_study/step5_final_review_fixes_and_cross_regime_verification` | Scipy available: `True` | Bootstrap seed: `42` (`10,000` resamples)

## Automated Validation Gates

| Regime | `GATE_BASELINE` | `GATE_SAFETY` | `GATE_DRAM` | `GATE_UTIL_LEND` | `GATE_QOS` | `Max host_util` | `Max UselessACT Ratio` |
|---|---|---|---|---|---|---|---|
| `spec2006_2.15` | **PASS** | **PASS** | **PASS** | **FAIL(max_util=1.0303,lend=True)** | **PASS** | `1.0303` | `N/A` |
| `spec2006_3.0` | **PASS** | **PASS** | **PASS** | **FAIL(max_util=1.0196,lend=True)** | **PASS** | `1.0196` | `N/A` |
| `spec2006_high` | **PASS** | **PASS** | **PASS** | **FAIL(max_util=1.0323,lend=True)** | **PASS** | `1.0323` | `N/A` |

## Fairness, DRAM Accounting & QoS Control Metrics

| Regime | Variant | `IPC` | `Slowdown` | `HrmSpd` | `WstCore` | `ModePRA` | `PIMRowPRA` | `UselessACT` | `BlkLends` | `BlkBLPCyc` | `BoostTurns` | `MeanH_T` | `MeanP_T` | `Stdy/Tgt` | `Wrst/Tgt` | `QoS%` | `MaxUtil` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `spec2006_2.15` | AT-BLC (ch) | `10.2275` | `38.85%` | `0.5416` | `53.25%` | `86190` | `837` | `10377` | `0` | `0` | `0` | `39.86` | `64.00` | `0.9058` | `0.9180` | `100.00%` | `1.0039` |
| `spec2006_2.15` | E-BLC (BLP) | `10.9340` | `34.63%` | `0.5805` | `50.46%` | `53546` | `705` | `0` | `0` | `0` | `0` | `35.57` | `64.00` | `0.9049` | `0.9101` | `100.00%` | `1.0000` |
| `spec2006_2.15` | E-BLC (QoS) | `10.3268` | `38.26%` | `0.5463` | `52.58%` | `88207` | `177` | `N/A` | `0` | `0` | `0` | `45.60` | `64.00` | `0.9627` | `0.9686` | `100.00%` | `1.0303` |
| `spec2006_2.15` | E-BLC (BLP+QoS) | `11.1722` | `33.21%` | `0.5958` | `47.13%` | `54632` | `135` | `N/A` | `0` | `71022` | `0` | `42.51` | `64.00` | `0.9637` | `0.9656` | `100.00%` | `1.0000` |
| `spec2006_2.15` | E-BLC (Full) | `11.1601` | `33.28%` | `0.5971` | `47.07%` | `54685` | `118` | `N/A` | `15262` | `64950` | `0` | `42.70` | `64.00` | `0.9609` | `0.9673` | `100.00%` | `1.0000` |
| `spec2006_3.0` | AT-BLC (ch) | `11.6362` | `30.43%` | `0.6448` | `42.10%` | `53342` | `134` | `14463` | `0` | `0` | `0` | `77.10` | `64.00` | `0.9105` | `0.9122` | `100.00%` | `1.0039` |
| `spec2006_3.0` | E-BLC (BLP) | `12.2058` | `27.03%` | `0.6855` | `36.12%` | `31283` | `23` | `0` | `0` | `0` | `0` | `74.93` | `64.00` | `0.9076` | `0.9098` | `100.00%` | `1.0000` |
| `spec2006_3.0` | E-BLC (QoS) | `11.6686` | `30.24%` | `0.6496` | `40.76%` | `52039` | `77` | `N/A` | `0` | `0` | `0` | `86.54` | `64.00` | `0.9654` | `0.9690` | `100.00%` | `1.0196` |
| `spec2006_3.0` | E-BLC (Full) | `12.3156` | `26.37%` | `0.6879` | `36.35%` | `31193` | `51` | `N/A` | `8071` | `28857` | `0` | `82.64` | `64.00` | `0.9637` | `0.9674` | `100.00%` | `1.0000` |
| `spec2006_high` | AT-BLC (ch) | `2.6667` | `50.37%` | `0.4972` | `52.72%` | `121581` | `2313` | `37539` | `0` | `0` | `0` | `42.51` | `64.00` | `0.9061` | `0.9143` | `100.00%` | `1.0020` |
| `spec2006_high` | E-BLC (QoS) | `2.7144` | `49.48%` | `0.5058` | `52.08%` | `125802` | `324` | `N/A` | `0` | `0` | `0` | `48.15` | `64.00` | `0.9615` | `0.9708` | `100.00%` | `1.0323` |
| `spec2006_high` | E-BLC (Full) | `3.0780` | `42.72%` | `0.5743` | `45.54%` | `74119` | `94` | `N/A` | `23467` | `58850` | `0` | `45.45` | `64.00` | `0.9579` | `0.9680` | `100.00%` | `1.0000` |

## Formal Statistical Hypothesis Tests

| Hypothesis | Regime | `n` | Mean Delta | `95% Boot CI` | Cohen `d_z` | Paired-`t p` | Wilcoxon `p` | Holm `p_adj` | Details |
|---|---|---|---|---|---|---|---|---|---|
| `Q1_QoS_vs_ATBLC` | `spec2006_2.15` | 16 | `-0.456` | `[-0.978, +0.020]` | `-0.436` | `0.101836` | `0.0934448` | `0.130798` | IPC_chg=+0.85%, imp=11/16, dWst=-0.67pp, dHrm=+0.0047 |
| `Q1_QoS_vs_ATBLC` | `spec2006_3.0` | 16 | `-0.432` | `[-0.836, +0.014]` | `-0.475` | `0.0767998` | `0.0653992` | `0.130798` | IPC_chg=+0.72%, imp=13/16, dWst=-1.34pp, dHrm=+0.0048 |
| `Q1_QoS_vs_ATBLC` | `spec2006_high` | 16 | `-0.861` | `[-1.190, -0.535]` | `-1.241` | `0.000169768` | `0.000762939` | `0.00228882` | IPC_chg=+1.74%, imp=13/16, dWst=-0.64pp, dHrm=+0.0086 |
| `Q2_BLP_QoS_vs_BLP` | `spec2006_2.15` | 16 | `-1.427` | `[-2.271, -0.441]` | `-0.727` | `0.010782` | `0.00762939` | `0.00762939` | IPC_chg=+2.56%, imp=14/16, dWst=-3.33pp, dHrm=+0.0153 |
| `Q3_Full_vs_ATBLC` | `spec2006_2.15` | 16 | `-5.459` | `[-6.364, -4.589]` | `-2.926` | `6.08135e-09` | `3.05176e-05` | `9.15527e-05` | IPC_chg=+10.14%, imp=16/16, dWst=-6.18pp, dHrm=+0.0555 |
| `Q3_Full_vs_ATBLC` | `spec2006_3.0` | 16 | `-4.211` | `[-5.072, -3.333]` | `-2.305` | `1.43994e-07` | `3.05176e-05` | `9.15527e-05` | IPC_chg=+6.63%, imp=16/16, dWst=-5.75pp, dHrm=+0.0431 |
| `Q3_Full_vs_ATBLC` | `spec2006_high` | 16 | `-7.749` | `[-9.229, -6.598]` | `-2.754` | `1.37608e-08` | `3.05176e-05` | `9.15527e-05` | IPC_chg=+15.68%, imp=16/16, dWst=-7.18pp, dHrm=+0.0771 |
| `Q4_JobQoS (Full - ATBLC_ch)` | `spec2006_2.15` | 7 | `+0.0557T` | `[+0.0496T, +0.0618T]` | `+6.225` | `3.19305e-06` | `0.015625` | `0.03125` | Wrst/T:0.9180->0.9673 |
| `Q4_JobQoS (Full - ATBLC_ch)` | `spec2006_3.0` | 4 | `+0.0524T` | `[+0.0492T, +0.0556T]` | `+13.813` | `0.000104106` | `0.125` | `0.125` | Wrst/T:0.9122->0.9674 |
| `Q4_JobQoS (Full - ATBLC_ch)` | `spec2006_high` | 9 | `+0.0510T` | `[+0.0467T, +0.0546T]` | `+7.882` | `1.08844e-08` | `0.00390625` | `0.0117188` | Wrst/T:0.9143->0.9680 |

## Methodology & Provenance Footnotes

- **Wilcoxon Exact Enforcement:** All paired tests (`Q1`–`Q4`) drop near-zero ties (`abs(x) <= 1e-12`) and enforce `scipy.stats.wilcoxon(nz, zero_method='wilcox', alternative='two-sided', method='exact')` (exact null distribution even when `|ΔSD|` ties occur, resolving `Q3 spec2006_2.15` falling back from `0.0004368` `'approx'` to `3.05176e-05` exact).
- **Provenance Parity (`ef74348` vs. `a8ea09c`):** The 15 `SPEC CPU2006` Step 6 runs executed immediately prior to `git commit` `a8ea09c` on the same `Controller.h` working tree (`qos_p_boost_active` hysteresis and `max(0, consecutive_host - turn_lent_consumed)` clamping, verified by `Max host_util = 1.0000` and `spec2006_1.25` `80.00%` QoS), so `ef74348`-tagged `SPEC2006` and `a8ea09c`-tagged `SPEC2026` Step 6 directories ran identical scheduling logic.
- **`Q4_JobQoS` (`SPEC2026 2.15x`) Tail Note:** Wide bootstrap CI (`[-0.0712T, +0.0875T]`) is driven by `mix1 ch0 j3 = 984,070` ticks (`0.6538x` of target), where host cores drained early near the end of `mix1` and let PIM execute nearly solo close to `PIM-Only` (`0.465x`).
- **`spec2026_1.25_qos` Channel-Job Count Note:** `Ch_Jobs_Meeting_QoS_Pct = 82.96%` spans `ChJobs = 135` completed channel jobs (`mix0 = [21, 21, 20, 21]` = `83`, where Channel 2 lagged by 1 job at exit; `mix1 = [13, 13, 13, 13]` = `52`).
- **Embedded `AT-BLC` Caveat in Tighter-Target Step 6 Folders:** Tighter-target Step 6 folders (`spec2006_{1.25,1.50}_*` and `spec2026_{1.25,1.50,1.75}_*`) embed reused `target2.15` `AT-BLC` rows (`10.2275` / `39.7954` IPC); use regime-matched `AT-BLC` from `prea_lookahead_study/runs/spec2006_{1.25,1.50}_prea_look/` (`1.25x`: `5.8414` IPC, `0/29` met; `1.50x`: `7.5177` IPC, `100.00%` met) and `ramulator/results/spec2026/target{1.75,1.5,1.25}/` instead.
