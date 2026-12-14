# Section 3: ComPASS Baseline & Modeling Correction Report (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC`)

This document captures the verified ComPASS Evaluation Baseline & Modeling Corrections on branch `modelling_correction` across **all 6 configurations (`Baseline`, `FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC [Exploratory]`)**, incorporating all correctness, protocol, scheduler, accounting, periodic PIM release, and Section 3 freeze refinements documented in [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md) inside [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp), [`LPDDR5.h`](../ramulator/src/LPDDR5.h), [`Request.h`](../ramulator/src/Request.h), [`Memory.h`](../ramulator/src/Memory.h), [`Config.h`](../ramulator/src/Config.h), [`Main.cpp`](../ramulator/src/Main.cpp), [`Controller.h`](../ramulator/src/Controller.h), and [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg):
- **Primary `3:4` Clock Configuration (`2.40 GHz` CPU / `3.20 GHz` WCK) + `1:1` (`3.20 GHz`) Sensitivity:** Set `cpu_tick = 3`, `mem_tick = 4` (`2.40 GHz` CPU, matching ComPASS) as the primary baseline while retaining `1:1` (`3.20 GHz`) in [`results/spec2006/sensitivity_3.2ghz/`](../ramulator/results/spec2006/sensitivity_3.2ghz/). Fixed `PerJob_Extra_Cyc` and `Beats_Serial_Bound` to subtract `dram_cycles` so per-job overhead stays strictly in DRAM ticks (`0.3125 ns`).
- **Simulator & Accounting Refinements:** Per-`Trace` writeback state; `LPDDR5_8Gb_x16` `8.00 GiB` geometry; synchronized `64 B` split reads; uniform ComPASS §4.1/§5.1 row-boundary `PREA` + `+4`-tick `PIM-ACT` + channel-wide `pim_scope = channel` across all policies; per-channel turn-length counters + 6-bin histograms (`MeanH_T`, `MeanP_T`); `AT-BLC` `W_cur` switched to issued requests (`pim_job_work_issued`) with per-job `last_epoch_delta = 0.0` resets; steady-state (`j >= 1`) `Stdy/Tgt`, `ExecLat`, `Harmonic_Speedup`, `Worst_Core_Slowdown_Pct`, `Ch_PIM_Comp_StdDev_Ticks`, `ACTs_Per_Host_Line`, `Wasted_ACTs_Per_Switch`, and `per_core_time_to_limit.csv` replacing capped-instruction window heuristics.
- **Unified Core & `E-BLC` Preparation Scaffolding:** `ST_BLC`, `AT_BLC`, and `E_BLC` share one loop with default-`off` flags (`eblc_lending`, `eblc_blp`, placeholders `eblc_qos` and `eblc_prea_look`), verified **bit-for-bit identical to `AT-BLC`** when all flags are `off` (`[PARITY-PASS]`); `evaluate_policies.py` sets `eblc_lending=on` only on the exploratory `E-BLC` row without constant tuning or QoS/PREA-lookahead control logic.
- **Dynamic QoS Scaling:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py) sets `pim_target_time` dynamically to **`2.15 × PIM-Only` = `1,505,219` ticks** (`0.4704 ms` vs. `700,102`-tick `PIM-Only` at `3:4`), modeling a tight **`GPT-3 6.7B`-like** regime where static `ST-BLC` fails QoS, paired with a lighter **`3.0 ×` (`GPT-3 XL`-like, `2,100,306` ticks)** regime where `ST-BLC` passes.

> **Anchor Policy Summary (`2.4 GHz`, `3:4`):** **`AT-BLC` (`N_init = 64 ∈ [16, 128]`, `P = 64`, `d = 8`, `λ = 0.01`, fixed `0.90T`)** achieves **`0` missed PIM jobs** across **all** evaluated regimes (`SPEC2006 2.15x`, `SPEC2006 3.0x`, `SPEC2026 2.15x`, and `LOW`/`MEDIUM`/`HIGH` host-intensity mixes), beating both `FR-FCFS (50% Cap)` (`40.32%` / `14.77%` / `50.99%` slowdowns with QoS misses) and `Batch` (`52.08%` / `17.86%` / `63.37%` slowdowns) on host slowdown, harmonic speedup, worst-core slowdown, and PIM deadline compliance (`Stdy/Tgt = 0.869x–0.909x`). For the complete bug-by-bug log, see [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md); for the consolidated modeling catalog, see [`docs/modeling_decisions_for_review.md`](./modeling_decisions_for_review.md).

---

## 1. PIMSimulator Reproduction (`GEMV`, `ADD`, `MUL`, `ReLU`)

Re-executed across the full 12-configuration + `A3` cross-protocol verification matrix on the rebuilt `./sim` binary (`scons NO_LIBRARY=1 -j16`) using [`PIMSimulator/run_step3_matrix.sh`](../PIMSimulator/run_step3_matrix.sh) and parsed via [`PIMSimulator/evaluate_fig7.py`](../PIMSimulator/evaluate_fig7.py).

- **Verified Log & CSV Sources:** [`PIMSimulator/results/step3_matrix/final.txt`](../PIMSimulator/results/step3_matrix/final.txt), [`PIMSimulator/results/aao_speedup_data.csv`](../PIMSimulator/results/aao_speedup_data.csv), [`PIMSimulator/results/fig7_aao_speedup.png`](../PIMSimulator/results/fig7_aao_speedup.png).
- **Hardware Configuration:** `64` channels (`4` HBM2-PIM stacks × `16` pseudo-channels), `16` banks/channel (`ini/HBM2_samsung_2M_16B_x64.ini`), `1 GHz` clock (`1 ns/cycle`), PREA-aware §5.1 scheduling enabled (`PIMACT_PREA_AWARE=1`).

### 1.1 Protocol Comparison: Legacy Baseline vs. `PIM-ACT` (`AAO=0`) vs. `PIM-ACT + AAO` (`AAO=1`)

Baseline results under `AAO=0` and `AAO=1` were verified bitwise-identical (`9,626` / `57,923` / `19,280` / `25,131` total cycles).

| Kernel (Paper Dim.) | Metric Scope | Legacy Baseline (cyc) | `PIM-ACT` (`AAO=0`) (cyc / vs. Base) | `PIM-ACT + AAO` (`AAO=1`) (cyc / vs. Base) | AAO Gain (`pp`) | Paper Target (`AAO=0` / `AAO=1`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`GEMV`** (`4096×4096`) | **Compute Region** | `13,483` | `13,059` (**`+3.25%`**) | `12,681` (**`+6.32%`**) | `+3.08 pp` | `+2.54%` / `+9.65%` |
| | Whole-Run | `57,923` | `57,567` (`+0.62%`) | `57,189` (`+1.28%`) | `+0.66 pp` | — |
| **`ADD`** (`1M`) | **Compute Region** | `3,308` | `3,087` (**`+7.16%`**) | `3,087` (**`+7.16%`**) | `0.00 pp` | `+9.68%` / `+10.00%` |
| | Whole-Run | `9,626` | `9,468` (`+1.67%`) | `9,468` (`+1.67%`) | `0.00 pp` | — |
| **`MUL`** (`2M`) | **Compute Region** | `6,286` | `6,141` (**`+2.36%`**) | `6,141` (**`+2.36%`**) | `0.00 pp` | `+11.38%` / `+11.53%` |
| | Whole-Run | `19,280` | `19,194` (`+0.45%`) | `19,194` (`+0.45%`) | `0.00 pp` | — |
| **`ReLU`** (`4M`) | **Compute Region** | `7,660` | `7,877` (**`−2.75%`**) | `7,877` (**`−2.75%`**) | `0.00 pp` | `+4.51%` / `+4.65%` |
| | Whole-Run | `25,131` | `25,809` (`−2.63%`) | `25,809` (`−2.63%`) | `0.00 pp` | — |

> **AAO Activation & Sensitivity Note (`#5`):** Runtime `[AAO-HIST]` counters show `OP_MOV_HOST_TO_RF` (`optype=32`) fires **`2,048` times** out of `6,464` `PIM_ACT`s in `GEMV` (`0` times in `ADD`, `MUL`, `ReLU`). Under the uniform AAO timing calibration sweep (`α ∈ [1.0, 0.0]`), `GEMV` region speedup spans **`+3.19%` to `+11.75%`**, bracketing the paper's `+9.65%` claim (see [`docs/aao_calibration_and_sensitivity.md`](./aao_calibration_and_sensitivity.md)).

### 1.2 Bitwise Functional & Diagnostic Verification (`A3_*` + Reference Checks)

All checks in [`PIMSimulator/results/step3_matrix/final.txt`](../PIMSimulator/results/step3_matrix/final.txt) exited cleanly (`rc=0`, `[  PASSED  ]`):

- **Bitwise Cross-Protocol Match (`A3_gemv_4kx4k`, `A3_add_1m`, `A3_mul_2m`, `A3_relu_4m`):**
  - Tested under **both** `AAO=1` and `AAO=0`.
  - `[A3-OK]` bitwise-identical (`0` `[A3-FAIL]` mismatches): `4,096` bursts (`GEMV`), `65,536` bursts (`ADD`), `131,072` bursts (`MUL`), `262,144` bursts (`ReLU`).
- **Pre-Calculated FP16 Reference Match:** `0` element failures (`4,096` / `1,048,576` / `2,097,152` / `4,194,304` elements `PASSED` across Baseline and `PIM-ACT`).
- **Optype Mismatch Safety (`[B4-HIST]`):** `0` mismatch events across all `16` executed test invocations.

---

## 2. Ramulator System-Level Reproduction (`SPEC CPU2006` & `SPEC CPU2026`)

Metrics below are extracted directly from the rebuilt 6-policy simulation runs ([`ramulator/evaluate_policies.py`](../ramulator/evaluate_policies.py)).

- **Primary Configuration (see [`docs/lpddr5_and_simulation_specs.md`](./lpddr5_and_simulation_specs.md)):**
  - `16` OOO cores, **`3:4` CPU:DRAM clock ratio (`2.40 GHz` CPU / `3.20 GHz` WCK, `tCK_sim = 0.3125 ns`, `CK = 800 MHz`)** primary (`1:1` `3.20 GHz` kept as secondary sensitivity in §2.6), `200K` warmup (forced host-only `FR-FCFS` so every policy exits warmup identically) + `2M` instruction limit (`early_exit = on`), `64`-entry `readq`/`writeq` (`50%` PIM cap default vs `100%` sensitivity in §2.5; `2`-entry `pim_q` for `BLC`).
  - `4` channels × `2` ranks × `16` banks/rank (`4 BG × 4 B`), `LPDDR5_8Gb_x16 @ LPDDR5_6400` (`8,589,934,592` B = `8.00 GiB`, `51.2 GB/s` peak system BW), `RoBaRaCoCh` with `addr_map_fix = on`.
  - Periodic PIM job release `pim_streaming = on`, `pim_duty_cycle = 0.83`, `pim_scope = channel` (`65,536` reqs/ch/job = `8 MiB` per job), dynamic QoS target = **`2.15 × PIM-Only` = `1,505,219` ticks** (`0.4704 ms`), `PIM-Only` reference = **`700,102` ticks** (`0.2188 ms`, `PIMLat = 127.41 ns`, `Active PIM BW = 38.34 GB/s`, `PIM_ACT = 4,096`, `PIMRowPREA = 3,892`, `Refresh PREA = 200`, `RD = 262,144`, `PREA_Stall_Cycles = 339,052`).

> **Metric Conventions (`Items 10–13`):** Steady-state (`jobs >= 1`) mean completion over target (**`Stdy/Tgt`**) is the primary QoS indicator; **`ExecLat`** (`PIM_Exec_Lat_ns`) is reported for cross-policy DRAM service latency (free of shared/dedicated queue inflation); **`ACT/HLine`** (`ACT / HostLines_64B`) and **`WstACT/Sw`** (`extra Host ACTs / Mode PREA`) replace negative host row-hit percentages (`HLineHit%` retained in CSV); **`ChPIMStd`** (`Ch_PIM_Comp_StdDev_Ticks`) measures Fig. 9-style cross-channel steady-state skew; **`MeanH_T` / `MeanP_T`** verify enforced turn lengths.

### 2.1 SPEC CPU2006 Primary (`2.40 GHz`, `16`-Core Mix, `2.15x` Target)

Source: [`ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv) (`[PARITY-PASS] E-BLC (all flags off) == AT-BLC` verified on Mix 0: `cpu_cyc=10,653,097`, `dram_cyc=14,204,129`, `ipc=10.1340`).

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | WstCore | Host BW (`WinHostBW`, GB/s) | HostLat (ns) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (GB/s) | ExecLat (ns) | Mode PREAs (`PREA/Job`) | `MeanH_T / MeanP_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`) | `Max/Tgt` (`Miss`) | `PerJobXtra` (DRAM) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `16.6496` | `0.00%` | `1.0000x` (`1.0000x`) | `0.00%` | `30.81` (`—`) | `114.39` | `0.880` (`0.00`) | `—` | `—` | `0` (`—`) | `—` | `—` | `—` | `—` | `0` |
| **`FR-FCFS` (`50%` Cap)** | `9.9372` | `40.32%` | `0.5262x` (`0.5117x`) | `59.09%` | `15.01` (`14.23`) | `187.11` | `0.996` (`1.12`) | `15.14` | `23.92` | `113,245` (`15,192.3`) | `—` | `29,372.7` | `1,773,460` (`1.178x`) | `1.251x` (`True`) | `978,507` |
| **`Batch` (`PAR-BS, 50%`)** | `7.9788` | `52.08%` | `0.4192x` (`0.4034x`) | `68.67%` | `12.07` (`11.09`) | `265.03` | `0.994` (`0.81`) | `15.82` | `22.74` | `161,894` (`16,391.8`) | `—` | `28,932.4` | `1,696,349` (`1.127x`) | `1.221x` (`True`) | `1,160,948` |
| **`ST-BLC` (`N=64, P=64`)** | `10.4255` | `37.38%` | `0.5602x` (`0.5482x`) | `55.19%` | `16.31` (`15.30`) | `226.53` | `0.963` (`1.01`) | `15.81` | `21.41` | `90,645` (`11,776.1`) | `62.1 / 64.0` | `4,260.3` | `1,697,931` (`1.128x`) | `1.136x` (`True`) | `905,834` |
| **`AT-BLC` (Adaptive)** | `10.1340` | `39.13%` | `0.5455x` (`0.5341x`) | `54.86%` | `15.81` (`11.13`) | `219.41` | **`0.932`** (**`0.63`**) | **`19.84`** | **`21.40`** | **`90,597`** (**`11,461.6`**) | `37.5 / 64.0` | **`1,487.9`** | **`1,352,967`** (**`0.899x`**) | `0.911x` (**`False`**) | `911,024` |
| **`E-BLC` (Exploratory†)** | `10.0876` | `39.41%` | `0.5464x` (`0.5361x`) | **`54.72%`** | `15.87` (`11.37`) | `222.58` | `0.935` (`0.66`) | `19.76` | `21.40` | `91,952` (`11,579.4`) | `38.0 / 64.0` | `2,128.1` | `1,358,468` (`0.903x`) | `0.911x` (**`False`**) | **`903,441`** |

*(†Exploratory `E-BLC` has only `eblc_lending=on`, with `quota_lends=5,792`, `lent_granted_bursts=13,875`, `lent_consumed_bursts=12,194`, `blp_bypasses=0`; all `eblc_*` flags default `off` in `LPDDR5-PIM.cfg`.)*

### 2.2 `SPEC CPU2026` Primary (`2.40 GHz`, `26` Traces / `2 × 16`-Core Mixes, `2.15x` Target)

Source: [`ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv) (`[PARITY-PASS] E-BLC (all flags off) == AT-BLC` verified on Mix 0: `cpu_cyc=9,248,447`, `dram_cyc=12,331,262`, `ipc=37.2812`).

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | WstCore | Host BW (`WinHostBW`, GB/s) | HostLat (ns) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (GB/s) | ExecLat (ns) | Mode PREAs (`PREA/Job`) | `MeanH_T / MeanP_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`) | `Max/Tgt` (`Miss`) | `PerJobXtra` (DRAM) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `44.7104` | `0.00%` | `1.0000x` (`1.0000x`) | `0.00%` | `34.68` (`—`) | `76.09` | `0.136` (`0.00`) | `—` | `—` | `0` (`—`) | `—` | `—` | `—` | `—` | `0` |
| **`FR-FCFS` (`50%` Cap)** | `38.1222` | `14.77%` | `0.7907x` (`0.7462x`) | `57.40%` | `16.01` (`9.80`) | `141.48` | `0.259` (`1.17`) | `20.54` | `22.82` | `91,492` (`15,230.7`) | `—` | `19,433.7` | `1,315,746` (`0.874x`) | `1.040x` (`1/2`) | `1,014,810` |
| **`Batch` (`PAR-BS, 50%`)** | `36.7712` | `17.86%` | `0.7573x` (`0.7114x`) | `58.28%` | `15.67` (`10.17`) | `163.56` | `0.244` (`0.99`) | `20.00` | `22.25` | `94,692` (`15,644.2`) | `—` | `18,188.3` | `1,348,142` (`0.896x`) | `1.031x` (`1/2`) | `1,040,515` |
| **`ST-BLC` (`N=64, P=64`)** | `39.5025` | `11.68%` | `0.8295x` (`0.7941x`) | **`54.55%`** | `17.20` (`14.71`) | `149.92` | `0.253` (`1.50`) | `16.71` | `21.45` | `67,385` (`11,574.8`) | `54.5 / 64.0` | **`1,681.1`** | `1,608,112` (`1.068x`) | `1.188x` (`2/2`) | `960,654` |
| **`AT-BLC` (Adaptive)** | **`39.7582`** | **`11.08%`** | **`0.8348x`** (**`0.7975x`**) | `55.05%` | `16.97` (`10.81`) | `143.83` | `0.245` (`1.39`) | **`20.56`** | **`21.40`** | **`67,255`** (**`11,261.4`**) | `36.2 / 64.0` | `2,040.6` | **`1,307,414`** (**`0.869x`**) | **`0.908x` (`0/2`)** | `955,675` |
| **`E-BLC` (Exploratory†)** | `39.6728` | `11.27%` | `0.8322x` (`0.7949x`) | `55.04%` | `16.97` (`10.82`) | `143.53` | `0.245` (`1.40`) | `20.49` | `21.41` | `67,435` (`11,287.9`) | `36.4 / 64.0` | `2,553.2` | `1,311,715` (`0.871x`) | `0.911x` (`0/2`) | **`954,447`** |

*(†Exploratory `E-BLC`: `quota_lends=8,210`, `lent_granted_bursts=42,876`, `lent_consumed_bursts=6,710`, `blp_bypasses=0`.)*

### 2.3 `SPEC CPU2006` Lighter QoS Regime (`2.40 GHz`, `3.0x` Target = `2,100,306` ticks)

Source: [`ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv). Matches the `GPT-3 XL`-like lighter regime where `ST-BLC` (`0.808x`) satisfies QoS alongside `AT-BLC` (`0.909x`, `MeanH_T = 73.1` bursts `> 64`).

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`, GB/s) | `ACT/HLine` | Mode PREAs (`PREA/Job`) | `MeanH_T` | `SteadyMn` (`Stdy/Tgt`) | Max / Tgt (`Miss`) | `PerJobXtra` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FR-FCFS` (`50%` Cap)** | `11.0232` | `33.79%` | `0.6250x` (`0.6205x`) | `18.58` (`13.48`) | `0.954` | `69,323` (`15,261.0`) | `—` | `1,858,294` (`0.885x`) | `0.973x` (`False`) | `996,921` |
| **`Batch` (`PAR-BS, 50%`)** | `9.2645` | `44.36%` | `0.5095x` (`0.4988x`) | `15.46` (`10.68`) | `0.942` | `86,927` (`15,998.5`) | `—` | `1,651,295` (`0.786x`) | `0.867x` (`False`) | `1,364,947` |
| **`ST-BLC` (`N=64, P=64`)** | **`11.4548`** | **`31.20%`** | **`0.6562x`** (**`0.6529x`**) | `20.09` (`15.23`) | **`0.929`** | **`52,859`** (`11,766.2`) | `61.9` | **`1,697,457`** (`0.808x`) | `0.816x` (`False`) | **`902,384`** |
| **`AT-BLC` (Adaptive)** | `11.3256` | `31.98%` | `0.6389x` (`0.6332x`) | `19.24` (`15.77`) | `0.937` | `54,562` (`11,688.3`) | `73.1` | `1,909,935` (`0.909x`) | `0.915x` (`False`) | `960,472` |
| **`E-BLC` (Exploratory†)** | `11.4398` | `31.29%` | `0.6478x` (`0.6429x`) | `19.67` (`16.23`) | `0.937` | `53,766` (`11,754.0`) | `74.3` | `1,902,835` (`0.906x`) | `0.909x` (`False`) | `939,598` |

### 2.4 Host-Intensity Tier Mixes (`SPEC CPU2006 Low / Medium / High`, `2.40 GHz`, `2.15x`)

Source: [`intensity_low`](../ramulator/results/spec2006/intensity_low/compass_evaluation_metrics.csv), [`intensity_medium`](../ramulator/results/spec2006/intensity_medium/compass_evaluation_metrics.csv), [`intensity_high`](../ramulator/results/spec2006/intensity_high/compass_evaluation_metrics.csv) (grouped from [`experiment/trace_classification_spec2006.csv`](../experiment/trace_classification_spec2006.csv)).

| Tier (`Baseline` IPC / Host BW) | Policy | Host IPC | Slowdown | Wt Spd | `WstACT/Sw` | `Stdy/Tgt` (`Max/Tgt`) | `Miss` | `PerJobXtra` (DRAM) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **LOW** (`44.8857` / `14.37 GB/s`) | `FR-FCFS` / `Batch` | `31.6265` / `30.9106` | `29.54%` / `31.13%` | `0.6999x` / `0.6840x` | `0.89` / `0.47` | `0.654x` / `0.641x` | `False` / `False` | `578,840` / `636,492` |
| *hmmer, bzip2, gromacs, h264ref, sjeng* | `ST-BLC` / **`AT-BLC`** | `33.1739` / **`33.1194`** | `26.09%` / **`26.21%`** | `0.7343x` / **`0.7333x`** | `0.37` / **`0.35`** | `0.602x` / **`0.604x`** | `False` / **`False`** | `531,796` / **`531,780`** |
| **MEDIUM** (`10.3405` / `32.47 GB/s`) | `FR-FCFS` / `Batch` | `4.7695` / `3.3524` | `53.88%` / `67.58%` | `0.4616x` / `0.3322x` | `3.53` / `2.98` | `1.194x` / `1.161x` | `True` / `True` | `1,091,246` / `1,292,633` |
| *soplex, leslie3d, cactusadm, xalancbmk, gemsfdtd* | `ST-BLC` / **`AT-BLC`** | `5.5878` / **`5.4586`** | `45.96%` / **`47.21%`** | `0.5357x` / **`0.5252x`** | `3.13` / **`2.59`** | `1.079x` / **`0.907x`** | `True` / **`False`** | `849,335` / **`838,469`** |
| **HIGH** (`5.7508` / `38.02 GB/s`) | `FR-FCFS` / `Batch` | `2.8184` / `2.1062` | `50.99%` / `63.37%` | `0.4909x` / `0.3652x` | `11.09` / `5.69` | `1.322x` / `1.168x` | `True` / `True` | `1,045,216` / `1,293,508` |
| *milc, lbm, zeusmp, mcf, omnetpp, libquantum* | `ST-BLC` / **`AT-BLC`** | `2.9465` / **`3.0344`** | `48.76%` / **`47.23%`** | `0.5145x` / **`0.5299x`** | `3.38` / **`2.04`** | `1.001x` / **`0.905x`** | `True` / **`False`** | `874,807` / **`836,737`** |

### 2.5 Sensitivity: `50%` vs `100%` Shared Queue, `d × λ` Grid, and `3.20 GHz (1:1)`

- **Shared-Queue `50%` vs `100%` PIM Cap ([`sharedq_100pct`](../ramulator/results/spec2006/sharedq_100pct/compass_evaluation_metrics.csv), `2.4 GHz`):** Removing the `50%` host reservation (`pim_readq_cap = 1.00`) lets `PIM_READ` flood all 64 `readq` entries: `FR-FCFS (100%)` slashes `ModePRA` to `193` and finishes PIM in `0.466x` target (`701,805` ticks), **at the cost of starving active host bandwidth to `0.04 GB/s` (`WinHostBW`) and raising host slowdown from `40.32%` (`50%`) to `46.16%` (`100%`)** (`Batch`: `52.08% -> 53.60%`, `WinHostBW = 0.02 GB/s`), confirming why both ComPASS-style starvation (`100%`) and bounded fair admission (`50%`) trail `AT-BLC` (`39.13%`, `0` misses).
- **`AT-BLC` `d × λ` Grid ([`grid_dl/parameter_sweep_dl_grid.csv`](../ramulator/results/spec2006/grid_dl/parameter_sweep_dl_grid.csv), `2.4 GHz`):** Across `d ∈ {4, 8, 16}` × `λ ∈ {0.001, 0.01, 0.05}`, `λ = 0.05` leaves less deadline headroom (`Max/T = 0.940x–0.943x`), `λ = 0.001` (`0.1%`, §7.4) tracks tightly at `10.02–10.07` IPC, and **`d = 8, λ = 0.01`** (§6) hits `10.1340` IPC with `Stdy/T = 0.8989x` and `Max/T = 0.9107x` (`0` misses).
- **Secondary `3.20 GHz (1:1)` Sensitivity & Regression ([`sensitivity_3.2ghz`](../ramulator/results/spec2006/sensitivity_3.2ghz/compass_evaluation_metrics.csv)):** At `1:1` (`--cpu-tick 1 --mem-tick 1`), `Baseline`, `FR-FCFS (50%)`, `Batch (50%)`, and `ST-BLC` match prior committed `1:1` runs with **`0` diffs across `1,666` shared stats** (`Host_Slowdown`: `FR-FCFS 41.31%`, `Batch 54.12%`, `ST-BLC 37.65%`); `AT-BLC` improves from `41.10%` to `40.63%` slowdown (`Stdy/Tgt = 0.902x`) from issued `W_cur` + job-release `last_epoch_delta = 0.0` resets. At primary `2.40 GHz (3:4)`, `SPEC2006` slowdowns drop consistently (`FR-FCFS 41.31% -> 40.32%`, `AT-BLC 40.63% -> 39.13%`, `SPEC2026 AT-BLC 13.46% -> 11.08%`).

---

## 3. Command Accounting Across Policies

### 3.1 `PIMSimulator` Command Counts (Whole-Run and Compute-Region Scopes)

Extracted from [`PIMSimulator/results/step3_matrix/final.txt`](../PIMSimulator/results/step3_matrix/final.txt) (`[CMD-COUNTS]` and `[PHASE-CMDS]`). `#PRE` includes per-bank precharges plus `#PMPRE` rank-wide precharges; `ADD`, `MUL`, and `ReLU` have identical counts under `AAO=0` and `AAO=1`.

| Kernel | Protocol (`Mode`) | `#ACT` (Region / Total) | `#PIM_ACT` (Reg / Tot) | `#PRE` Total (`#PMPRE` Reg / Readback) | `#RD` (Region / Total) | `#WR` (Region / Total) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`GEMV`** | Legacy Baseline | `9,152` / `42,944` | `0` / `0` | `42,944` (`0` / `0`) | `133,120` / `137,216` | `17,536` / `1,066,048` |
| | `PIM-ACT` (`AAO=0`) | `0` / `33,984` | `6,400` / `6,400` | `40,384` (`6,336` / `64`) | `131,072` / `135,168` | `16,896` / `1,065,472` |
| | `PIM-ACT+AAO` (`AAO=1`) | `0` / `33,984` | `6,464` / `6,464` | `40,448` (`6,400` / `64`) | `131,072` / `135,168` | `16,896` / `1,065,472` |
| **`ADD`** | Legacy Baseline | `5,888` / `34,304` | `0` / `0` | `34,304` (`0` / `0`) | `18,432` / `83,968` | `8,768` / `139,840` |
| | `PIM-ACT` (`AAO=0/1`) | `0` / `28,608` | `3,136` / `3,136` | `31,744` (`3,072` / `64`) | `16,384` / `81,920` | `8,192` / `139,264` |
| **`MUL`** | Legacy Baseline | `9,088` / `67,264` | `0` / `0` | `67,264` (`0` / `0`) | `34,816` / `165,888` | `16,960` / `279,104` |
| | `PIM-ACT` (`AAO=0/1`) | `0` / `58,368` | `6,208` / `6,208` | `64,576` (`6,144` / `64`) | `32,768` / `163,840` | `16,384` / `278,528` |
| **`ReLU`** | Legacy Baseline | `11,136` / `74,432` | `0` / `0` | `74,432` (`0` / `0`) | `34,816` / `296,960` | `33,344` / `295,488` |
| | `PIM-ACT` (`AAO=0/1`) | `0` / `64,384` | `8,256` / `8,256` | `72,640` (`8,192` / `64`) | `32,768` / `294,912` | `32,768` / `294,912` |

### 3.2 `Ramulator` Exact DRAM Command Accounting (`2.40 GHz` Primary, `SPEC2006` + `SPEC2026`)

> **Exact Issue-Stage Accounting (`#10`):** Every DRAM command issued in `Controller::issue_cmd()` is counted per channel across `ACT`, `PIM-ACT`, `PRE`, `Mode PREA` (Host<->PIM transitions), `PIM-Row PREA` (64-col PIM row switches), `Refresh PREA`, `RD`, `WR`, and `PREA_Stall_Cycles` (cycles where a ready request is blocked solely by `PREA` turnaround).

#### A. `SPEC CPU2006` Primary (`2.40 GHz`, Aggregate Across Channels `0..3`)

| Policy | `ACT` | `PIM-ACT` | `PRE` | `Mode PREA` | `PIM-Row PREA` | `Ref PREA` | `RD` | `WR` | `PREA Stall Cycles` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`PIM-Only`** | `0` | `4,096` | `0` | `0` | `3,892` | `200` | `262,144` | `0` | `339,052` |
| **`Baseline`** | `915,652` | `0` | `849,619` | `0` | `0` | `4,432` | `1,564,635` | `516,347` | `0` |
| **`FR-FCFS` (`50%`)** | `1,090,281` | `36,777` | `509,744` | `113,245` | `11,194` | `5,958` | `3,777,690` | `557,832` | `9,076,051` |
| **`Batch` (`50%`)** | `1,145,702` | `66,157` | `457,831` | `161,894` | `16,504` | `7,991` | `4,564,434` | `593,674` | `12,918,751` |
| **`ST-BLC`** | `1,065,221` | `31,549` | `456,705` | `90,645` | `58` | `6,769` | `3,665,388` | `566,383` | `7,914,446` |
| **`AT-BLC`** | `1,022,367` | `32,768` | `560,294` | `90,597` | `1,096` | `6,923` | `3,731,698` | `558,638` | `7,884,589` |
| **`E-BLC` (Expl.)** | `1,024,487` | `32,768` | `547,418` | `91,952` | `683` | `6,903` | `3,730,102` | `558,364` | `7,958,823` |

#### B. `SPEC CPU2026` Primary (`2.40 GHz`, 2-Mix Avg Across Channels `0..3`)

| Policy | `ACT` | `PIM-ACT` | `PRE` | `Mode PREA` | `PIM-Row PREA` | `Ref PREA` | `RD` | `WR` | `PREA Stall Cycles` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `107,920` | `0` | `78,046` | `0` | `0` | `2,940` | `1,148,580` | `421,037` | `0` |
| **`FR-FCFS` (`50%`)** | `230,244` | `28,060` | `60,163` | `91,492` | `6,048` | `4,630` | `2,942,700` | `444,157` | `6,933,936` |
| **`Batch` (`50%`)** | `216,006` | `36,103` | `56,197` | `94,692` | `6,020` | `4,797` | `2,946,086` | `445,956` | `6,891,942` |
| **`ST-BLC`** | `223,442` | `23,820` | `77,942` | `67,385` | `120` | `4,686` | `2,808,572` | `444,361` | `5,867,060` |
| **`AT-BLC`** | `216,068` | `24,576` | `80,363` | `67,255` | `494` | `4,825` | `2,860,258` | `439,840` | `5,815,564` |
| **`E-BLC` (Expl.)** | `216,484` | `24,576` | `80,061` | `67,435` | `484` | `4,836` | `2,859,361` | `439,579` | `5,806,882` |

---

## 4. Per-Channel Behavior (`Ch 0` – `Ch 3`) & Interleaving Verification

All host and PIM traffic is balanced across channels (~`25.0%` per channel) under `RoBaRaCoCh` with `addr_map_fix = on`. See [`ramulator/results/spec2006/target2.15/per_channel_breakdown.csv`](../ramulator/results/spec2006/target2.15/per_channel_breakdown.csv) and [`ramulator/results/spec2026/target2.15/per_channel_breakdown.csv`](../ramulator/results/spec2026/target2.15/per_channel_breakdown.csv) for exact per-channel row-by-row counters (`Host_Requests`, `PIM_Requests`, `ACT_Count`, `PIM_ACT_Count`, `PREA_Count`, `Host_BW_GBps`, `Win_Host_BW_GBps`, `PIM_BW_GBps`, `Host_Lat_ns`, `PIM_Lat_ns`, `Host_Line_Hit_Rate_Pct`, `Host_Burst_Hit_Rate_Pct`, `PIM_Hit_Rate_Pct`). Across all `SPEC2006` and `SPEC2026` runs, every channel receives `24.8%–25.3%` of host traffic and identical per-job PIM traffic (`524,288` reqs/ch in `SPEC2006` `AT-BLC`, `393,216` mix-avg reqs/ch in `SPEC2026` `AT-BLC`), with `AT-BLC` keeping cross-channel steady-state completion std dev `ChPIMStd` to **`1,487.9` ticks** on `SPEC2006` (`19.8×` lower than `FR-FCFS`'s `29,372.7` ticks).

---

## 5. Explanations for Mismatches vs. ComPASS (MICRO 2025)

Every discrepancy against the published ComPASS paper (`Yu et al., MICRO '25`) is mapped to one or more of the five required root-cause categories: **Workload**, **Timing Assumption**, **Mapping**, **Simulator Implementation**, and **Architectural Difference**.

### 5.1 Part A Mismatches (`PIMSimulator`, HBM-PIM)

| Observed Mismatch | Primary Root Cause(s) | Quantitative Mechanism & Evidence |
| :--- | :--- | :--- |
| **Whole-run speedups (`+0.45%`–`+1.67%`) far below paper Fig. 7 (`+2.54%`–`+11.53%`)** | **Simulator Implementation** (Measurement Scope) | The test harness includes unaccelerated host data preload and readback (`GEMV` preload = `44,283 / 57,923` = `76.5%` of total cycles; `ADD/MUL/ReLU` compute region = `30.5%–34.4%`). Measured over the PIM compute region alone, `GEMV` w/o AAO (`+3.25%` region, `+2.92%` re-anchored) matches the paper's `+2.54%` within `0.4–0.7 pp`. |
| **`GEMV` with AAO (`+6.32%` region vs. `+9.65%` paper target)** | **Timing Assumption** (`#5`) | ComPASS §4.5 & §4.7 omit concrete SPD cycle numbers for register-only ops. Default factors (`0.5/0.6/0.6/0.5`) save `378` cycles across `2,048` `[AAO-HIST]` `optype=32` triggers; sweeping factors `[1.0..0.0]` spans `+3.19%..+11.75%` (`+10.83%` at `α=0.40`), proving the `+3.33 pp` shortfall lies inside the assumed AAO timing envelope. |
| **`ADD` (`+7.16%`) and `MUL` (`+2.36%`) below paper (`+9.68%` / `+11.38%`), and `0 pp` AAO benefit** | **Architectural Difference** & **Simulator Implementation** | `[AAO-HIST]` confirms `0` register-only ops in `ADD`/`MUL`/`ReLU`: elementwise ops access DRAM arrays directly (`OP_*_GRF_A*`). In addition, `PIM-ACT` pays a `33–37` cycle post-preload all-bank turnaround penalty (`last_preload_wr` -> first `PIM_ACT`) plus rank-wide bank synchronization overhead (`131`–`206` cycles above mode-switch removal). |
| **`ReLU` regression (`−2.75%` region / `−2.63%` whole-run vs. `+4.51% / +4.65%`)** | **Architectural Difference** & **Simulator Implementation** | `ReLU` opens `25.9%` *fewer* rows in the compute region (`8,256` vs. `11,136`), yet loses `217` region cycles (rank-wide `PIM_ACT` serializes execution across banks where HBM-PIM hardware pipelines even/odd bank pairs) and loses **`428` readback cycles** (`63%` of total slowdown) from **`+896` `#ACT` / `#PRE`** (`14` extra row cycles/ch) at open-row readback boundaries (`#PMPRE = 64` proves only one mode-clearing PREA per channel). |

### 5.2 Part B Mismatches (`Ramulator`, LPDDR5-PIM, `2.40 GHz` Primary)

| Observed Mismatch | Primary Root Cause(s) | Quantitative Mechanism & Evidence |
| :--- | :--- | :--- |
| **`TCM` missing** | **Simulator Implementation** | Our fork implements `Baseline`, `FR-FCFS`, `Batch` (`PAR-BS`), `ST-BLC`, `AT-BLC`, and `E-BLC`. Thread Cluster Memory (`TCM`) is unimplemented. |
| **Absolute Host Slowdown, `Host BW`, and `PIM_Completion` differ from ComPASS Fig. 8 (`7.76×`–`10.75×` PIM gains vs. `non-PIM`, `50 ms` token budget)** | **Workload**, **Mapping**, & **Bus Abstraction** | ComPASS evaluates `SPEC CPU2017` + `GAPBS` with `GPT-3 6.7B` channel-wide `PIM-ACT` (`nRCD+1`, no DQ occupancy during MACs). Ramulator models JEDEC `LPDDR5-6400` (`RD` occupies DQ for `nBL = 8`) plus channel-wide `pim_scope = channel`, §5.1 row-boundary `PREA`, and `+4`-tick `PIM-ACT` (`700,102`-tick `PIM-Only` at `3:4`), periodic `pim_duty_cycle = 0.83` (`65,536` reqs/ch/job), and dynamic `2.15 × PIM-Only = 1,505,219`-tick QoS target (`0.4704 ms`). |
| **`AT-BLC` outperforms `FR-FCFS` (`50%` & `100%`) and `Batch` on both Host Slowdown and PIM QoS** | **Workload** & **Scheduler Mechanics** | At `2.40 GHz (3:4)` under uniform `pim_scope = channel` and symmetric `32 B` burst quotas, `FR-FCFS (50%)` (`40.32%` slowdown, `Stdy/Tgt = 1.178x`, `Miss=True`), `FR-FCFS (100%)` (`46.16%`, `WinHostBW = 0.04 GB/s`), and `Batch (50%)` (`52.08%`, `1.127x`, `Miss=True`) all suffer either deadline misses or host starvation on `SPEC2006`. **`AT-BLC`** meets QoS (`0.899x` steady, `0` misses) with lower slowdown (`39.13%`), lower `WstACT/Sw` (`0.63` vs `1.12`), and `19.8×` lower channel skew (`ChPIMStd = 1,488` vs `29,373`). On `SPEC2026`, `AT-BLC` (`11.08%` slowdown, `0/2` misses) beats `FR-FCFS` (`14.77%`, `1/2`), `Batch` (`17.86%`, `1/2`), and `ST-BLC` (`11.68%`, `2/2`). |
| **`ST-BLC` shows slightly lower whole-run host slowdown (`37.38%`) than `AT-BLC` (`39.13%`) on `SPEC2006 (2.15x)` (vs. ComPASS reporting `AT-BLC` beating `ST-BLC`)** | **Scheduler Mechanics** & **Workload** | `ST-BLC` fixes `N = P = 64` (1:1 burst quota), starving active PIM bandwidth on memory-intensive `SPEC2006` (`15.81` vs `19.84 GB/s`) and **failing QoS (`Stdy/Tgt = 1.128x`, `Max/Tgt = 1.136x`)**. `AT-BLC` lowers mean host bursts per turn (`MeanH_T = 37.5`) to pace to ComPASS's `0.90T` safety target (`0.899x`, `0` misses). Under `SPEC2006 HIGH` intensity (`47.23%` vs `48.76%`), `SPEC2026` (`11.08%` vs `11.68%`), and `SPEC2006 3.0x` (`0.909x` vs `0.808x`), `AT-BLC` behaves cleanly as expected (`2.15×` represents `GPT-3 6.7B`-like tight QoS where `ST-BLC` fails; `3.0×` represents `GPT-3 XL`-like headroom where `ST-BLC` passes). |
| **Per-job extra DRAM cycles (`~911K` on `SPEC2006`; `~956K` on `SPEC2026`) exceed `PIM-Only` (`700,102` ticks) at `P = 64`, while `LOW` intensity (`~532K`) beats the serial bound** | **Architectural Difference** & **Mode-Switch `PREA` Overhead** | Strict channel-wide `Command::PREA` at `P = 64` turns incurs `90.6K` (`SPEC2006`) and `67.3K` (`SPEC2026`) Mode `PREA`s (`5.8M–7.9M` `PREA_Stall_Cycles`), whereas `LOW` intensity runs beat the serial bound (`PerJobXtra = 531,780 < 700,102`), directly motivating Section 4 rank/BG isolation and `PREA` lookahead. |
