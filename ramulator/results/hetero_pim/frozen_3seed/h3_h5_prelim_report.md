# Preliminary Track A Statistical Tests (`H3–H5`, Holm–Bonferroni `alpha = 0.05`)

**Experimental-Unit Discipline:** All primary paired exact Wilcoxon signed-rank tests operate at the **`run (seed x scenario)`** unit (no channel/job pseudo-replication). Because 4-scenario Track A subsets have a seed-averaged scenario-level exact Wilcoxon floor of `min p = 0.125`, Track A inference relies on directional consistency across all 3 seeds (`12/12` runs), effect sizes (`d_z`), and **raw discordant job counts (`1,184 vs 0`, `149 vs 0`)** rather than pooled McNemar p-values. (`H1, H2, H6` held until Track B's 3-seed CSVs arrive.)

## 1. Primary Run-Level Paired Exact Wilcoxon Tests (`Holm–Bonferroni alpha = 0.05`)
| Hyp | Test Description | `(n_runs, n_ch, n_jobs)` | `n_nz` | E-BLC Mean | Ref Mean | Mean Δ (% Δ) | Cohen `d_z` | Raw `p` | Holm `p` | Sig? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **H3** | G1 L<->T QoS% vs AT-0.90T | `(24, 96, 3228)` | 16 | 99.7279 | 70.6217 | +29.1062 (+418.22%) | +0.76 | 3.052e-05 | **0.0006409** | **YES** |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.90T | `(12, 48, 1960)` | 10 | 99.5223 | 47.8208 | +51.7015 (+4.77%) | +1.04 | 0.001953 | **0.01953** | **YES** |
| **H3** | G1 L<->T QoS% vs AT-0.98T | `(24, 96, 3228)` | 17 | 99.7279 | 70.5604 | +29.1675 (+419.91%) | +0.76 | 1.526e-05 | **0.0003357** | **YES** |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.98T | `(12, 48, 1960)` | 10 | 99.5223 | 47.6777 | +51.8446 (+5.10%) | +1.05 | 0.001953 | **0.01953** | **YES** |
| **H3** | G1 T->L post_sw_cpu_cycles vs AT-0.90T | `(12, 48, 788)` | 12 | 22803343.7 | 25912226.2 | -3108882.6 (-11.94%) | -5.18 | 0.0004883 | **0.009766** | **YES** |
| **H3** | G1 T->L agg_ipc vs AT-0.90T | `(12, 48, 1028)` | 12 | 20.0839 | 20.5215 | -0.4376 (+0.01%) | -0.22 | 0.6772 | **1** | **NO** |
| **H3** | G1 T->L uncap_ipc vs AT-0.90T | `(12, 48, 1028)` | 12 | 26.5274 | 25.7943 | +0.7331 (+4.76%) | +1.49 | 0.003418 | **0.02734** | **YES** |
| **H3** | G1 T->L post_sw_cpu_cycles vs AT-0.98T | `(12, 48, 788)` | 12 | 22803343.7 | 26550042.4 | -3746698.8 (-14.04%) | -5.29 | 0.0004883 | **0.009766** | **YES** |
| **H3** | G1 T->L agg_ipc vs AT-0.98T | `(12, 48, 1028)` | 12 | 20.0839 | 20.8298 | -0.7459 (-0.84%) | -0.41 | 0.9697 | **1** | **NO** |
| **H3** | G1 T->L uncap_ipc vs AT-0.98T | `(12, 48, 1028)` | 12 | 26.5274 | 25.8906 | +0.6368 (+4.58%) | +1.19 | 0.004883 | **0.0293** | **YES** |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.90T | `(9, 36, 776)` | 9 | 2.2536 | 2.2370 | +0.0166 (+0.52%) | +0.28 | 0.9102 | **1** | **NO** |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.98T | `(9, 36, 776)` | 9 | 2.2536 | 2.1824 | +0.0712 (+3.35%) | +3.85 | 0.003906 | **0.02734** | **YES** |
| **H4** | G3 Job-Size QoS% vs AT-0.90T | `(12, 48, 1204)` | 6 | 98.1217 | 83.8358 | +14.2858 (+21.15%) | +0.95 | 0.03125 | **0.125** | **NO** |
| **H4** | G3 Job-Size IPC vs AT-0.90T | `(12, 48, 1204)` | 12 | 23.6014 | 22.8551 | +0.7463 (+4.60%) | +1.61 | 0.001465 | **0.01758** | **YES** |
| **H4** | G3 Job-Size QoS% vs AT-0.98T | `(12, 48, 1204)` | 8 | 98.1217 | 83.5483 | +14.5733 (+21.45%) | +0.99 | 0.007812 | **0.03906** | **YES** |
| **H4** | G3 Job-Size IPC vs AT-0.98T | `(12, 48, 1204)` | 12 | 23.6014 | 22.9939 | +0.6075 (+3.98%) | +1.55 | 0.001465 | **0.01758** | **YES** |
| **H5** | G4 Kernels Agg IPC vs AT-0.90T | `(12, 48, 972)` | 12 | 27.7452 | 25.0519 | +2.6933 (+11.48%) | +3.12 | 0.0004883 | **0.009766** | **YES** |
| **H5** | G4 Kernels E/burst vs AT-0.90T | `(12, 48, 972)` | 12 | 1.4991 | 1.5475 | -0.0484 (-3.14%) | -15.43 | 0.0004883 | **0.009766** | **YES** |
| **H5** | G4 Kernels EDP_host vs AT-0.90T | `(12, 48, 972)` | 12 | 0.0724 | 0.0843 | -0.0118 (-13.08%) | -1.13 | 0.0004883 | **0.009766** | **YES** |
| **H5** | G4 Kernels Agg IPC vs AT-0.98T | `(12, 48, 972)` | 12 | 27.7452 | 25.1757 | +2.5695 (+10.98%) | +3.04 | 0.0004883 | **0.009766** | **YES** |
| **H5** | G4 Kernels E/burst vs AT-0.98T | `(12, 48, 972)` | 12 | 1.4991 | 1.5495 | -0.0505 (-3.26%) | -13.96 | 0.0004883 | **0.009766** | **YES** |
| **H5** | G4 Kernels EDP_host vs AT-0.98T | `(12, 48, 972)` | 12 | 0.0724 | 0.0841 | -0.0117 (-12.79%) | -1.10 | 0.0004883 | **0.009766** | **YES** |

*Note (`n_nz`):* `H4 G3 Job-Size QoS% vs AT-0.90T` has `n_nz=6` (`6` of `12` runs tie at `100.0%` QoS across `prop_175`, reducing the effective Wilcoxon rank sample to the `6` non-tied `fixed_200` runs).

## 1b. Secondary Diagnostic (`phase2_ipc` on Matched `s06_g1_t2l_*` Only)
| Slice | Comparator | `n_runs` (`n_nz`) | E-BLC Mean | Ref Mean | Mean Δ (% Δ) | `d_z` | Raw `p` | Unfinished-Core Check |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `s06_g1_t2l_*` | `AT-0.90T` | `6` (`6`) | 3.2309 | 2.7762 | +0.4547 (+16.44%) | +9.23 | 0.03125 | 13–16/16 matched identically across policies |
| `s06_g1_t2l_*` | `AT-0.98T` | `6` (`6`) | 3.2309 | 3.0120 | +0.2189 (+7.30%) | +2.80 | 0.03125 | 13–16/16 matched identically across policies |
- **Why `phase2_ipc` is excluded on `s26`:** `s26_g1_l2t_*` finishes `14/16` cores before switch (`unfin_cores_at_sw = 2/16` in Seeds 0/2; `5/16` in Seed 1), and `s26_g1_t2l_125_215` exhibits an unfinished-core-count mismatch (`8 vs 6` in Seed 0, `12 vs 9` in Seed 1, `6 vs 4` in Seed 2) because E-BLC satisfies Phase-1 `1.25x` QoS (`99.5%` vs `77.3%`) while throttling Phase-1 host cores. `post_sw_cpu_cycles` in Table 1 avoids this denominator bias cleanly.

## 2. Seed-Averaged Scenario-Level Wilcoxon Sensitivity
*Explicit floor:* Grouping each Track A test by scenario (averaging across 3 seeds) yields `n_scen = 4` (`min p = 0.125`), `n_scen = 8` (`min p = 0.00781`), or `n_scen = 3` (`min p = 0.25`). For `4`-scenario slices, exact two-sided Wilcoxon cannot cross `alpha = 0.05` (`min p = 0.125`), so inference relies on directional consistency across all 3 seeds (`12/12` runs), effect sizes, and **raw discordant job counts (`1,184 vs 0`, `149 vs 0`)** rather than pooled McNemar p-values.

| Hyp | Comparison | `n_scen` (`n_nz`) | E-BLC Mean | Ref Mean | Mean Δ (% Δ) | `d_z` | Raw `p` | Exact `min p` Floor |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **H3** | G1 L<->T QoS% vs AT-0.90T | `8` (`6`) | 99.7279 | 70.6217 | +29.1062 (+418.22%) | +0.73 | 0.03125 | 0.007812 |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.90T | `4` (`4`) | 99.5223 | 47.8208 | +51.7015 (+4.77%) | +0.94 | 0.125 | 0.125 |
| **H3** | G1 L<->T QoS% vs AT-0.98T | `8` (`7`) | 99.7279 | 70.5604 | +29.1675 (+419.91%) | +0.73 | 0.01562 | 0.007812 |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.98T | `4` (`4`) | 99.5223 | 47.6777 | +51.8446 (+5.10%) | +0.95 | 0.125 | 0.125 |
| **H3** | G1 T->L post_sw_cpu_cycles vs AT-0.90T | `4` (`4`) | 22803343.7 | 25912226.2 | -3108882.6 (-11.94%) | -4.96 | 0.125 | 0.125 |
| **H3** | G1 T->L agg_ipc vs AT-0.90T | `4` (`4`) | 20.0839 | 20.5215 | -0.4376 (+0.01%) | -0.20 | 0.875 | 0.125 |
| **H3** | G1 T->L uncap_ipc vs AT-0.90T | `4` (`4`) | 26.5274 | 25.7943 | +0.7331 (+4.76%) | +1.39 | 0.25 | 0.125 |
| **H3** | G1 T->L post_sw_cpu_cycles vs AT-0.98T | `4` (`4`) | 22803343.7 | 26550042.4 | -3746698.7 (-14.04%) | -4.98 | 0.125 | 0.125 |
| **H3** | G1 T->L agg_ipc vs AT-0.98T | `4` (`4`) | 20.0839 | 20.8298 | -0.7459 (-0.84%) | -0.38 | 1 | 0.125 |
| **H3** | G1 T->L uncap_ipc vs AT-0.98T | `4` (`4`) | 26.5274 | 25.8906 | +0.6368 (+4.58%) | +1.14 | 0.25 | 0.125 |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.90T | `3` (`3`) | 2.2536 | 2.2370 | +0.0166 (+0.52%) | +0.26 | 1 | 0.25 |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.98T | `3` (`3`) | 2.2536 | 2.1824 | +0.0712 (+3.35%) | +6.53 | 0.25 | 0.25 |
| **H4** | G3 Job-Size QoS% vs AT-0.90T | `4` (`2`) | 98.1217 | 83.8358 | +14.2858 (+21.15%) | +0.87 | 0.5 | 0.125 |
| **H4** | G3 Job-Size IPC vs AT-0.90T | `4` (`4`) | 23.6014 | 22.8551 | +0.7463 (+4.60%) | +2.88 | 0.125 | 0.125 |
| **H4** | G3 Job-Size QoS% vs AT-0.98T | `4` (`3`) | 98.1217 | 83.5483 | +14.5733 (+21.45%) | +0.90 | 0.25 | 0.125 |
| **H4** | G3 Job-Size IPC vs AT-0.98T | `4` (`4`) | 23.6014 | 22.9939 | +0.6075 (+3.98%) | +3.05 | 0.125 | 0.125 |
| **H5** | G4 Kernels Agg IPC vs AT-0.90T | `4` (`4`) | 27.7452 | 25.0519 | +2.6933 (+11.48%) | +2.86 | 0.125 | 0.125 |
| **H5** | G4 Kernels E/burst vs AT-0.90T | `4` (`4`) | 1.4991 | 1.5475 | -0.0484 (-3.14%) | -35.17 | 0.125 | 0.125 |
| **H5** | G4 Kernels EDP_host vs AT-0.90T | `4` (`4`) | 0.0724 | 0.0843 | -0.0118 (-13.08%) | -1.02 | 0.125 | 0.125 |
| **H5** | G4 Kernels Agg IPC vs AT-0.98T | `4` (`4`) | 27.7452 | 25.1757 | +2.5695 (+10.98%) | +2.80 | 0.125 | 0.125 |
| **H5** | G4 Kernels E/burst vs AT-0.98T | `4` (`4`) | 1.4991 | 1.5495 | -0.0505 (-3.26%) | -15.67 | 0.125 | 0.125 |
| **H5** | G4 Kernels EDP_host vs AT-0.98T | `4` (`4`) | 0.0724 | 0.0841 | -0.0117 (-12.79%) | -1.00 | 0.125 | 0.125 |

## 3. Pooled Job-Level Exact McNemar Outcomes *(Explicitly Not Independent Replications)*
| Group Slice | Baseline | `(n_runs, n_ch, n_jobs_matched)` | `E-BLC Pass / Ref Fail (n10)` | `E-BLC Fail / Ref Pass (n01)` | Exact `p` |
|---|---|---|---:|---:|---:|
| H3 (L->T Phase-2) | `at090` | `(12, 48, 1960)` | **1,184** | 0 | **7.61e-357** |
| H3 (L->T Phase-2) | `at098` | `(12, 48, 1960)` | **1,176** | 0 | **1.95e-354** |
| H4 (All G3 sizes) | `at090` | `(12, 48, 1204)` | **149** | 0 | **2.803e-45** |
| H4 (All G3 sizes) | `at098` | `(12, 48, 1204)` | **153** | 0 | **1.752e-46** |

## 4. Reference Controls, Attribution & Trade-Off Notes
- **`spec2006` vs. Frozen `main` Controls:** Constant `1.50x` E-BLC IPC = `7.011` | Constant `2.15x` E-BLC IPC = `12.347` | Dynamic `L->T (2.15->1.50)` = `11.341` | Dynamic `T->L (1.50->2.15)` = `9.651`
- **`spec2026` vs. Frozen `main` Controls:** Constant `1.50x` E-BLC IPC = `37.404` | Constant `2.15x` E-BLC IPC = `41.078` | Dynamic `L->T (2.15->1.50)` = `36.637` | Dynamic `T->L (1.50->2.15)` = `33.646`
- **Group 2 mid-job splices vs. `AT-0.90T`:** Across the 9 splice runs (`m in {5, 20, 40} x 3 seeds`), E-BLC maintains `100.0%` QoS and stays at IPC parity with `AT-0.90T` (`+0.52%`, `3/9` wins, exact Wilcoxon `p = 0.91`), whereas it outperforms `AT-0.98T` consistently (Table 1).
- **`s26_g1_t2l_125_215` SLA-vs-EDP trade-off:** Enforcing Phase-1 `1.25x` QoS (`77.3% -> 99.5%` vs `AT-0.90T`) reduces 3-seed capped IPC by `-11.56%` and raises `EDP_host` by `+10.54%`, while cutting modeled `E/burst` by `-2.30%` and accelerating Phase-2 post-switch completion (`post_sw_cpu_cycles`) by `-12.29%`.
- **Group 4 heterogeneous kernels (`100%` matched-QoS throughput & energy gain):** Group 4 demonstrates **throughput and modeled DRAM energy efficiency at matched `100%` QoS** (not superior QoS robustness): `s26_g4_add_altB` and `s26_g4_relu_altA` deliver `+11.3%` (`+11.28%`) and `+11.0%` (`+10.98%`) higher agg IPC over `AT-0.90T` while **`100.0%` (204/204)** and **`100.0%` (192/192)** of jobs remain at static `P = 64` (zero elastic-`P` triggers).

### Methodological Footnotes
1. `phase2_ipc` averages only jobs `j = switch..15` (`WIN_JOBS = 16` in `Main.cpp`) and is used only as a secondary diagnostic on matched-core `s06_g1_t2l_*` runs.
2. Section 3's frozen `main` Constant `1.50x` control (`7.011` / `37.404` IPC) ran at `2M` insts/core vs. `6M` insts/core on dynamic `L->T` / `T->L`.
