# Full Joint Heterogeneity Statistical Report (`H1–H6`, Holm–Bonferroni `alpha = 0.05`)

| Hyp | Test Description | `(n_runs, n_ch, n_jobs)` | `n_nz` | E-BLC | Ref | Mean Δ (% Δ / pp) | `d_z` | Raw `p` | Holm `p` | Sig? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **H1** | Host-Hetero Weighted Speedup vs AT-0.90T | `(30, 120, 0)` | 30 | 8.0624 | 7.6754 | +0.3870 (+9.35%) | +1.07 | 1.863e-09 | **8.196e-08** | **YES** |
| **H1** | Host-Hetero Agg IPC vs AT-0.90T | `(30, 120, 0)` | 30 | 28.4953 | 27.2509 | +1.2444 (+10.14%) | +0.89 | 1.863e-09 | **8.196e-08** | **YES** |
| **H1** | Host-Hetero QoS% vs AT-0.90T | `(30, 120, 0)` | 6 | 99.95 | 97.39 | +2.56 pp | +0.37 | 0.03125 | **0.4688** | **NO** |
| **H2** | Host-Hetero Low-Core WS_L vs AT-0.90T | `(30, 120, 0)` | 30 | 6.2373 | 5.9958 | +0.2416 (+12.51%) | +0.70 | 4.657e-08 | **1.863e-06** | **YES** |
| **H2** | Host-Hetero Worst-Core Slowdown% vs AT-0.90T | `(30, 120, 0)` | 30 | 58.26 | 62.02 | -3.76 pp | -1.15 | 3.539e-08 | **1.451e-06** | **YES** |
| **H2** | Host-Hetero Jain's Index vs AT-0.90T | `(30, 120, 0)` | 30 | 0.7207 | 0.7273 | -0.0066 (-1.18%) | -0.11 | 0.00256 | **0.05376** | **NO** |
| **H2** | 8H_hi+8L_lo H-Core RBHR% vs AT-0.90T | `(6, 24, 0)` | 6 | 80.04 | 73.69 | +6.35 pp | +2.91 | 0.03125 | **0.4688** | **NO** |
| **H1** | Host-Hetero Weighted Speedup vs AT-0.98T | `(30, 120, 0)` | 30 | 8.0624 | 7.7693 | +0.2931 (+6.95%) | +0.92 | 1.024e-07 | **3.995e-06** | **YES** |
| **H1** | Host-Hetero Agg IPC vs AT-0.98T | `(30, 120, 0)` | 30 | 28.4953 | 27.6278 | +0.8675 (+7.15%) | +0.73 | 6.91e-07 | **2.626e-05** | **YES** |
| **H1** | Host-Hetero QoS% vs AT-0.98T | `(30, 120, 0)` | 12 | 99.95 | 97.90 | +2.05 pp | +0.46 | 0.0004883 | **0.01709** | **YES** |
| **H2** | Host-Hetero Low-Core WS_L vs AT-0.98T | `(30, 120, 0)` | 30 | 6.2373 | 6.0733 | +0.1641 (+8.62%) | +0.55 | 0.002188 | **0.04813** | **YES** |
| **H2** | Host-Hetero Worst-Core Slowdown% vs AT-0.98T | `(30, 120, 0)` | 30 | 58.26 | 63.14 | -4.88 pp | -1.45 | 3.725e-09 | **1.565e-07** | **YES** |
| **H2** | Host-Hetero Jain's Index vs AT-0.98T | `(30, 120, 0)` | 30 | 0.7207 | 0.7205 | +0.0002 (-0.26%) | +0.00 | 0.002987 | **0.05974** | **NO** |
| **H2** | 8H_hi+8L_lo H-Core RBHR% vs AT-0.98T | `(6, 24, 0)` | 6 | 80.04 | 73.29 | +6.75 pp | +3.37 | 0.03125 | **0.4688** | **NO** |
| **H3** | G1 L<->T QoS% vs AT-0.90T | `(24, 96, 3228)` | 16 | 99.73 | 70.62 | +29.11 pp | +0.76 | 3.052e-05 | **0.001099** | **YES** |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.90T | `(12, 48, 1960)` | 10 | 99.52 | 47.82 | +51.70 pp | +1.04 | 0.001953 | **0.04688** | **YES** |
| **H3** | G1 T->L post_sw_cpu_cycles vs AT-0.90T | `(12, 48, 788)` | 12 | 22803343.7 | 25912226.2 | -3108882.6 (-11.94%) | -5.18 | 0.0004883 | **0.01709** | **YES** |
| **H3** | G1 T->L agg_ipc vs AT-0.90T | `(12, 48, 1028)` | 12 | 20.0839 | 20.5215 | -0.4376 (+0.01%) | -0.22 | 0.6772 | **1** | **NO** |
| **H3** | G1 T->L uncap_ipc vs AT-0.90T | `(12, 48, 1028)` | 12 | 26.5274 | 25.7943 | +0.7331 (+4.76%) | +1.49 | 0.003418 | **0.06494** | **NO** |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.90T | `(9, 36, 776)` | 9 | 2.2536 | 2.2370 | +0.0166 (+0.52%) | +0.28 | 0.9102 | **1** | **NO** |
| **H4** | G3 Job-Size QoS% vs AT-0.90T | `(12, 48, 1204)` | 6 | 98.12 | 83.84 | +14.29 pp | +0.95 | 0.03125 | **0.4688** | **NO** |
| **H4** | G3 Job-Size IPC vs AT-0.90T | `(12, 48, 1204)` | 12 | 23.6014 | 22.8551 | +0.7463 (+4.60%) | +1.61 | 0.001465 | **0.03809** | **YES** |
| **H5** | G4 Kernels Agg IPC vs AT-0.90T | `(12, 48, 972)` | 12 | 27.7452 | 25.0519 | +2.6933 (+11.48%) | +3.12 | 0.0004883 | **0.01709** | **YES** |
| **H5** | G4 Kernels E/burst vs AT-0.90T | `(12, 48, 972)` | 12 | 1.4991 | 1.5475 | -0.0484 (-3.14%) | -15.43 | 0.0004883 | **0.01709** | **YES** |
| **H5** | G4 Kernels EDP_host vs AT-0.90T | `(12, 48, 972)` | 12 | 0.0724 | 0.0843 | -0.0118 (-13.08%) | -1.13 | 0.0004883 | **0.01709** | **YES** |
| **H3** | G1 L<->T QoS% vs AT-0.98T | `(24, 96, 3228)` | 17 | 99.73 | 70.56 | +29.17 pp | +0.76 | 1.526e-05 | **0.0005646** | **YES** |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.98T | `(12, 48, 1960)` | 10 | 99.52 | 47.68 | +51.84 pp | +1.05 | 0.001953 | **0.04688** | **YES** |
| **H3** | G1 T->L post_sw_cpu_cycles vs AT-0.98T | `(12, 48, 788)` | 12 | 22803343.7 | 26550042.4 | -3746698.8 (-14.04%) | -5.29 | 0.0004883 | **0.01709** | **YES** |
| **H3** | G1 T->L agg_ipc vs AT-0.98T | `(12, 48, 1028)` | 12 | 20.0839 | 20.8298 | -0.7459 (-0.84%) | -0.41 | 0.9697 | **1** | **NO** |
| **H3** | G1 T->L uncap_ipc vs AT-0.98T | `(12, 48, 1028)` | 12 | 26.5274 | 25.8906 | +0.6368 (+4.58%) | +1.19 | 0.004883 | **0.08301** | **NO** |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.98T | `(9, 36, 776)` | 9 | 2.2536 | 2.1824 | +0.0712 (+3.35%) | +3.85 | 0.003906 | **0.07031** | **NO** |
| **H4** | G3 Job-Size QoS% vs AT-0.98T | `(12, 48, 1204)` | 8 | 98.12 | 83.55 | +14.57 pp | +0.99 | 0.007812 | **0.125** | **NO** |
| **H4** | G3 Job-Size IPC vs AT-0.98T | `(12, 48, 1204)` | 12 | 23.6014 | 22.9939 | +0.6075 (+3.98%) | +1.55 | 0.001465 | **0.03809** | **YES** |
| **H5** | G4 Kernels Agg IPC vs AT-0.98T | `(12, 48, 972)` | 12 | 27.7452 | 25.1757 | +2.5695 (+10.98%) | +3.04 | 0.0004883 | **0.01709** | **YES** |
| **H5** | G4 Kernels E/burst vs AT-0.98T | `(12, 48, 972)` | 12 | 1.4991 | 1.5495 | -0.0505 (-3.26%) | -13.96 | 0.0004883 | **0.01709** | **YES** |
| **H5** | G4 Kernels EDP_host vs AT-0.98T | `(12, 48, 972)` | 12 | 0.0724 | 0.0841 | -0.0117 (-12.79%) | -1.10 | 0.0004883 | **0.01709** | **YES** |
| **H6** | Cross-Product Weighted Speedup vs AT-0.90T | `(3, 12, 0)` | 3 | 9.7164 | 9.4630 | +0.2534 (+2.69%) | +2.87 | 0.25 | **1** | **NO** |
| **H6** | Cross-Product QoS% vs AT-0.90T | `(3, 12, 0)` | 2 | 100.00 | 98.62 | +1.38 pp | +0.75 | 0.5 | **1** | **NO** |
| **H6** | Cross-Product E/burst vs AT-0.90T | `(3, 12, 0)` | 3 | 1.2429 | 1.2712 | -0.0283 (-2.23%) | -33.63 | 0.25 | **1** | **NO** |
| **H6** | Cross-Product EDP_host vs AT-0.90T | `(3, 12, 0)` | 3 | 0.0354 | 0.0370 | -0.0016 (-4.29%) | -4.43 | 0.25 | **1** | **NO** |
| **H6** | Cross-Product Weighted Speedup vs AT-0.98T | `(3, 12, 0)` | 3 | 9.7164 | 9.6404 | +0.0760 (+0.78%) | +0.67 | 0.5 | **1** | **NO** |
| **H6** | Cross-Product QoS% vs AT-0.98T | `(3, 12, 0)` | 3 | 100.00 | 95.09 | +4.91 pp | +0.85 | 0.25 | **1** | **NO** |
| **H6** | Cross-Product E/burst vs AT-0.98T | `(3, 12, 0)` | 3 | 1.2429 | 1.2746 | -0.0316 (-2.48%) | -70.32 | 0.25 | **1** | **NO** |
| **H6** | Cross-Product EDP_host vs AT-0.98T | `(3, 12, 0)` | 3 | 0.0354 | 0.0364 | -0.0010 (-2.70%) | -2.87 | 0.25 | **1** | **NO** |

## Secondary Diagnostic (`phase2_ipc` on Matched `s06_g1_t2l_*` Only)
| Slice | Comparator | `n_runs` (`n_nz`) | E-BLC | Ref | Mean Δ (% Δ) | `d_z` | Raw `p` | Note |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `s06_g1_t2l_*` | `AT-0.90T` | `6` (`6`) | 3.2309 | 2.7762 | +0.4547 (+16.44%) | +9.23 | 0.03125 | 13–16/16 unfinished cores matched cleanly |
| `s06_g1_t2l_*` | `AT-0.98T` | `6` (`6`) | 3.2309 | 3.0120 | +0.2189 (+7.30%) | +2.80 | 0.03125 | 13–16/16 unfinished cores matched cleanly |
- `phase2_ipc` is withheld on `s26` because `s26_g1_l2t_*` leaves only `2/16` cores unfinished at switch (Seeds 0/2; `5/16` Seed 1) and `s26_g1_t2l_125_215` has a `8 vs 6` (Seed 0) unfinished-core mismatch.

## Seed-Averaged Scenario-Level Wilcoxon Sensitivity
*Explicit floor:* Grouping 4-scenario Track A subsets by scenario yields `n_scen = 4` with an exact Wilcoxon floor of `min p = 0.125`; Track A inference therefore relies on directional consistency across all 3 seeds (`12/12` runs), effect sizes, and **raw discordant job counts (`1,184 vs 0`, `149 vs 0`)** rather than pooled McNemar p-values.

| Hyp | Test Description | `n_scen` (`n_nz`) | E-BLC | Ref | Mean Δ (% Δ / pp) | `d_z` | Raw `p` | Exact `min p` Floor |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **H1** | Host-Hetero Weighted Speedup vs AT-0.90T | `10` (`10`) | 8.0624 | 7.6754 | +0.3870 (+9.35%) | +1.04 | 0.001953 | 0.001953 |
| **H1** | Host-Hetero Agg IPC vs AT-0.90T | `10` (`10`) | 28.4953 | 27.2509 | +1.2444 (+10.14%) | +0.86 | 0.001953 | 0.001953 |
| **H1** | Host-Hetero QoS% vs AT-0.90T | `10` (`2`) | 99.95 | 97.39 | +2.56 pp | +0.36 | 0.5 | 0.001953 |
| **H2** | Host-Hetero Low-Core WS_L vs AT-0.90T | `10` (`10`) | 6.2373 | 5.9958 | +0.2416 (+12.51%) | +0.68 | 0.003906 | 0.001953 |
| **H2** | Host-Hetero Worst-Core Slowdown% vs AT-0.90T | `10` (`10`) | 58.26 | 62.02 | -3.76 pp | -1.11 | 0.001953 | 0.001953 |
| **H2** | Host-Hetero Jain's Index vs AT-0.90T | `10` (`10`) | 0.7207 | 0.7273 | -0.0066 (-1.18%) | -0.10 | 0.1055 | 0.001953 |
| **H2** | 8H_hi+8L_lo H-Core RBHR% vs AT-0.90T | `2` (`2`) | 80.04 | 73.69 | +6.35 pp | +2.29 | 0.5 | 0.5 |
| **H1** | Host-Hetero Weighted Speedup vs AT-0.98T | `10` (`10`) | 8.0624 | 7.7693 | +0.2931 (+6.95%) | +0.91 | 0.001953 | 0.001953 |
| **H1** | Host-Hetero Agg IPC vs AT-0.98T | `10` (`10`) | 28.4953 | 27.6278 | +0.8675 (+7.15%) | +0.72 | 0.003906 | 0.001953 |
| **H1** | Host-Hetero QoS% vs AT-0.98T | `10` (`6`) | 99.95 | 97.90 | +2.05 pp | +0.45 | 0.03125 | 0.001953 |
| **H2** | Host-Hetero Low-Core WS_L vs AT-0.98T | `10` (`10`) | 6.2373 | 6.0733 | +0.1641 (+8.62%) | +0.54 | 0.02734 | 0.001953 |
| **H2** | Host-Hetero Worst-Core Slowdown% vs AT-0.98T | `10` (`10`) | 58.26 | 63.14 | -4.88 pp | -1.40 | 0.001953 | 0.001953 |
| **H2** | Host-Hetero Jain's Index vs AT-0.98T | `10` (`10`) | 0.7207 | 0.7205 | +0.0002 (-0.26%) | +0.00 | 0.08398 | 0.001953 |
| **H2** | 8H_hi+8L_lo H-Core RBHR% vs AT-0.98T | `2` (`2`) | 80.04 | 73.29 | +6.75 pp | +2.64 | 0.5 | 0.5 |
| **H3** | G1 L<->T QoS% vs AT-0.90T | `8` (`6`) | 99.73 | 70.62 | +29.11 pp | +0.73 | 0.03125 | 0.007812 |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.90T | `4` (`4`) | 99.52 | 47.82 | +51.70 pp | +0.94 | 0.125 | 0.125 |
| **H3** | G1 T->L post_sw_cpu_cycles vs AT-0.90T | `4` (`4`) | 22803343.7 | 25912226.2 | -3108882.6 (-11.94%) | -4.96 | 0.125 | 0.125 |
| **H3** | G1 T->L agg_ipc vs AT-0.90T | `4` (`4`) | 20.0839 | 20.5215 | -0.4376 (+0.01%) | -0.20 | 0.875 | 0.125 |
| **H3** | G1 T->L uncap_ipc vs AT-0.90T | `4` (`4`) | 26.5274 | 25.7943 | +0.7331 (+4.76%) | +1.39 | 0.25 | 0.125 |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.90T | `3` (`3`) | 2.2536 | 2.2370 | +0.0166 (+0.52%) | +0.26 | 1 | 0.25 |
| **H4** | G3 Job-Size QoS% vs AT-0.90T | `4` (`2`) | 98.12 | 83.84 | +14.29 pp | +0.87 | 0.5 | 0.125 |
| **H4** | G3 Job-Size IPC vs AT-0.90T | `4` (`4`) | 23.6014 | 22.8551 | +0.7463 (+4.60%) | +2.88 | 0.125 | 0.125 |
| **H5** | G4 Kernels Agg IPC vs AT-0.90T | `4` (`4`) | 27.7452 | 25.0519 | +2.6933 (+11.48%) | +2.86 | 0.125 | 0.125 |
| **H5** | G4 Kernels E/burst vs AT-0.90T | `4` (`4`) | 1.4991 | 1.5475 | -0.0484 (-3.14%) | -35.17 | 0.125 | 0.125 |
| **H5** | G4 Kernels EDP_host vs AT-0.90T | `4` (`4`) | 0.0724 | 0.0843 | -0.0118 (-13.08%) | -1.02 | 0.125 | 0.125 |
| **H3** | G1 L<->T QoS% vs AT-0.98T | `8` (`7`) | 99.73 | 70.56 | +29.17 pp | +0.73 | 0.01562 | 0.007812 |
| **H3** | G1 L->T Phase-2 QoS% vs AT-0.98T | `4` (`4`) | 99.52 | 47.68 | +51.84 pp | +0.95 | 0.125 | 0.125 |
| **H3** | G1 T->L post_sw_cpu_cycles vs AT-0.98T | `4` (`4`) | 22803343.7 | 26550042.4 | -3746698.7 (-14.04%) | -4.98 | 0.125 | 0.125 |
| **H3** | G1 T->L agg_ipc vs AT-0.98T | `4` (`4`) | 20.0839 | 20.8298 | -0.7459 (-0.84%) | -0.38 | 1 | 0.125 |
| **H3** | G1 T->L uncap_ipc vs AT-0.98T | `4` (`4`) | 26.5274 | 25.8906 | +0.6368 (+4.58%) | +1.14 | 0.25 | 0.125 |
| **H3** | G2 Mid-Job Splices IPC vs AT-0.98T | `3` (`3`) | 2.2536 | 2.1824 | +0.0712 (+3.35%) | +6.53 | 0.25 | 0.25 |
| **H4** | G3 Job-Size QoS% vs AT-0.98T | `4` (`3`) | 98.12 | 83.55 | +14.57 pp | +0.90 | 0.25 | 0.125 |
| **H4** | G3 Job-Size IPC vs AT-0.98T | `4` (`4`) | 23.6014 | 22.9939 | +0.6075 (+3.98%) | +3.05 | 0.125 | 0.125 |
| **H5** | G4 Kernels Agg IPC vs AT-0.98T | `4` (`4`) | 27.7452 | 25.1757 | +2.5695 (+10.98%) | +2.80 | 0.125 | 0.125 |
| **H5** | G4 Kernels E/burst vs AT-0.98T | `4` (`4`) | 1.4991 | 1.5495 | -0.0505 (-3.26%) | -15.67 | 0.125 | 0.125 |
| **H5** | G4 Kernels EDP_host vs AT-0.98T | `4` (`4`) | 0.0724 | 0.0841 | -0.0117 (-12.79%) | -1.00 | 0.125 | 0.125 |
| **H6** | Cross-Product Weighted Speedup vs AT-0.90T | `1` (`1`) | 9.7164 | 9.4630 | +0.2534 (+2.69%) | +inf | 1 | 1 |
| **H6** | Cross-Product QoS% vs AT-0.90T | `1` (`1`) | 100.00 | 98.62 | +1.38 pp | +inf | 1 | 1 |
| **H6** | Cross-Product E/burst vs AT-0.90T | `1` (`1`) | 1.2429 | 1.2712 | -0.0283 (-2.23%) | +inf | 1 | 1 |
| **H6** | Cross-Product EDP_host vs AT-0.90T | `1` (`1`) | 0.0354 | 0.0370 | -0.0016 (-4.29%) | +inf | 1 | 1 |
| **H6** | Cross-Product Weighted Speedup vs AT-0.98T | `1` (`1`) | 9.7164 | 9.6404 | +0.0760 (+0.78%) | +inf | 1 | 1 |
| **H6** | Cross-Product QoS% vs AT-0.98T | `1` (`1`) | 100.00 | 95.09 | +4.91 pp | +inf | 1 | 1 |
| **H6** | Cross-Product E/burst vs AT-0.98T | `1` (`1`) | 1.2429 | 1.2746 | -0.0316 (-2.48%) | +inf | 1 | 1 |
| **H6** | Cross-Product EDP_host vs AT-0.98T | `1` (`1`) | 0.0354 | 0.0364 | -0.0010 (-2.70%) | +inf | 1 | 1 |

### Methodological & Attribution Notes
- **(a) Global Holm–Bonferroni family:** Step-down adjusted across all `m = 44` run-level exact Wilcoxon tests (`alpha = 0.05`).
- **(b) Exact-test sample floors:** `H6` (`n_runs = 3`) has `min p = 0.25`; 4-scenario Track A seed-averaged slices (`n_scen = 4`) have `min p = 0.125` — read alongside 3-seed `12/12` consistency, `d_z`, and raw discordant job counts (`1,184 vs 0`, `149 vs 0`).
- **(c) `phase2_ipc` window:** Averages only jobs `j = switch..15` (`WIN_JOBS = 16` in `Main.cpp`).
- **(d) Frozen control instruction limit:** Section 3's frozen `main` Constant `1.50x` control ran at `2M` insts/core vs. `6M` insts/core on dynamic `L->T` / `T->L`.
- **(e) Group 2 splices vs `AT-0.90T`:** Across 9 runs, E-BLC maintains `100%` QoS at IPC parity with `AT-0.90T` (`+0.52%`, `3/9` wins, `p = 0.91`), while beating `AT-0.98T`.
- **(f) `s26_g1_t2l_125_215` trade-off:** Buying `77.3% -> 99.5%` QoS (`77.3% -> 99.5%`) incurs `-11.56%` 3-seed capped IPC (`+10.54%` `EDP_host`) while improving modeled `E/burst` (`-2.30%`) and post-switch completion (`-12.29%`).
- **(g) Group 4 kernel hetero:** Proves throughput and modeled DRAM energy efficiency at matched `100%` QoS (not superior QoS robustness): `s26_g4_add_altB` and `s26_g4_relu_altA` gain `+11.28%` and `+10.98%` IPC with `100.0%` / `100.0%` of jobs staying at `P = 64` (zero elastic-`P` triggers).

## Pooled Job-Level Exact McNemar Outcomes *(Explicitly Non-Independent Job Counts)*
| Slice | Baseline | `(n_runs, n_ch, n_jobs)` | `n10` | `n01` | Exact `p` |
|---|---|---|---:|---:|---:|
| H3 (L->T Phase-2) | `at090` | `(12, 48, 1960)` | **1,184** | 0 | **7.61e-357** |
| H4 (All G3 sizes) | `at090` | `(12, 48, 1204)` | **149** | 0 | **2.803e-45** |
| H3 (L->T Phase-2) | `at098` | `(12, 48, 1960)` | **1,176** | 0 | **1.95e-354** |
| H4 (All G3 sizes) | `at098` | `(12, 48, 1204)` | **153** | 0 | **1.752e-46** |
