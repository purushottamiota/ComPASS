# Task B3.2 — Day 3 Midday Handoff & `a33_full_h1_h6_stats.py` Ingestion Check

- **Track A Script Verified:** `origin/hetero-pim:ramulator/scripts/a33_full_h1_h6_stats.py` (`rc = 0`)
- **Track B Input Bundle:** `ramulator/results/hetero_host/frozen_3seed/` (`4` standardized CSVs)
- **Total Joint Tests Generated:** `44` primary run-level exact Wilcoxon tests (`H1=6, H2=8, H3=12, H4=4, H5=6, H6=8`)

## Track B Supported Hypotheses (`H1`, `H2`, `H6`) Ingestion Summary

| Hyp | Test Description | `n_runs` | `E-BLC` Mean | `Ref` Mean | `Mean Delta` | `d_z` | Raw `p` | Holm `p` (`m=44`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `H1` | Host-Hetero Weighted Speedup vs AT-0.90T | 30 | 8.06242 | 7.67544 | 0.386977 | 1.06972 | 1.86265e-09 | 8.19564e-08 |
| `H1` | Host-Hetero Agg IPC vs AT-0.90T | 30 | 28.4953 | 27.2509 | 1.2444 | 0.885915 | 1.86265e-09 | 8.19564e-08 |
| `H1` | Host-Hetero QoS% vs AT-0.90T | 30 | 99.9537 | 97.393 | 2.56067 | 0.373981 | 0.03125 | 0.46875 |
| `H1` | Host-Hetero Weighted Speedup vs AT-0.98T | 30 | 8.06242 | 7.76933 | 0.293093 | 0.921791 | 1.02445e-07 | 3.99537e-06 |
| `H1` | Host-Hetero Agg IPC vs AT-0.98T | 30 | 28.4953 | 27.6278 | 0.867497 | 0.729668 | 6.91041e-07 | 2.62596e-05 |
| `H1` | Host-Hetero QoS% vs AT-0.98T | 30 | 99.9537 | 97.903 | 2.05067 | 0.455116 | 0.000488281 | 0.0170898 |
| `H2` | Host-Hetero Low-Core WS_L vs AT-0.90T | 30 | 6.23732 | 5.99575 | 0.24157 | 0.699448 | 4.65661e-08 | 1.86265e-06 |
| `H2` | Host-Hetero Worst-Core Slowdown% vs AT-0.90T | 30 | 58.259 | 62.0153 | -3.75633 | -1.14685 | 3.53903e-08 | 1.451e-06 |
| `H2` | Host-Hetero Jain's Index vs AT-0.90T | 30 | 0.720673 | 0.72732 | -0.00664667 | -0.107975 | 0.00256009 | 0.0537619 |
| `H2` | 8H_hi+8L_lo H-Core RBHR% vs AT-0.90T | 6 | 80.0406 | 73.6865 | 6.35408 | 2.9124 | 0.03125 | 0.46875 |
| `H2` | Host-Hetero Low-Core WS_L vs AT-0.98T | 30 | 6.23732 | 6.07327 | 0.164053 | 0.545527 | 0.00218778 | 0.0481311 |
| `H2` | Host-Hetero Worst-Core Slowdown% vs AT-0.98T | 30 | 58.259 | 63.1417 | -4.88267 | -1.44992 | 3.72529e-09 | 1.56462e-07 |
| `H2` | Host-Hetero Jain's Index vs AT-0.98T | 30 | 0.720673 | 0.720487 | 0.000186667 | 0.00420268 | 0.002987 | 0.05974 |
| `H2` | 8H_hi+8L_lo H-Core RBHR% vs AT-0.98T | 6 | 80.0406 | 73.2949 | 6.74569 | 3.37158 | 0.03125 | 0.46875 |
| `H6` | Cross-Product Weighted Speedup vs AT-0.90T | 3 | 9.7164 | 9.46303 | 0.253367 | 2.87438 | 0.25 | 1 |
| `H6` | Cross-Product QoS% vs AT-0.90T | 3 | 100 | 98.6167 | 1.38333 | 0.752297 | 0.5 | 1 |
| `H6` | Cross-Product E/burst vs AT-0.90T | 3 | 1.24292 | 1.27123 | -0.0283057 | -33.629 | 0.25 | 1 |
| `H6` | Cross-Product EDP_host vs AT-0.90T | 3 | 0.035425 | 0.0370163 | -0.00159133 | -4.42871 | 0.25 | 1 |
| `H6` | Cross-Product Weighted Speedup vs AT-0.98T | 3 | 9.7164 | 9.64043 | 0.0759667 | 0.673597 | 0.5 | 1 |
| `H6` | Cross-Product QoS% vs AT-0.98T | 3 | 100 | 95.09 | 4.91 | 0.850149 | 0.25 | 1 |
| `H6` | Cross-Product E/burst vs AT-0.98T | 3 | 1.24292 | 1.27456 | -0.0316377 | -70.3231 | 0.25 | 1 |
| `H6` | Cross-Product EDP_host vs AT-0.98T | 3 | 0.035425 | 0.0364073 | -0.000982333 | -2.86568 | 0.25 | 1 |
