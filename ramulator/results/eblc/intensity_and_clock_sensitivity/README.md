# Host Memory-Intensity & Clock-Ratio Sensitivity Studies with E-BLC (`SPEC CPU2006`, JESD209-5C)

Machine-readable summary: [intensity_and_clock_sensitivity_summary.csv](intensity_and_clock_sensitivity_summary.csv)

All 4 folders reuse the frozen 5-policy baselines from `ramulator/results/spec2006/{intensity_low,intensity_medium,intensity_high,sensitivity_3.2ghz}` via `--baseline-dir` (leaving `ramulator/results/spec2006/` untouched) and add the headline **E-BLC** configuration (`--pim-scope eblc_rank --eblc-blp on --eblc-qos on --eblc-prea-look on --eblc-lending on --eblc-adaptive-lending on --eblc-decouple-base-n on`, `P <= 128`, `warm_start=off`, `Target = 2.15x`).

All safety invariants pass across every run: `Addr_Overflow_Reqs = 0`, `Useless_ACTs = 0` on `E-BLC`, `MaxUtil = 1.0000` on all 4 `E-BLC` runs, and matching `PIM_Only_Ticks` (`709,928` for `intensity_*`; `709,834` for `sensitivity_3.2ghz`).

## Summary Comparison (`AT-BLC` vs. Headline `E-BLC`)
| Regime | Folder | `AT-BLC` IPC | `AT-BLC` SD% | `AT-BLC` QoS% | `E-BLC` IPC | `E-BLC` SD% | `E-BLC` WstCore% | `E-BLC` QoS% | `E-BLC` Wrst/Tgt | IPC Gain vs `AT-BLC` | Mode PREA (`AT` -> `E`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Host Intensity: Low (`8M` insts) | [intensity_low](intensity_low/) | 33.6838 | 24.55% | 100.00% | **35.2443** | **21.05%** | 32.17% | **100.00%** | 0.963x | **+4.63%** (`-3.50 pp`) | 44,050 -> 29,631 |
| Host Intensity: Medium | [intensity_medium](intensity_medium/) | 4.9011 | 48.83% | 100.00% | **5.5308** | **42.25%** | 44.35% | **100.00%** | 0.970x | **+12.85%** (`-6.58 pp`) | 79,440 -> 48,483 |
| Host Intensity: High | [intensity_high](intensity_high/) | 2.4897 | 50.81% | 100.00% | **2.9563** | **41.58%** | 43.34% | **100.00%** | 0.974x | **+18.74%** (`-9.23 pp`) | 124,521 -> 76,845 |
| `1:1` CPU:DRAM (`3.2 GHz`) | [sensitivity_3.2ghz](sensitivity_3.2ghz/) | 7.6902 | 41.53% | 100.00% | **8.5347** | **35.11%** | 47.23% | **100.00%** | 0.966x | **+10.98%** (`-6.42 pp`) | 90,999 -> 55,803 |

- Notice that on `intensity_low`, even `ST-BLC` reaches only `33.33%` QoS (`34.3506` IPC, `23.05%` SD), while `E-BLC` achieves `100.00%` QoS AND higher host IPC (`35.2443` IPC, `21.05%` SD) than every evaluated policy (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`).
- Host throughput improvements grow monotonically with host memory intensity (`+4.63%` low -> `+12.85%` medium -> `+18.74%` high vs. `AT-BLC`) at `100.00%` PIM QoS and `0` useless activates.
