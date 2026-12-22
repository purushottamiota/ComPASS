# Decoupled `base_N` Lending & Tight-Deadline (`1.25x`) E-BLC Study
All **74** configurations below were generated on the verified post-fix [Controller.h](../../../src/Controller.h) build against iso-timing JESD209-5C baselines (`ramulator/configs/LPDDR5-PIM.cfg` untouched): `1.25x`, `1.5x`, and `1.75x` use `2M` instructions (`595049a`, matching `11–28` PIM jobs), while `2.15x` and `3.0x` in `decoupled_lending/` were updated to **`6M` instructions (`expected_limit_insts = 6,000,000`, commit `e1842c8`)** so all loose-target runs also execute `12–29` (`>= 10`) PIM jobs against the regenerated `6M` baselines in `ramulator/results/{spec2006,spec2026}/target{2.15,3.0}/`. Iso-timing comparators (`AT-BLC`, `Full (lend=off)` at `2M`) are taken from those matching baselines and [jedec_blp_and_coupled_lending_ablation](../jedec_blp_and_coupled_lending_ablation/).

## Directory Layout
- [all_results_summary.csv](all_results_summary.csv) — Machine-readable summary across all 74 runs.
- `parity_gates/` — Exact `E-BLC == AT-BLC` verification under `channel` ([channel_2.15](parity_gates/channel_2.15/)) and `rank` ([rank_2.15](parity_gates/rank_2.15/)) scopes.
- `decoupled_lending/{spec2006,spec2026}/{1.5,1.75,2.15,3.0}/` — Uniform decoupled-`base_N` matrix across `base_ch_s32`, `base_ch_adapt`, `blp_s32`/`blp_s64`, `full_s32`, and `full_adapt` (all 40 regime/config pairs).
- `tight_qos_1.25x/{spec2006,spec2026}/` — `1.25x` QoS stress matrix comparing **cold-start** (`warm=off`, including **everything ON except `warm_start`**) vs. **warm-start** (`warm=on`), `P<=128` vs. `P<=256`, and guard bands `gb00`–`gb04`.

## 1. Parity & Safety Verification
| Gate | Scope | Cases Verified | Diffs (16 cores `record_cycs` + 4ch `N_timeline`) | `Addr_Overflow_Reqs` | Result |
|---|---|---|---|---:|---|
| `parity_gates/channel_2.15` | `channel` | `all_flags_off`, `lending=on & max_epoch_lend=0` vs. `AT-BLC` | `0` diffs (`cpu_cyc=10988409`, `ipc=9.5241`) | `0` | **PASS** |
| `parity_gates/rank_2.15` | `rank` | `all_flags_off`, `lending=on & max_epoch_lend=0` vs. `AT-BLC` | `0` diffs (`cpu_cyc=10940643`, `ipc=9.3803`) | `0` | **PASS** |

Every `BLP`, `QoS`, and `Full` run in this archive records `Addr_Overflow_Reqs = 0` and `MaxUtil <= 1.0000` (`gt1_epochs = 0`).

## 2. Tight-Deadline (`1.25x`) Exploration: Cold-Start (`warm=off`) vs. Warm-Start (`warm=on`)
- **`all_no_warm_p256*`**: Enables **all E-BLC mechanisms except `eblc_qos_warm_start`** (`BLP + QoS + PREA-Look + Adaptive Lending + DecoupleN + P<=256`).
- **`gb01`–`gb04`**: Adds `+0.01` to `+0.04` early-warning margin to `[qos_thresh_low, recover, high_exit, high]` (default `gb00` = `0.00 / 0.03 / 0.04 / 0.06`).

### SPEC CPU2006 `1.25x`
| Config | Host IPC | SD% | WstCore SD% | Job QoS% | Ch QoS% | Wrst/Tgt | Mean `P` | LentCons | Mode PREA | Missed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `AT-BLC` (frozen) | 5.2643 | 67.35% | 80.45% | 0.00% | 0.00% | 1.197x | 64.0 | 0 | 389258 | all |
| `QoS` (`cold P128`, iso-JEDEC) | 5.2225 | 67.61% | 74.58% | 84.62% | 94.23% | 1.007x | 124.2 | 0 | 155652 | baseline |
| `Full` (`cold P128, lend=off`, iso-JEDEC) | 5.2042 | 67.72% | 74.25% | 73.08% | 93.27% | 1.008x | 124.4 | 0 | 95036 | baseline |
| [full_cold_p256](tight_qos_1.25x/spec2006/full_cold_p256/) | 5.1940 | 67.79% | 74.29% | **100.00%** | 100.00% | 0.999x | 125.0 | 0 | 93720 | `none` |
| [full_cold_p256_gb02](tight_qos_1.25x/spec2006/full_cold_p256_gb02/) | 5.2221 | 67.61% | 74.27% | **100.00%** | 100.00% | 0.996x | 126.4 | 0 | 92414 | `none` |
| [full_cold_p256_gb03](tight_qos_1.25x/spec2006/full_cold_p256_gb03/) | 5.2155 | 67.65% | 74.28% | **100.00%** | 100.00% | 0.996x | 126.4 | 0 | 92389 | `none` |
| [full_cold_p256_gb04](tight_qos_1.25x/spec2006/full_cold_p256_gb04/) | 5.2350 | 67.53% | 74.02% | **100.00%** | 100.00% | 0.995x | 127.6 | 0 | 91894 | `none` |
| [all_no_warm_p256](tight_qos_1.25x/spec2006/all_no_warm_p256/) | 5.1940 | 67.79% | 74.29% | **100.00%** | 100.00% | 0.999x | 125.0 | 0 | 93720 | `none` |
| [all_no_warm_p256_gb03](tight_qos_1.25x/spec2006/all_no_warm_p256_gb03/) | 5.2155 | 67.65% | 74.28% | **100.00%** | 100.00% | 0.996x | 126.4 | 0 | 92389 | `none` |
| [all_no_warm_p256_gb04](tight_qos_1.25x/spec2006/all_no_warm_p256_gb04/) | 5.2350 | 67.53% | 74.02% | **100.00%** | 100.00% | 0.995x | 127.6 | 0 | 91894 | `none` |
| [qos_warm_p128](tight_qos_1.25x/spec2006/qos_warm_p128/) | 5.2119 | 67.67% | 74.60% | 96.15% | 99.04% | 1.000x | 125.2 | 0 | 153671 | `mix0:sched[24] [m0:j24=887677(1.000x)]` |
| [qos_warm_p128_gb02](tight_qos_1.25x/spec2006/qos_warm_p128_gb02/) | 5.2134 | 67.67% | 74.63% | 96.15% | 99.04% | 1.000x | 127.9 | 0 | 151510 | `mix0:sched[24] [m0:j24=887479(1.000x)]` |
| [qos_warm_p256](tight_qos_1.25x/spec2006/qos_warm_p256/) | 5.1973 | 67.77% | 74.65% | 96.15% | 99.04% | 1.002x | 124.2 | 0 | 151943 | `mix0:sched[14] [m0:j14=889129(1.002x)]` |
| [qos_warm_p256_gb01](tight_qos_1.25x/spec2006/qos_warm_p256_gb01/) | 5.1823 | 67.86% | 74.65% | 96.15% | 99.04% | 1.001x | 126.0 | 0 | 150480 | `mix0:sched[23] [m0:j23=888678(1.001x)]` |
| [qos_warm_p256_gb02](tight_qos_1.25x/spec2006/qos_warm_p256_gb02/) | 5.2191 | 67.63% | 74.64% | 96.15% | 99.04% | 1.003x | 126.2 | 0 | 149650 | `mix0:sched[17] [m0:j17=889769(1.003x)]` |
| [full_warm_p256](tight_qos_1.25x/spec2006/full_warm_p256/) | 5.2380 | 67.51% | 74.33% | 92.31% | 98.08% | 1.002x | 124.0 | 0 | 93444 | `mix0:sched[8,18] [m0:j8=889429(1.002x), m0...` |
| [full_warm_p256_gb01](tight_qos_1.25x/spec2006/full_warm_p256_gb01/) | 5.2949 | 67.16% | 74.33% | 96.15% | 98.08% | 1.007x | 126.2 | 0 | 92597 | `mix0:sched[23] [m0:j23=894053(1.007x)]` |
| [full_warm_p256_gb02](tight_qos_1.25x/spec2006/full_warm_p256_gb02/) | 5.1757 | 67.90% | 74.71% | 92.31% | 98.08% | 1.006x | 125.8 | 0 | 92583 | `mix0:sched[14,23] [m0:j14=892432(1.006x), ...` |
| [full_warm_p256_gb03](tight_qos_1.25x/spec2006/full_warm_p256_gb03/) | 5.2248 | 67.59% | 74.32% | **100.00%** | 100.00% | 0.998x | 126.1 | 0 | 91685 | `none` |
| [all_warm_p256_gb03](tight_qos_1.25x/spec2006/all_warm_p256_gb03/) | 5.2248 | 67.59% | 74.32% | **100.00%** | 100.00% | 0.998x | 126.1 | 0 | 91685 | `none` |

### SPEC CPU2026 `1.25x`
| Config | Host IPC | SD% | WstCore SD% | Job QoS% | Ch QoS% | Wrst/Tgt | Mean `P` | LentCons | Mode PREA | Missed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `AT-BLC` (frozen) | 34.9432 | 23.21% | 83.80% | 0.00% | 0.00% | 1.268x | 64.0 | 0 | 276866 | all |
| `QoS` (`cold P128`, iso-JEDEC) | 32.2157 | 29.27% | 77.80% | 54.29% | 77.86% | 1.019x | 108.9 | 0 | 115458 | baseline |
| `Full` (`cold P128, lend=off`, iso-JEDEC) | 31.8503 | 30.13% | 77.15% | 65.71% | 78.57% | 1.019x | 107.4 | 0 | 75752 | baseline |
| [full_cold_p256](tight_qos_1.25x/spec2026/full_cold_p256/) | 32.0531 | 29.62% | 76.33% | 87.88% | 95.45% | 1.005x | 110.1 | 0 | 69406 | `mix0:sched[0,3]; mix1:sched[1,7] [m0:j0=89...` |
| [full_cold_p256_gb02](tight_qos_1.25x/spec2026/full_cold_p256_gb02/) | 31.2046 | 31.55% | 76.13% | 96.97% | 99.24% | 1.002x | 121.7 | 0 | 66203 | `mix1:sched[7] [m1:j7=888830(1.002x)]` |
| [full_cold_p256_gb03](tight_qos_1.25x/spec2026/full_cold_p256_gb03/) | 30.9750 | 32.07% | 76.22% | 93.94% | 98.48% | 1.004x | 120.9 | 0 | 65850 | `mix1:sched[2,10] [m1:j2=890936(1.004x), m1...` |
| [full_cold_p256_gb04](tight_qos_1.25x/spec2026/full_cold_p256_gb04/) | 30.8635 | 32.29% | 76.06% | 96.97% | 99.24% | 1.006x | 122.5 | 0 | 65024 | `mix0:sched[3] [m0:j3=892761(1.006x)]` |
| [all_no_warm_p256](tight_qos_1.25x/spec2026/all_no_warm_p256/) | 32.0531 | 29.62% | 76.33% | 87.88% | 95.45% | 1.005x | 110.1 | 0 | 69406 | `mix0:sched[0,3]; mix1:sched[1,7] [m0:j0=89...` |
| [all_no_warm_p256_gb03](tight_qos_1.25x/spec2026/all_no_warm_p256_gb03/) | 30.9750 | 32.07% | 76.22% | 93.94% | 98.48% | 1.004x | 120.9 | 0 | 65850 | `mix1:sched[2,10] [m1:j2=890936(1.004x), m1...` |
| [all_no_warm_p256_gb04](tight_qos_1.25x/spec2026/all_no_warm_p256_gb04/) | 30.8635 | 32.29% | 76.06% | 96.97% | 99.24% | 1.006x | 122.5 | 0 | 65024 | `mix0:sched[3] [m0:j3=892761(1.006x)]` |
| [qos_warm_p128](tight_qos_1.25x/spec2026/qos_warm_p128/) | 32.1776 | 29.39% | 77.83% | 62.86% | 83.57% | 1.020x | 109.9 | 0 | 113734 | `mix0:sched[0,2,3,11,16,19]; mix1:sched[0,1...` |
| [qos_warm_p128_gb02](tight_qos_1.25x/spec2026/qos_warm_p128_gb02/) | 31.9222 | 29.90% | 76.68% | 76.47% | 89.71% | 1.016x | 121.7 | 0 | 100256 | `mix0:sched[0,4]; mix1:sched[2,5,6,7,10,13]...` |
| [qos_warm_p256](tight_qos_1.25x/spec2026/qos_warm_p256/) | 31.9769 | 29.80% | 77.39% | 82.86% | 94.29% | 1.005x | 113.1 | 0 | 108556 | `mix1:sched[1,5,6,7,8,12] [m1:j1=891763(1.0...` |
| [qos_warm_p256_gb02](tight_qos_1.25x/spec2026/qos_warm_p256_gb02/) | 31.7290 | 30.33% | 76.71% | 91.18% | 96.32% | 1.002x | 120.2 | 0 | 100486 | `mix1:sched[7,8,13] [m1:j7=889295(1.002x), ...` |
| [full_warm_p256](tight_qos_1.25x/spec2026/full_warm_p256/) | 31.8693 | 30.03% | 76.68% | 79.41% | 92.65% | 1.004x | 108.3 | 0 | 70826 | `mix0:sched[0,2,3]; mix1:sched[1,2,7,12] [m...` |
| [full_warm_p256_gb02](tight_qos_1.25x/spec2026/full_warm_p256_gb02/) | 31.2208 | 31.46% | 76.12% | **100.00%** | 100.00% | 0.999x | 119.3 | 0 | 66242 | `none` |
| [full_warm_p256_gb03](tight_qos_1.25x/spec2026/full_warm_p256_gb03/) | 30.8527 | 32.30% | 76.34% | 96.97% | 98.48% | 1.004x | 119.9 | 0 | 66378 | `mix1:sched[12] [m1:j12=891354(1.004x)]` |
| [all_warm_p256_gb03](tight_qos_1.25x/spec2026/all_warm_p256_gb03/) | 30.8527 | 32.30% | 76.34% | 96.97% | 98.48% | 1.004x | 119.9 | 0 | 66378 | `mix1:sched[12] [m1:j12=891354(1.004x)]` |

### Key `1.25x` Findings
- **SPEC CPU2006 `1.25x` reaches `100.00%` QoS even WITHOUT `warm_start`:** Both [`full_cold_p256`](tight_qos_1.25x/spec2006/full_cold_p256/) and [`all_no_warm_p256`](tight_qos_1.25x/spec2006/all_no_warm_p256/) (everything on except `warm_start`) achieve **100.00% Job & Channel QoS (`26/26`, `Wrst/Tgt = 0.999x`)** at default `gb00` (improving to `0.995x`, `5.2350` IPC, `74.02%` WstCore at `gb04`), and `all_warm_p256_gb03` / `full_warm_p256_gb03` also achieve **100.00% (`0.998x`)**.
- **SPEC CPU2026 `1.25x` reaches `96.97%` (`32/33`) cold and `100.00%` (`33/33`) with `Warm`:** Without `warm_start`, [`full_cold_p256_gb02`](tight_qos_1.25x/spec2026/full_cold_p256_gb02/) and [`all_no_warm_p256_gb04`](tight_qos_1.25x/spec2026/all_no_warm_p256_gb04/) reach **96.97% Job QoS / 99.24% Ch QoS** (missing 1 of 33 jobs by `+0.002x` / `+0.006x`), while [`full_warm_p256_gb02`](tight_qos_1.25x/spec2026/full_warm_p256_gb02/) achieves **100.00% Job & Channel QoS (`33/33`, `Wrst/Tgt = 0.999x`)**.
- Notice `all_*` matches `full_*` at `1.25x` because `eblc_qos` correctly gates `LentCons = 0` bursts whenever QoS headroom is tight.

## 3. Complete Decoupled `base_N` Lending Matrix (`1.50x`, `1.75x` @ `2M`; `2.15x`, `3.00x` @ `6M`, iso-JESD209-5C)
- `1.5x` and `1.75x` run at `2,000,000` instructions (`11–22` PIM jobs). `2.15x` and `3.0x` run at `6,000,000` instructions (`12–29` PIM jobs) and compare against the matching regenerated `6M` `AT-BLC` baselines (the older `2M` `Full (lend=off)` runs are omitted from `2.15x`/`3.0x` to avoid `2M` vs. `6M` apples-to-oranges IPC comparisons).

### SPEC CPU2006
| Mult | Variant | Host IPC | SD% | WstCore SD% | Job QoS% | Mean `BaseN` | LentCons | Mode PREA |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `1.5x` | `AT-BLC` (frozen, 2M) | 6.9854 | 56.68% | 67.95% | 100.00% | 16.09 | 0 | 197966 |
| `1.5x` | `Full` (`lend=off`, 2M) | 7.1596 | 55.59% | 68.31% | 100.00% | 16.07 | 0 | 114718 |
| `1.5x` | [base_ch_s32](decoupled_lending/spec2006/1.5/base_ch_s32/) | 6.9854 | 56.68% | 67.95% | 100.00% | 16.09 | 0 | 197966 |
| `1.5x` | [base_ch_adapt](decoupled_lending/spec2006/1.5/base_ch_adapt/) | 6.9854 | 56.68% | 67.95% | 100.00% | 16.09 | 0 | 197966 |
| `1.5x` | [blp_s32](decoupled_lending/spec2006/1.5/blp_s32/) | 7.8358 | 51.40% | 65.64% | 0.00% | 16.09 | 0 | 115898 |
| `1.5x` | [full_s32](decoupled_lending/spec2006/1.5/full_s32/) | 7.1596 | 55.59% | 68.31% | 100.00% | 16.07 | 0 | 114718 |
| `1.5x` | [full_adapt](decoupled_lending/spec2006/1.5/full_adapt/) | 7.1596 | 55.59% | 68.31% | 100.00% | 16.07 | 0 | 114718 |
| `1.75x` | `AT-BLC` (frozen, 2M) | 8.0995 | 49.77% | 61.58% | 100.00% | 23.89 | 0 | 134494 |
| `1.75x` | `Full` (`lend=off`, 2M) | 9.0127 | 44.10% | 57.49% | 100.00% | 23.55 | 0 | 82515 |
| `1.75x` | [base_ch_s32](decoupled_lending/spec2006/1.75/base_ch_s32/) | 8.0073 | 50.34% | 61.83% | 100.00% | 23.06 | 5216 | 135094 |
| `1.75x` | [base_ch_adapt](decoupled_lending/spec2006/1.75/base_ch_adapt/) | 8.0429 | 50.12% | 61.51% | 100.00% | 22.85 | 5084 | 135175 |
| `1.75x` | [blp_s32](decoupled_lending/spec2006/1.75/blp_s32/) | 8.6482 | 46.36% | 57.82% | 100.00% | 17.79 | 3151 | 82063 |
| `1.75x` | [full_s32](decoupled_lending/spec2006/1.75/full_s32/) | 9.0111 | 44.11% | 57.43% | 100.00% | 23.47 | 478 | 84210 |
| `1.75x` | [full_adapt](decoupled_lending/spec2006/1.75/full_adapt/) | 9.0163 | 44.08% | 57.43% | 100.00% | 23.79 | 161 | 83501 |
| `2.15x` | `AT-BLC` (6M) | 11.0889 | 38.66% | 55.80% | 100.00% | 45.99 | 0 | 264254 |
| `2.15x` | [base_ch_s32](decoupled_lending/spec2006/2.15/base_ch_s32/) | 11.1726 | 38.20% | 54.11% | 100.00% | 39.58 | 16316 | 268210 |
| `2.15x` | [base_ch_adapt](decoupled_lending/spec2006/2.15/base_ch_adapt/) | 11.2141 | 37.97% | 54.89% | 100.00% | 39.57 | 15778 | 268089 |
| `2.15x` | [blp_s32](decoupled_lending/spec2006/2.15/blp_s32/) | 12.1801 | 32.62% | 47.99% | 100.00% | 34.71 | 14638 | 163749 |
| `2.15x` | [full_s32](decoupled_lending/spec2006/2.15/full_s32/) | 12.4035 | 31.39% | 45.76% | 100.00% | 40.94 | 2377 | 162654 |
| `2.15x` | [full_adapt](decoupled_lending/spec2006/2.15/full_adapt/) | 12.4355 | 31.21% | 45.77% | 100.00% | 40.81 | 1556 | 162404 |
| `3.0x` | `AT-BLC` (6M) | 13.0139 | 28.01% | 45.00% | 100.00% | 81.85 | 0 | 161989 |
| `3.0x` | [base_ch_s32](decoupled_lending/spec2006/3.0/base_ch_s32/) | 13.0720 | 27.69% | 43.61% | 100.00% | 75.25 | 12212 | 158788 |
| `3.0x` | [base_ch_adapt](decoupled_lending/spec2006/3.0/base_ch_adapt/) | 13.0871 | 27.61% | 43.24% | 100.00% | 75.68 | 11682 | 160227 |
| `3.0x` | [blp_s64](decoupled_lending/spec2006/3.0/blp_s64/) | 13.8157 | 23.58% | 36.22% | 100.00% | 70.34 | 9778 | 96804 |
| `3.0x` | [full_s32](decoupled_lending/spec2006/3.0/full_s32/) | 13.7698 | 23.83% | 36.99% | 100.00% | 79.33 | 10287 | 97475 |
| `3.0x` | [full_adapt](decoupled_lending/spec2006/3.0/full_adapt/) | 13.8522 | 23.37% | 35.67% | 100.00% | 78.82 | 2431 | 95511 |

### SPEC CPU2026
| Mult | Variant | Host IPC | SD% | WstCore SD% | Job QoS% | Mean `BaseN` | LentCons | Mode PREA |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `1.5x` | `AT-BLC` (frozen, 2M) | 35.8480 | 21.22% | 70.02% | 95.45% | 16.13 | 0 | 125282 |
| `1.5x` | `Full` (`lend=off`, 2M) | 37.6567 | 17.09% | 69.63% | 100.00% | 17.16 | 0 | 79930 |
| `1.5x` | [base_ch_s32](decoupled_lending/spec2026/1.5/base_ch_s32/) | 35.8480 | 21.22% | 70.02% | 95.45% | 16.13 | 0 | 125282 |
| `1.5x` | [base_ch_adapt](decoupled_lending/spec2026/1.5/base_ch_adapt/) | 35.8480 | 21.22% | 70.02% | 95.45% | 16.13 | 0 | 125282 |
| `1.5x` | [blp_s32](decoupled_lending/spec2026/1.5/blp_s32/) | 37.7120 | 16.99% | 67.66% | 45.00% | 16.14 | 0 | 78024 |
| `1.5x` | [full_s32](decoupled_lending/spec2026/1.5/full_s32/) | 37.6569 | 17.09% | 69.60% | 100.00% | 17.10 | 16 | 79897 |
| `1.5x` | [full_adapt](decoupled_lending/spec2026/1.5/full_adapt/) | 37.6567 | 17.09% | 69.63% | 100.00% | 17.16 | 0 | 79930 |
| `1.75x` | `AT-BLC` (frozen, 2M) | 38.1562 | 15.95% | 63.64% | 100.00% | 32.49 | 0 | 88708 |
| `1.75x` | `Full` (`lend=off`, 2M) | 39.8763 | 12.09% | 59.97% | 100.00% | 35.31 | 0 | 53988 |
| `1.75x` | [base_ch_s32](decoupled_lending/spec2026/1.75/base_ch_s32/) | 38.0567 | 16.20% | 63.54% | 100.00% | 30.68 | 4525 | 89052 |
| `1.75x` | [base_ch_adapt](decoupled_lending/spec2026/1.75/base_ch_adapt/) | 38.2067 | 15.85% | 63.50% | 100.00% | 31.04 | 4080 | 89255 |
| `1.75x` | [blp_s32](decoupled_lending/spec2026/1.75/blp_s32/) | 39.6294 | 12.70% | 60.78% | 100.00% | 29.15 | 3892 | 55464 |
| `1.75x` | [full_s32](decoupled_lending/spec2026/1.75/full_s32/) | 40.0225 | 11.77% | 60.26% | 100.00% | 34.80 | 486 | 54650 |
| `1.75x` | [full_adapt](decoupled_lending/spec2026/1.75/full_adapt/) | 39.9424 | 11.96% | 60.09% | 100.00% | 34.57 | 408 | 54449 |
| `2.15x` | `AT-BLC` (6M) | 40.1380 | 11.36% | 52.29% | 100.00% | 61.19 | 0 | 162158 |
| `2.15x` | [base_ch_s32](decoupled_lending/spec2026/2.15/base_ch_s32/) | 40.2044 | 11.22% | 52.33% | 100.00% | 60.22 | 20420 | 162672 |
| `2.15x` | [base_ch_adapt](decoupled_lending/spec2026/2.15/base_ch_adapt/) | 40.1848 | 11.25% | 52.30% | 100.00% | 60.47 | 17496 | 162750 |
| `2.15x` | [blp_s32](decoupled_lending/spec2026/2.15/blp_s32/) | 41.0781 | 9.27% | 48.16% | 100.00% | 58.87 | 20496 | 99749 |
| `2.15x` | [full_s32](decoupled_lending/spec2026/2.15/full_s32/) | 41.1829 | 9.02% | 48.13% | 100.00% | 57.92 | 5534 | 101376 |
| `2.15x` | [full_adapt](decoupled_lending/spec2026/2.15/full_adapt/) | 41.1681 | 9.07% | 48.10% | 100.00% | 56.71 | 4750 | 101230 |
| `3.0x` | `AT-BLC` (6M) | 41.9293 | 7.36% | 39.09% | 100.00% | 109.42 | 0 | 95620 |
| `3.0x` | [base_ch_s32](decoupled_lending/spec2026/3.0/base_ch_s32/) | 41.8839 | 7.48% | 39.22% | 100.00% | 109.58 | 5903 | 95830 |
| `3.0x` | [base_ch_adapt](decoupled_lending/spec2026/3.0/base_ch_adapt/) | 41.8443 | 7.56% | 39.09% | 100.00% | 108.55 | 5106 | 95514 |
| `3.0x` | [blp_s64](decoupled_lending/spec2026/3.0/blp_s64/) | 42.7222 | 5.62% | 34.91% | 100.00% | 103.17 | 7952 | 58366 |
| `3.0x` | [full_s32](decoupled_lending/spec2026/3.0/full_s32/) | 42.7451 | 5.57% | 34.96% | 100.00% | 110.07 | 8354 | 58388 |
| `3.0x` | [full_adapt](decoupled_lending/spec2026/3.0/full_adapt/) | 42.7463 | 5.56% | 34.93% | 100.00% | 111.35 | 7723 | 58384 |
