# Task B3.2 — Frozen 3-Seed Track B CSV Bundle Manifest

- **Frozen Timestamp:** `2027-01-01T15:38:45` | **Branch HEAD at Freeze:** `e83d8eb3`
- **Standardized CSV Bundle (`ramulator/results/hetero_host/frozen_3seed/`):**

| File | Rows | Cols | SHA-256 (prefix) | Status |
|---|---:|---:|---|---|
| `standalone_trace_profile.csv` | `42` | `11` | `22c031533b0ef673...` | Verified |
| `trackB_per_core_metrics.csv` | `1,584` | `16` | `a6f2aa1c91adde2b...` | Verified |
| `trackB_run_summary.csv` | `99` | `24` | `dd17993cc284572d...` | Verified |
| `trackB_energy_edp.csv` | `99` | `18` | `e1c7661d63ac609d...` | Verified |
| `trackB_energy_edp_3seed.csv` *(3-seed summary)* | `11` | `25` | `3d1c04dd8bb81719...` | Verified |

## Cross-CSV Integrity Checks
- `sum(ipc_shared)` vs `agg_ipc` max diff: `0.000049` (`< 5e-3`)
- `sum(norm_speedup)` vs `ws_total` max diff: `0.000050` (`< 5e-3`)
- `(e_per_burst_nj / edp_host_idx)` vs `agg_ipc` max diff: `0.000763` (`< 5e-3`)
- `e_bg + e_ref + e_ras + e_cas` vs `e_tot_nj` max diff: `0.0100 nJ` (`< 0.05 nJ`)
