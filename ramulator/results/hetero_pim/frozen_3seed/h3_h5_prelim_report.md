# Preliminary Track A Statistical Tests (`H3–H5`, Holm–Bonferroni `alpha = 0.05`)

**Experimental-Unit Discipline:** All primary paired exact Wilcoxon signed-rank tests operate at the **`run (seed x scenario)`** unit (no channel/job pseudo-replication). Exact McNemar outcomes on matched `(suite, scenario, seed, ch, job_id)` pairs are reported separately and explicitly labeled as **pooled job-level outcomes**. (`H1, H2, H6` held until Track B's 3-seed CSVs arrive.)

## 1. Primary Run-Level Paired Exact Wilcoxon Tests (`Holm–Bonferroni alpha = 0.05`)
| Hyp | Test Description | `(n_runs, n_ch, n_jobs)` | `n_nz` | E-BLC Mean | Ref Mean | Mean Δ | Cohen `d_z` | Raw `p` | Holm `p` | Sig? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **H3** | G1 L<->T QoS% vs AT-0.90T | `(24, 96, 3228)` | 16 | 99.7279 | 70.6217 | +29.1062 | +0.76 | 3.052e-05 | **0.0006409** | **YES** |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.90T | `(12, 48, 1960)` | 10 | 99.5223 | 47.8208 | +51.7015 | +1.04 | 0.001953 | **0.01953** | **YES** |
| **H3** | G1 L<->T QoS% vs AT-0.98T | `(24, 96, 3228)` | 17 | 99.7279 | 70.5604 | +29.1675 | +0.76 | 1.526e-05 | **0.0003357** | **YES** |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.98T | `(12, 48, 1960)` | 10 | 99.5223 | 47.6777 | +51.8446 | +1.05 | 0.001953 | **0.01953** | **YES** |
| **H3** | G1 T->L Phase-2 IPC vs AT-0.90T | `(12, 48, 788)` | 12 | 2.2051 | 1.8571 | +0.3481 | +1.65 | 0.001465 | **0.01904** | **YES** |
| **H3** | G1 T->L agg_ipc vs AT-0.90T | `(12, 48, 1028)` | 12 | 20.0839 | 20.5215 | -0.4376 | -0.22 | 0.6772 | **1** | **NO** |
| **H3** | G1 T->L uncap_ipc vs AT-0.90T | `(12, 48, 1028)` | 12 | 26.5274 | 25.7943 | +0.7331 | +1.49 | 0.003418 | **0.02734** | **YES** |
| **H3** | G1 T->L Phase-2 IPC vs AT-0.98T | `(12, 48, 788)` | 12 | 2.2051 | 1.9766 | +0.2285 | +1.47 | 0.0004883 | **0.009766** | **YES** |
| **H3** | G1 T->L agg_ipc vs AT-0.98T | `(12, 48, 1028)` | 12 | 20.0839 | 20.8298 | -0.7459 | -0.41 | 0.9697 | **1** | **NO** |
| **H3** | G1 T->L uncap_ipc vs AT-0.98T | `(12, 48, 1028)` | 12 | 26.5274 | 25.8906 | +0.6368 | +1.19 | 0.004883 | **0.0293** | **YES** |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.90T | `(9, 36, 776)` | 9 | 2.2536 | 2.2370 | +0.0166 | +0.28 | 0.9102 | **1** | **NO** |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.98T | `(9, 36, 776)` | 9 | 2.2536 | 2.1824 | +0.0712 | +3.85 | 0.003906 | **0.02734** | **YES** |
| **H4** | G3 Job-Size QoS% vs AT-0.90T | `(12, 48, 1204)` | 6 | 98.1217 | 83.8358 | +14.2858 | +0.95 | 0.03125 | **0.125** | **NO** |
| **H4** | G3 Job-Size IPC vs AT-0.90T | `(12, 48, 1204)` | 12 | 23.6014 | 22.8551 | +0.7463 | +1.61 | 0.001465 | **0.01904** | **YES** |
| **H4** | G3 Job-Size QoS% vs AT-0.98T | `(12, 48, 1204)` | 8 | 98.1217 | 83.5483 | +14.5733 | +0.99 | 0.007812 | **0.03906** | **YES** |
| **H4** | G3 Job-Size IPC vs AT-0.98T | `(12, 48, 1204)` | 12 | 23.6014 | 22.9939 | +0.6075 | +1.55 | 0.001465 | **0.01904** | **YES** |
| **H5** | G4 Kernels Agg IPC vs AT-0.90T | `(12, 48, 972)` | 12 | 27.7452 | 25.0519 | +2.6933 | +3.12 | 0.0004883 | **0.009766** | **YES** |
| **H5** | G4 Kernels E/burst vs AT-0.90T | `(12, 48, 972)` | 12 | 1.4991 | 1.5475 | -0.0484 | -15.43 | 0.0004883 | **0.009766** | **YES** |
| **H5** | G4 Kernels EDP_host vs AT-0.90T | `(12, 48, 972)` | 12 | 0.0724 | 0.0843 | -0.0118 | -1.13 | 0.0004883 | **0.009766** | **YES** |
| **H5** | G4 Kernels Agg IPC vs AT-0.98T | `(12, 48, 972)` | 12 | 27.7452 | 25.1757 | +2.5695 | +3.04 | 0.0004883 | **0.009766** | **YES** |
| **H5** | G4 Kernels E/burst vs AT-0.98T | `(12, 48, 972)` | 12 | 1.4991 | 1.5495 | -0.0505 | -13.96 | 0.0004883 | **0.009766** | **YES** |
| **H5** | G4 Kernels EDP_host vs AT-0.98T | `(12, 48, 972)` | 12 | 0.0724 | 0.0841 | -0.0117 | -1.10 | 0.0004883 | **0.009766** | **YES** |

*Note (`n_nz`):* `H4 G3 Job-Size QoS% vs AT-0.90T` has `n_nz=6` (`6` of `12` runs tie at `100.0%` QoS across `prop_175`, reducing the effective Wilcoxon rank sample to the `6` non-tied `fixed_200` runs).

## 2. Pooled Job-Level Exact McNemar Outcomes *(Explicitly Not Independent Replications)*
| Group Slice | Baseline | `(n_runs, n_ch, n_jobs_matched)` | `E-BLC Pass / Ref Fail (n10)` | `E-BLC Fail / Ref Pass (n01)` | Exact `p` |
|---|---|---|---:|---:|---:|
| H3 (L->T Phase-2) | `at090` | `(12, 48, 1960)` | **1,184** | 0 | **7.61e-357** |
| H3 (L->T Phase-2) | `at098` | `(12, 48, 1960)` | **1,176** | 0 | **1.95e-354** |
| H4 (All G3 sizes) | `at090` | `(12, 48, 1204)` | **149** | 0 | **2.803e-45** |
| H4 (All G3 sizes) | `at098` | `(12, 48, 1204)` | **153** | 0 | **1.752e-46** |

## 3. Reference Comparison vs. Frozen `main` (`85f4cb62`) Constant Controls
- **`spec2006` vs. Frozen `main` Controls:** Constant `1.50x` E-BLC IPC = `7.011` | Constant `2.15x` E-BLC IPC = `12.347` | Dynamic `L->T (2.15->1.50)` = `11.341` | Dynamic `T->L (1.50->2.15)` = `9.651`
- **`spec2026` vs. Frozen `main` Controls:** Constant `1.50x` E-BLC IPC = `37.404` | Constant `2.15x` E-BLC IPC = `41.078` | Dynamic `L->T (2.15->1.50)` = `36.637` | Dynamic `T->L (1.50->2.15)` = `33.646`

### Methodological Footnotes
1. `phase2_ipc` averages only jobs `j = switch..15` (`WIN_JOBS = 16` in `Main.cpp`).
2. Section 3's frozen `main` Constant `1.50x` control (`7.011` / `37.404` IPC) ran at `2M` insts/core vs. `6M` insts/core on dynamic `L->T` / `T->L`.
