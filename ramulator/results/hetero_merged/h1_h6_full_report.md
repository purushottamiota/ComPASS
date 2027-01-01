# Full Joint Heterogeneity Statistical Report (`H1–H6`, Holm–Bonferroni `alpha = 0.05`)

| Hyp | Test Description | `(n_runs, n_ch, n_jobs)` | `n_nz` | E-BLC | Ref | Mean Δ | `d_z` | Raw `p` | Holm `p` | Sig? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **H1** | Host-Hetero Weighted Speedup vs AT-0.90T | `(30, 120, 0)` | 30 | 8.0624 | 7.6754 | +0.3870 | +1.07 | 1.863e-09 | **8.196e-08** | **YES** |
| **H1** | Host-Hetero Agg IPC vs AT-0.90T | `(30, 120, 0)` | 30 | 28.4953 | 27.2509 | +1.2444 | +0.89 | 1.863e-09 | **8.196e-08** | **YES** |
| **H1** | Host-Hetero QoS% vs AT-0.90T | `(30, 120, 0)` | 6 | 99.9537 | 97.3930 | +2.5607 | +0.37 | 0.03125 | **0.4688** | **NO** |
| **H2** | Host-Hetero Low-Core WS_L vs AT-0.90T | `(30, 120, 0)` | 30 | 6.2373 | 5.9958 | +0.2416 | +0.70 | 4.657e-08 | **1.863e-06** | **YES** |
| **H2** | Host-Hetero Worst-Core Slowdown% vs AT-0.90T | `(30, 120, 0)` | 30 | 58.2590 | 62.0153 | -3.7563 | -1.15 | 3.539e-08 | **1.451e-06** | **YES** |
| **H2** | Host-Hetero Jain's Index vs AT-0.90T | `(30, 120, 0)` | 30 | 0.7207 | 0.7273 | -0.0066 | -0.11 | 0.00256 | **0.05376** | **NO** |
| **H2** | 8H_hi+8L_lo H-Core RBHR% vs AT-0.90T | `(6, 24, 0)` | 6 | 80.0406 | 73.6865 | +6.3541 | +2.91 | 0.03125 | **0.4688** | **NO** |
| **H1** | Host-Hetero Weighted Speedup vs AT-0.98T | `(30, 120, 0)` | 30 | 8.0624 | 7.7693 | +0.2931 | +0.92 | 1.024e-07 | **3.995e-06** | **YES** |
| **H1** | Host-Hetero Agg IPC vs AT-0.98T | `(30, 120, 0)` | 30 | 28.4953 | 27.6278 | +0.8675 | +0.73 | 6.91e-07 | **2.626e-05** | **YES** |
| **H1** | Host-Hetero QoS% vs AT-0.98T | `(30, 120, 0)` | 12 | 99.9537 | 97.9030 | +2.0507 | +0.46 | 0.0004883 | **0.01709** | **YES** |
| **H2** | Host-Hetero Low-Core WS_L vs AT-0.98T | `(30, 120, 0)` | 30 | 6.2373 | 6.0733 | +0.1641 | +0.55 | 0.002188 | **0.04813** | **YES** |
| **H2** | Host-Hetero Worst-Core Slowdown% vs AT-0.98T | `(30, 120, 0)` | 30 | 58.2590 | 63.1417 | -4.8827 | -1.45 | 3.725e-09 | **1.565e-07** | **YES** |
| **H2** | Host-Hetero Jain's Index vs AT-0.98T | `(30, 120, 0)` | 30 | 0.7207 | 0.7205 | +0.0002 | +0.00 | 0.002987 | **0.05974** | **NO** |
| **H2** | 8H_hi+8L_lo H-Core RBHR% vs AT-0.98T | `(6, 24, 0)` | 6 | 80.0406 | 73.2949 | +6.7457 | +3.37 | 0.03125 | **0.4688** | **NO** |
| **H3** | G1 L<->T QoS% vs AT-0.90T | `(24, 96, 3228)` | 16 | 99.7279 | 70.6217 | +29.1062 | +0.76 | 3.052e-05 | **0.001099** | **YES** |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.90T | `(12, 48, 1960)` | 10 | 99.5223 | 47.8208 | +51.7015 | +1.04 | 0.001953 | **0.04688** | **YES** |
| **H3** | G1 T->L Phase-2 IPC vs AT-0.90T | `(12, 48, 788)` | 12 | 2.2051 | 1.8571 | +0.3481 | +1.65 | 0.001465 | **0.03955** | **YES** |
| **H3** | G1 T->L agg_ipc vs AT-0.90T | `(12, 48, 1028)` | 12 | 20.0839 | 20.5215 | -0.4376 | -0.22 | 0.6772 | **1** | **NO** |
| **H3** | G1 T->L uncap_ipc vs AT-0.90T | `(12, 48, 1028)` | 12 | 26.5274 | 25.7943 | +0.7331 | +1.49 | 0.003418 | **0.06494** | **NO** |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.90T | `(9, 36, 776)` | 9 | 2.2536 | 2.2370 | +0.0166 | +0.28 | 0.9102 | **1** | **NO** |
| **H4** | G3 Job-Size QoS% vs AT-0.90T | `(12, 48, 1204)` | 6 | 98.1217 | 83.8358 | +14.2858 | +0.95 | 0.03125 | **0.4688** | **NO** |
| **H4** | G3 Job-Size IPC vs AT-0.90T | `(12, 48, 1204)` | 12 | 23.6014 | 22.8551 | +0.7463 | +1.61 | 0.001465 | **0.03955** | **YES** |
| **H5** | G4 Kernels Agg IPC vs AT-0.90T | `(12, 48, 972)` | 12 | 27.7452 | 25.0519 | +2.6933 | +3.12 | 0.0004883 | **0.01709** | **YES** |
| **H5** | G4 Kernels E/burst vs AT-0.90T | `(12, 48, 972)` | 12 | 1.4991 | 1.5475 | -0.0484 | -15.43 | 0.0004883 | **0.01709** | **YES** |
| **H5** | G4 Kernels EDP_host vs AT-0.90T | `(12, 48, 972)` | 12 | 0.0724 | 0.0843 | -0.0118 | -1.13 | 0.0004883 | **0.01709** | **YES** |
| **H3** | G1 L<->T QoS% vs AT-0.98T | `(24, 96, 3228)` | 17 | 99.7279 | 70.5604 | +29.1675 | +0.76 | 1.526e-05 | **0.0005646** | **YES** |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.98T | `(12, 48, 1960)` | 10 | 99.5223 | 47.6777 | +51.8446 | +1.05 | 0.001953 | **0.04688** | **YES** |
| **H3** | G1 T->L Phase-2 IPC vs AT-0.98T | `(12, 48, 788)` | 12 | 2.2051 | 1.9766 | +0.2285 | +1.47 | 0.0004883 | **0.01709** | **YES** |
| **H3** | G1 T->L agg_ipc vs AT-0.98T | `(12, 48, 1028)` | 12 | 20.0839 | 20.8298 | -0.7459 | -0.41 | 0.9697 | **1** | **NO** |
| **H3** | G1 T->L uncap_ipc vs AT-0.98T | `(12, 48, 1028)` | 12 | 26.5274 | 25.8906 | +0.6368 | +1.19 | 0.004883 | **0.08301** | **NO** |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.98T | `(9, 36, 776)` | 9 | 2.2536 | 2.1824 | +0.0712 | +3.85 | 0.003906 | **0.07031** | **NO** |
| **H4** | G3 Job-Size QoS% vs AT-0.98T | `(12, 48, 1204)` | 8 | 98.1217 | 83.5483 | +14.5733 | +0.99 | 0.007812 | **0.125** | **NO** |
| **H4** | G3 Job-Size IPC vs AT-0.98T | `(12, 48, 1204)` | 12 | 23.6014 | 22.9939 | +0.6075 | +1.55 | 0.001465 | **0.03955** | **YES** |
| **H5** | G4 Kernels Agg IPC vs AT-0.98T | `(12, 48, 972)` | 12 | 27.7452 | 25.1757 | +2.5695 | +3.04 | 0.0004883 | **0.01709** | **YES** |
| **H5** | G4 Kernels E/burst vs AT-0.98T | `(12, 48, 972)` | 12 | 1.4991 | 1.5495 | -0.0505 | -13.96 | 0.0004883 | **0.01709** | **YES** |
| **H5** | G4 Kernels EDP_host vs AT-0.98T | `(12, 48, 972)` | 12 | 0.0724 | 0.0841 | -0.0117 | -1.10 | 0.0004883 | **0.01709** | **YES** |
| **H6** | Cross-Product Weighted Speedup vs AT-0.90T | `(3, 12, 0)` | 3 | 9.7164 | 9.4630 | +0.2534 | +2.87 | 0.25 | **1** | **NO** |
| **H6** | Cross-Product QoS% vs AT-0.90T | `(3, 12, 0)` | 2 | 100.0000 | 98.6167 | +1.3833 | +0.75 | 0.5 | **1** | **NO** |
| **H6** | Cross-Product E/burst vs AT-0.90T | `(3, 12, 0)` | 3 | 1.2429 | 1.2712 | -0.0283 | -33.63 | 0.25 | **1** | **NO** |
| **H6** | Cross-Product EDP_host vs AT-0.90T | `(3, 12, 0)` | 3 | 0.0354 | 0.0370 | -0.0016 | -4.43 | 0.25 | **1** | **NO** |
| **H6** | Cross-Product Weighted Speedup vs AT-0.98T | `(3, 12, 0)` | 3 | 9.7164 | 9.6404 | +0.0760 | +0.67 | 0.5 | **1** | **NO** |
| **H6** | Cross-Product QoS% vs AT-0.98T | `(3, 12, 0)` | 3 | 100.0000 | 95.0900 | +4.9100 | +0.85 | 0.25 | **1** | **NO** |
| **H6** | Cross-Product E/burst vs AT-0.98T | `(3, 12, 0)` | 3 | 1.2429 | 1.2746 | -0.0316 | -70.32 | 0.25 | **1** | **NO** |
| **H6** | Cross-Product EDP_host vs AT-0.98T | `(3, 12, 0)` | 3 | 0.0354 | 0.0364 | -0.0010 | -2.87 | 0.25 | **1** | **NO** |

### Methodological Notes
- **(a) Global Holm–Bonferroni family:** Step-down adjusted across all `m = 44` run-level exact Wilcoxon tests (`alpha = 0.05`).
- **(b) `H6` `n_runs = 3` exact-test floor:** Two-sided exact Wilcoxon with `n = 3` has minimum achievable `p = 0.25` and cannot reach `alpha = 0.05`; report `H6` outcomes descriptively alongside effect sizes.
- **(c) `phase2_ipc` window:** Averages only jobs `j = switch..15` (`WIN_JOBS = 16` in `Main.cpp`).
- **(d) Frozen control instruction limit:** Section 3's frozen `main` Constant `1.50x` control ran at `2M` insts/core vs. `6M` insts/core on dynamic `L->T` / `T->L`.
- **(e) `s26_g1_t2l_125_215` energy vs. EDP artifact:** E-BLC reduces `E/burst` (`-2.30%` vs `AT-0.90T`), whereas `+10.54%` `EDP_host` stems from the capped-IPC artifact where `AT-BLC` misses Phase-1 deadlines.

## Pooled Job-Level Exact McNemar Outcomes *(Explicitly Non-Independent Job Counts)*
| Slice | Baseline | `(n_runs, n_ch, n_jobs)` | `n10` | `n01` | Exact `p` |
|---|---|---|---:|---:|---:|
| H3 (L->T Phase-2) | `at090` | `(12, 48, 1960)` | **1,184** | 0 | **7.61e-357** |
| H4 (All G3 sizes) | `at090` | `(12, 48, 1204)` | **149** | 0 | **2.803e-45** |
| H3 (L->T Phase-2) | `at098` | `(12, 48, 1960)` | **1,176** | 0 | **1.95e-354** |
| H4 (All G3 sizes) | `at098` | `(12, 48, 1204)` | **153** | 0 | **1.752e-46** |
