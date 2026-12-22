# Tight-Deadline (`1.25x`) Quota Baselines (`ST-BLC` / `AT-BLC`, JESD209-5C)

Machine-readable summary: [tight_125x_baselines_summary.csv](tight_125x_baselines_summary.csv)

All 8 runs reuse the frozen JESD209-5C `Baseline`, `FR-FCFS`, `Batch`, and default `N`/`P` rows via `--baseline-dir` (`ramulator/results/spec2006/target1.25` and `ramulator/results/spec2026/target1.25`, left untouched) and re-run only the target `ST-BLC` or `AT-BLC` policy under `--pim-scope channel` (`PIM-Only = 709,928` ticks, `Target = 887,410` ticks, `Addr_Overflow_Reqs = 0`).

- **`P = 128` baselines (`ST-BLC N=16, P=128` and `AT-BLC N in [16,128], P=128`)**: Explicitly requested by `docs/Paper_Skeleton_E-BLC.docx` for `1.25x`. Neither meets `100%` QoS on either suite (`96.15%` on `SPEC2006`, `93.94%` on `SPEC2026`).
- **`P = 256` baselines (`ST-BLC N=16, P=256` and `AT-BLC N in [16,128], P=256`)**: Apples-to-apples quota-ceiling comparison alongside `E-BLC` (`P <= 256` escalation). Static `P=256` reaches `100.00%` QoS (`0.908x–0.910x`) by paying `256`-request PIM turns every turn, which costs **-1.87 IPC (-4.11 pp higher slowdown)** vs. `E-BLC Full (warm P<=256 gb02)` on `SPEC2026` (`31.2208` IPC, `31.46%` SD, `100.00%` QoS in [`../decoupled_and_tight_qos/`](../decoupled_and_tight_qos/)).

## SPEC CPU2006 (`1.25x`, `Target = 887,410`)
| Policy / Config | Folder | Host IPC | SD% | WstCore SD% | Job QoS% | Ch QoS% | Wrst/Tgt | Mean `H` | Mean `P` | Mode PREA | StallCyc |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ST-BLC (N=16, P=128)` | [stblc_n16_p128](spec2006/stblc_n16_p128/) | 5.2372 | 67.52% | 74.99% | 96.15% | 99.04% | 1.001x | 15.54 | 128.00 | 151132 | 18750392 |
| `AT-BLC (N in [16,128], P=128)` | [atblc_p128](spec2006/atblc_p128/) | 5.1935 | 67.79% | 74.63% | 96.15% | 99.04% | 1.003x | 15.63 | 128.00 | 151462 | 18747587 |
| `ST-BLC (N=16, P=256)` | [stblc_n16_p256](spec2006/stblc_n16_p256/) | 5.2824 | 67.24% | 71.51% | **100.00%** | 100.00% | 0.908x | 15.44 | 256.00 | 67398 | 12208704 |
| `AT-BLC (N in [16,128], P=256)` | [atblc_p256](spec2006/atblc_p256/) | 5.2758 | 67.28% | 72.16% | **100.00%** | 100.00% | 0.910x | 16.28 | 256.00 | 66192 | 12376679 |
| `E-BLC Full (cold P<=256 gb04)` *(ref)* | [../decoupled_and_tight_qos](../decoupled_and_tight_qos/tight_qos_1.25x/spec2006/full_cold_p256_gb04/) | 5.2350 | 67.53% | 74.02% | **100.00%** | 100.00% | 0.995x | — | 127.6 | 91894 | — |

## SPEC CPU2026 (`1.25x`, `2x16`-Core Mixes Avg, `Target = 887,410`)
| Policy / Config | Folder | Host IPC | SD% | WstCore SD% | Job QoS% | Ch QoS% | Wrst/Tgt | Mean `H` | Mean `P` | Mode PREA | StallCyc |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ST-BLC (N=16, P=128)` | [stblc_n16_p128](spec2026/stblc_n16_p128/) | 31.5009 | 30.88% | 76.00% | 93.94% | 95.45% | 1.009x | 15.71 | 128.00 | 95122 | 11507556 |
| `AT-BLC (N in [16,128], P=128)` | [atblc_p128](spec2026/atblc_p128/) | 31.3732 | 31.18% | 76.11% | 93.94% | 96.21% | 1.008x | 15.77 | 128.00 | 95468 | 11564056 |
| `ST-BLC (N=16, P=256)` | [stblc_n16_p256](spec2026/stblc_n16_p256/) | 28.4213 | 37.66% | 72.53% | **100.00%** | 100.00% | 0.908x | 15.74 | 256.00 | 41708 | 7521942 |
| `AT-BLC (N in [16,128], P=256)` | [atblc_p256](spec2026/atblc_p256/) | 29.3465 | 35.57% | 73.32% | **100.00%** | 100.00% | 0.909x | 18.36 | 256.00 | 42896 | 7929164 |
| `E-BLC Full (warm P<=256 gb02)` *(ref)* | [../decoupled_and_tight_qos](../decoupled_and_tight_qos/tight_qos_1.25x/spec2026/full_warm_p256_gb02/) | 31.2208 | 31.46% | 76.12% | **100.00%** | 100.00% | 0.999x | — | 119.3 | 66242 | — |
