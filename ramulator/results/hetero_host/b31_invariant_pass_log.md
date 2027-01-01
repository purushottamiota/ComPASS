# Task B3.1 — Full 171-Run Automated Invariant Pass Log

- **Total Track B Runs Audited:** `171/171` (`42` Group 0 1c profiles + `30` Group 1 16c standalone + `72` Group 2 S26 co-exec + `18` Group 3 S06 co-exec + `9` Group 4 X-Prod)
- **Global Verdict:** **`ALL PASS (171/171)`**

## Mandatory Automated Invariant Summary (`INV-1`..`INV-8` + `CFG-LOCK`)

| Check ID | Invariant | Scope | Pass / Total | Observed Extreme / Evidence |
|---|---|---|---:|---|
| `INV-1` | `Useless_ACTs == 0` (E-BLC) | `33` E-BLC runs | `33/33` | `max(Useless_ACTs) = 0` |
| `INV-2` | `Addr_Overflow_Reqs == 0` | `171` all runs | `171/171` | `max(addr_overflow) = 0` |
| `INV-3` | `host_util <= 1.0000` (E-BLC) | `33` E-BLC runs | `33/33` | `max(host_util) = 1.000000` |
| `INV-4` | Per-channel & agg CAS conservation | `171` all runs | `171/171` | `max_ch_diff = 21`, `max_agg_diff = 60` (`<= 256` pipeline bound) |
| `INV-5` | `>= 11` completed PIM jobs/ch | `99` co-exec runs | `99/99` | `global min(jobs/ch) = 18` |
| `INV-6` | Fast-core snapshot + L-core replay | `171` all runs | `171/171` | `100%` exact `record_insts` snapshots + `100%` L-core post-limit replay |
| `INV-7` | All-8-rank `active_cycles` > 0 | `129` 16c runs | `129/129` | `avg_8rank_active_pct` range `53.79%..95.24%` |
| `INV-8` | Cross-product `job_size <= 98,304` | `9` Group 4 runs | `9/9` | `max(job_size) = 98,304` (17b/139B compliant) |
| `CFG-LOCK` | `warm_off_gb02_nolend` & periodic release | `99` co-exec runs | `99/99` | `quota_lends = 0`, `release_err = 0` ticks |

## Per-Group Coverage

| Group | Runs | Passed | Seeds |
|---|---:|---:|---|
| `group0_1c_profile` | 42 | 42 | `0` |
| `group1_16c_standalone` | 30 | 30 | `0,1,2` |
| `group2_spec2026` | 72 | 72 | `0,1,2` |
| `group3_spec2006` | 18 | 18 | `0,1,2` |
| `group4_xprod` | 9 | 9 | `0,1,2` |
