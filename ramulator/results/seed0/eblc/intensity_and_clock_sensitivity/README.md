# Host Memory-Intensity & Clock-Ratio Sensitivity Studies with E-BLC (`SPEC CPU2006`, JESD209-5C)

Machine-readable summary: [intensity_and_clock_sensitivity_summary.csv](intensity_and_clock_sensitivity_summary.csv)

All 8 folders reuse the frozen 5-policy baselines from `ramulator/results/seed0/spec2006/{intensity_low,intensity_medium,intensity_high,sensitivity_3.2ghz}` via `--baseline-dir`:
- `intensity_{low,medium,high}` and `sensitivity_3.2ghz` run the headline **E-BLC** configuration (`--pim-scope eblc_rank --eblc-blp on --eblc-qos on --eblc-prea-look on --eblc-lending on --eblc-adaptive-lending on --eblc-decouple-base-n on`, `P <= 128`, `warm_start=off`, `Target = 2.15x`, `2M` insts for `medium`/`high`/`3.2ghz`, `8M` insts for `low`).
- `*_atblc_rank` folders run the matching iso-instruction **AT-BLC (rank)** controls (`--pim-scope rank --protect-actq-banks off`).

All safety invariants pass across every run: `Addr_Overflow_Reqs = 0`, `Useless_ACTs = 0` on `E-BLC`, `MaxUtil = 1.0000` on all 4 `E-BLC` runs, and matching `PIM_Only_Ticks` (`709,928` for `intensity_*`; `709,834` for `sensitivity_3.2ghz`).

## Summary Comparison (`AT-BLC (ch)` vs. `AT-BLC (rank)` vs. Headline `E-BLC`)
| Regime | `AT-BLC (ch)` IPC / SD% | `AT-BLC (rank)` IPC / SD% / UslACT | `E-BLC` IPC / SD% / WstCore% | `E-BLC` QoS% (`Wrst/T`) | Gain vs `AT-BLC (ch)` | Gain vs `AT-BLC (rank)` | Mode PREA (`AT-rk` -> `E`) |
|---|---|---|---|:---:|---:|---:|---:|
| Host Intensity: Low (`8M`) | `33.6838` / `24.55%` | `33.7063` / `24.50%` / `1,569` | **`35.2443`** / **`21.05%`** / `32.17%` | `100.00%` (`0.963x`) | `+4.63%` (`-3.50 pp`) | **`+4.56%`** (`-3.45 pp`) | `28,776` -> `29,631` (`29.6k` vs `44.1k` ch) |
| Host Intensity: Medium (`2M`) | `4.9011` / `48.83%` | `4.8581` / `49.27%` / `21,409` | **`5.5308`** / **`42.25%`** / `44.35%` | `100.00%` (`0.970x`) | `+12.85%` (`-6.58 pp`) | **`+13.85%`** (`-7.02 pp`) | `51,617` -> `48,483` |
| Host Intensity: High (`2M`) | `2.4897` / `50.81%` | `2.5126` / `50.35%` / `55,541` | **`2.9563`** / **`41.58%`** / `43.34%` | `100.00%` (`0.974x`) | `+18.74%` (`-9.23 pp`) | **`+17.66%`** (`-8.77 pp`) | `80,941` -> `76,845` |
| `1:1` CPU:DRAM (`3.2 GHz`, `2M`) | `7.6902` / `41.53%` | `7.6333` / `41.96%` / `22,891` | **`8.5347`** / **`35.11%`** / `47.23%` | `100.00%` (`0.966x`) | `+10.98%` (`-6.42 pp`) | **`+11.81%`** (`-6.85 pp`) | `59,846` -> `55,803` |

- On `intensity_low`, `ST-BLC` reaches only `33.33%` QoS (`34.3506` IPC, `23.05%` SD), while `E-BLC` achieves `100.00%` QoS AND higher host IPC (`35.2443` IPC, `21.05%` SD) than every evaluated policy (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC (ch)`, `AT-BLC (rank)`).
- Host throughput improvements over `AT-BLC (rank)` grow monotonically with host memory intensity (`+4.56%` low -> `+13.85%` medium -> `+17.66%` high) at `100.00%` PIM QoS and `0` useless activates.
