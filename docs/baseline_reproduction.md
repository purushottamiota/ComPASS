# ComPASS Baseline & Modeling Report (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC`)

This document captures the verified ComPASS Evaluation Baseline & Modeling Refinements across **the evaluated configurations (`Baseline`, `FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, plus gated `E-BLC`)**, incorporating all correctness, protocol, scheduler, accounting, and periodic PIM release refinements documented in [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md) inside [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp), [`LPDDR5.h`](../ramulator/src/LPDDR5.h), [`Request.h`](../ramulator/src/Request.h), [`Memory.h`](../ramulator/src/Memory.h), [`Config.h`](../ramulator/src/Config.h), [`Main.cpp`](../ramulator/src/Main.cpp), [`Controller.h`](../ramulator/src/Controller.h), and [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg):
- **Primary `3:4` Clock Configuration (`2.40 GHz` CPU / `3.20 GHz` WCK) + `1:1` (`3.20 GHz`) Sensitivity:** Set `cpu_tick = 3`, `mem_tick = 4` (`2.40 GHz` CPU, matching ComPASS) as the primary baseline while retaining `1:1` (`3.20 GHz`) in [`results/spec2006/sensitivity_3.2ghz/`](../ramulator/results/spec2006/sensitivity_3.2ghz/). Fixed `PerJob_Extra_Cyc` and `Beats_Serial_Bound` to subtract `dram_cycles` so per-job overhead stays strictly in DRAM ticks (`0.3125 ns`).
- **Simulator & Accounting Refinements:** Per-`Trace` writeback state; `LPDDR5_8Gb_x16` `8.00 GiB` geometry; synchronized `64 B` split reads; uniform ComPASS §4.1/§5.1 row-boundary `PREA` + `+4`-tick `PIM-ACT` + channel-wide `pim_scope = channel` across all policies; per-channel turn-length counters + 6-bin histograms (`MeanH_T`, `MeanP_T`); `AT-BLC` `W_cur` switched to issued requests (`pim_job_work_issued`) with per-job `last_epoch_delta = 0.0` resets; steady-state (`j >= 1`) `Stdy/Tgt`, `ExecLat`, `Harmonic_Speedup`, `Worst_Core_Slowdown_Pct`, `Ch_PIM_Comp_StdDev_Ticks`, `ACTs_Per_Host_Line`, `Wasted_ACTs_Per_Switch`, and `per_core_time_to_limit.csv` replacing capped-instruction window heuristics.
- **Unified Core & `E-BLC` Gating:** `ST_BLC`, `AT_BLC`, and `E_BLC` share one loop with default-`off` flags (`eblc_lending`, `eblc_blp`, `eblc_qos`, and `eblc_prea_look`), verified **bit-for-bit identical to `AT-BLC`** when all flags are `off` (`[PARITY-PASS]`); `E-BLC` is gated behind `--include-eblc` in `evaluate_policies.py` so default runs evaluate the 5 ComPASS baseline policies.
- **Dynamic QoS Scaling:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py) sets `pim_target_time` dynamically to **`2.15 × PIM-Only` = `1,526,345` ticks** (`0.4770 ms` vs. `709,928`-tick `PIM-Only` at `3:4` under JESD209-5C timings), modeling a tight **`GPT-3 6.7B`-like** regime where static `ST-BLC` fails QoS, paired with a lighter **`3.0 ×` (`GPT-3 XL`-like, `2,129,784` ticks)** regime where `ST-BLC` passes.

> **Anchor Policy Summary (`2.4 GHz`, `3:4`):** **`AT-BLC`** (`N_init = 64 ∈ [16, 128]`, fixed `P = 64` per ComPASS §5.4, `d = 8`, `λ = 0.01`, fixed `0.90T`, `translation = Random` with `srand(0)` -> `0` address overflows) achieves **`100.0%` fixed-schedule QoS compliance (`0` missed or expired jobs)** across **`SPEC2006 3.0x/2.15x/1.75x/1.50x`**, **`SPEC2026 3.0x/2.15x/1.75x`**, and **`LOW [8M]`/`MEDIUM`/`HIGH` host-intensity mixes** (and `95.45%`, `21/22` jobs, at `SPEC2026 1.50x`). On `SPEC2006 (2.15x)`, **`AT-BLC`** (`40.93%` slowdown, `100.0%` QoS) beats `FR-FCFS (100% Cap)` (`45.71%`) and `Batch (100% Cap)` (`50.64%`) at iso-QoS while `FR-FCFS (50% Cap)` (`39.65%`), `Batch (50% Cap)` (`50.31%`), and `ST-BLC` (`38.31%`) all miss `100%` of completed jobs (`0.0%` QoS); on `SPEC2026 (2.15x)`, **`AT-BLC`** (`12.87%` slowdown, `0.906x` steady, `0.916x` worst, `100.0%` QoS) is the sole baseline meeting every job without misses (`FR-FCFS` `75.0%` / `Batch` `83.3%` / `ST-BLC` `30.0%`). For the full correction log, see [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md); for consolidated design decisions, see [`docs/modeling_design_decisions.md`](./modeling_design_decisions.md).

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

> **AAO Activation & Sensitivity Note:** Runtime `[AAO-HIST]` counters show `OP_MOV_HOST_TO_RF` (`optype=32`) fires **`2,048` times** out of `6,464` `PIM_ACT`s in `GEMV` (`0` times in `ADD`, `MUL`, `ReLU`). Under the uniform AAO timing calibration sweep (`α ∈ [1.0, 0.0]`), `GEMV` region speedup spans **`+3.19%` to `+11.75%`**, bracketing the paper's `+9.65%` claim (see [`docs/aao_calibration_and_sensitivity.md`](./aao_calibration_and_sensitivity.md)).

### 1.2 Bitwise Functional & Diagnostic Verification (`A3_*` + Reference Checks)

All checks in [`PIMSimulator/results/step3_matrix/final.txt`](../PIMSimulator/results/step3_matrix/final.txt) exited cleanly (`rc=0`, `[  PASSED  ]`):

- **Bitwise Cross-Protocol Match (`A3_gemv_4kx4k`, `A3_add_1m`, `A3_mul_2m`, `A3_relu_4m`):**
  - Tested under **both** `AAO=1` and `AAO=0`.
  - `[A3-OK]` bitwise-identical (`0` `[A3-FAIL]` mismatches): `4,096` bursts (`GEMV`), `65,536` bursts (`ADD`), `131,072` bursts (`MUL`), `262,144` bursts (`ReLU`).
- **Pre-Calculated FP16 Reference Match:** `0` element failures (`4,096` / `1,048,576` / `2,097,152` / `4,194,304` elements `PASSED` across Baseline and `PIM-ACT`).
- **Optype Mismatch Safety (`[B4-HIST]`):** `0` mismatch events across all `16` executed test invocations.

---

## 2. Ramulator System-Level Reproduction (`SPEC CPU2006` & `SPEC CPU2026`)

Metrics below are extracted directly from the rebuilt 5-policy baseline simulation runs ([`ramulator/evaluate_policies.py`](../ramulator/evaluate_policies.py), with `E-BLC` optionally enabled via `--include-eblc`).

- **Primary Configuration (see [`docs/lpddr5_and_simulation_specs.md`](./lpddr5_and_simulation_specs.md)):**
  - `16` OOO cores, **`3:4` CPU:DRAM clock ratio (`2.40 GHz` CPU / `3.20 GHz` WCK, `tCK_sim = 0.3125 ns`, `CK = 800 MHz`)** primary (`1:1` `3.20 GHz` kept as secondary sensitivity in §2.5), `200K` warmup (forced host-only `FR-FCFS` so every policy exits warmup identically) + `2M` instruction limit (`early_exit = on`), `translation = Random` (`srand(0)` deterministic physical 4 KB pages, `addr_overflow_requests == 0`), `Core::receive` `req.coreid == id` isolation, `64`-entry `readq`/`writeq` (`50%` PIM cap default vs `100%` sensitivity in §2.5; `2`-entry `pim_q` for `BLC`).
  - `4` channels × `2` ranks × `16` banks/rank (`4 BG × 4 B`), `LPDDR5_8Gb_x16 @ LPDDR5_6400` (`8,589,934,592` B = `8.00 GiB`, `51.2 GB/s` peak system BW), `RoBaRaCoCh` with `addr_map_fix = on`.
  - Periodic PIM job release `pim_streaming = on`, `pim_duty_cycle = 0.83`, `pim_scope = channel` (`65,536` reqs/ch/job = `8 MiB` per job), dynamic QoS target = **`2.15 × PIM-Only` = `1,526,345` ticks** (`0.4770 ms`), `PIM-Only` reference = **`709,928` ticks** (`0.2219 ms`, `PIMLat = 132.04 ns`, `Active PIM BW = 37.81 GB/s`, `PIM_ACT = 4,096`, `PIMRowPREA = 3,864`, `Refresh PREA = 228`, `RD = 262,144`, `PREA_Stall_Cycles = 352,752`).

> **Metric Conventions:** Headline QoS uses fixed-schedule (`s0 + j * period`, counting expired unfinished tail jobs `*`) **`Jobs_Meeting_QoS_Pct`** (`QoS%`) and **`Worst_Job_Over_Target`** (`Wrst/Tgt`), paired with **`P95/Tgt`** and steady-state (`jobs >= 1`) mean **`Stdy/Tgt`**; **`ExecLat`** (`PIM_Exec_Lat_ns`) is reported for cross-policy DRAM service latency (free of shared/dedicated queue inflation); **`ACT/HLine`** (`ACT / HostLines_64B`), **`WstACT/Sw`** (`extra Host ACTs / Mode PREA`), and **`Host_Burst_Hit_Rate_Pct`** (`(read_row_hits + write_row_hits) / total_host_accesses`) replace negative host row-hit percentages; **`ChPIMStd`** (`Ch_PIM_Comp_StdDev_Ticks`) measures Fig. 9-style cross-channel steady-state skew; **`MeanH_T` / `MeanP_T`** verify enforced turn lengths (`0` for non-BLC policies). **Structural Bus-Bound Disclosure:** Across baseline benchmarks (`SPEC2006 2.15x/3.0x`, `SPEC2026 2.15x`, `MEDIUM/HIGH`), `Beats_Serial_Bound = False` (`PerJobXtra` `896K–1,271K` DRAM ticks > `PIM-Only` `709,928` ticks; only `LOW` intensity `537K–651K` beats it) is a structural property of the channel-wide, DQ-occupying (`nBL = 8`) PIM baseline (`~56K–90K` Mode PREAs / `5.8M–9.8M` stall cycles), directly motivating rank/BG isolation and `PREA` lookahead in future extensions.

### 2.1 SPEC CPU2006 Primary (`2.40 GHz`, `16`-Core Mix, `2.15x` Target)

Source: [`ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv) (`addr_overflow_requests = 0` across all runs).

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | WstCore | Host BW (`WinHostBW`, GB/s) | HostLat (ns) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (GB/s) | ExecLat (ns) | Mode PREAs (`PREA/Job`) | `MeanH_T / MeanP_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`P95/Tgt`, `QoS%`) | `PerJobXtra` (DRAM) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `16.1233` | `0.00%` | `1.0000x` (`1.0000x`) | `0.00%` | `30.40` (`—`) | `113.59` | `0.924` (`0.00`) | `—` | `—` | `0` (`—`) | `—` | `—` | `—` | `—` | `0` |
| **`FR-FCFS` (`50%` Cap)** | `9.7309` | `39.65%` | `0.5351x` (`0.5215x`) | `56.89%` | `14.91` (`14.29`) | **`184.32`** | `1.019` (`0.95`) | `14.03` | `27.06` | `113,974` (`14,839.1`) | `—` | `60,960.0` | `1,969,476` (`1.290x`) | `1.355x` (`1.344x`, `0.0%`) | `978,368` |
| **`Batch` (`PAR-BS, 50%`)** | `8.0118` | `50.31%` | `0.4363x` (`0.4247x`) | `65.50%` | `12.39` (`11.14`) | `255.13` | `1.002` (`0.59`) | `15.71` | `25.92` | `155,653` (`16,278.5`) | `—` | `36,994.6` | `1,755,105` (`1.150x`) | `1.250x` (`1.220x`, `0.0%`) | `1,137,350` |
| **`ST-BLC` (`N=64, P=64`)** | **`9.9466`** | **`38.31%`** | **`0.5490x`** (**`0.5368x`**) | **`55.36%`** | **`15.66`** (**`14.89`**) | `232.53` | `0.984` (`0.72`) | `15.32` | `24.68` | `93,983` (`11,752.8`) | `62.3 / 64.0` | `4,684.0` | `1,756,370` (`1.151x`) | `1.173x` (`1.166x`, `0.0%`) | `930,593` |
| **`AT-BLC` (Adaptive)** | `9.5241` | `40.93%` | `0.5327x` (`0.5223x`) | `56.57%` | `15.53` (`10.52`) | `218.32` | **`0.957`** (**`0.41`**) | **`19.60`** | **`24.64`** | **`89,745`** (**`11,381.0`**) | `36.0 / 64.0` | **`1,513.8`** | **`1,373,911`** (**`0.900x`**) | **`0.910x`** (**`0.909x`**, **`100.0%`**) | **`923,895`** |

*(Note: Unified `E-BLC` hooks in `Controller.h` default all `eblc_*` flags to `off` — verified bit-for-bit identical to `AT-BLC` via `--eblc-parity-check` on the prior baseline — and are gated behind `--include-eblc` in `evaluate_policies.py`. The regenerated JESD209-5C tables above cover the 5 ComPASS baseline configurations.)*

### 2.2 `SPEC CPU2026` Primary (`2.40 GHz`, `26` Traces / `2 × 16`-Core Mixes, `2.15x` Target)

Source: [`ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv) (`addr_overflow_requests = 0` across both mixes).

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | WstCore | Host BW (`WinHostBW`, GB/s) | HostLat (ns) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (GB/s) | ExecLat (ns) | Mode PREAs (`PREA/Job`) | `MeanH_T / MeanP_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`P95/Tgt`, `QoS%`) | `PerJobXtra` (DRAM) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `45.3503` | `0.00%` | `1.0000x` (`1.0000x`) | `0.00%` | `37.34` (`—`) | `73.93` | `0.136` (`0.00`) | `—` | `—` | `0` (`—`) | `—` | `—` | `—` | `—` | `0` |
| **`FR-FCFS` (`50%` Cap)** | `38.0702` | `16.08%` | `0.7803x` (`0.7333x`) | `60.07%` | `16.34` (`10.18`) | `141.12` | `0.273` (`1.33`) | `19.70` | `26.08` | `87,728` (`15,420.8`) | `—` | `27,454.8` | `1,429,412` (`0.937x`) | `1.048x` (`1.044x`, `75.0%`) | `1,068,213` |
| **`Batch` (`PAR-BS, 50%`)** | `36.3752` | `19.93%` | `0.7397x` (`0.6899x`) | `62.19%` | `15.53` (`9.82`) | `165.38` | `0.259` (**`1.15`**) | **`19.78`** | `25.45` | `91,877` (`15,230.2`) | `—` | `20,902.4` | `1,426,820` (`0.935x`) | `1.062x` (`1.030x`, `83.3%`) | `1,114,728` |
| **`ST-BLC` (`N=64, P=64`)** | `39.2032` | `13.58%` | `0.8136x` (`0.7792x`) | `53.74%` | `18.73` (**`15.32`**) | `141.39` | `0.251` (`1.66`) | `16.71` | `24.73` | `58,902` (`11,669.2`) | `55.1 / 64.0` | **`1,102.5`** | `1,610,092` (`1.055x`) | `1.095x` (`1.089x`, `30.0%`) | `990,334` |
| **`AT-BLC` (Adaptive)** | **`39.5019`** | **`12.87%`** | **`0.8197x`** (**`0.7847x`**) | **`53.55%`** | **`18.82`** (`11.94`) | **`135.21`** | **`0.238`** (`1.53`) | `19.44` | **`24.69`** | **`56,650`** (**`11,397.6`**) | `40.8 / 64.0` | `2,253.9` | **`1,382,226`** (**`0.906x`**) | **`0.916x`** (**`0.913x`**, **`100.0%`**) | **`986,333`** |

*(At `2.15x` on `SPEC2026`, `FR-FCFS` misses `mix0:sched[3,4]; mix1:sched[2]` (`75.0%` QoS), `Batch` misses `mix0:sched[3,4]` (`83.3%`), and `ST-BLC` misses `mix0:sched[1,2,3,4,5]; mix1:sched[1,2]` (`30.0%`), while `AT-BLC` (`100.0%`, `0.916x` worst) meets all completed jobs without misses.)*

#### Per-Core Fairness & Iso-QoS Host Slowdown Summary

- **Per-Core Fairness Callout (`per_core_time_to_limit.csv` / `per_benchmark_ipc.csv`):**
  - `SPEC2006 (2.15x)`: `AT-BLC` improves harmonic speedup (`0.5223x` vs `0.5215x` `FR-FCFS`, `0.4247x` `Batch`) and holds worst-core slowdown at **`56.57%`** (Core 6; followed by Core 7 at `52.54%`, Core 1 at `52.34%`) vs. `56.89%` in `FR-FCFS` and `65.50%` in `Batch`.
  - `SPEC2026 (2.15x)`: `AT-BLC` achieves the lowest average slowdown (`12.87%`), highest harmonic speedup (**`0.7847x`** vs `0.7333x` `FR-FCFS`, `0.6899x` `Batch`), and lowest worst-core slowdown at **`53.55%`** (vs `60.07%` `FR-FCFS`, `62.19%` `Batch`). Across unique `cpu2026-1.0.1` benchmarks (`per_benchmark_ipc.csv`), the top-3 worst-hit benchmarks under `AT-BLC` are `736.ocio_r` (`55.29%` vs `61.33%` `FR-FCFS`), `782.lbm_r` (`51.81%` vs `58.81%`), and `722.palm_r` (`51.52%` vs `58.09%`).
- **Iso-QoS Host Slowdown Comparison (`Jobs_Meeting_QoS_Pct >= 99%`):**
  - On `SPEC2006 (2.15x)`, `FR-FCFS (50%)`, `Batch (50%)`, and `ST-BLC` achieve **`0.0%` QoS** (`0/8`, `0/10`, `0/8` jobs) and fail iso-QoS filtering. Comparing strictly among policies meeting **`100.0%` QoS**, **`AT-BLC`** (**`40.93%`** slowdown, `10.52 GB/s` active `WinHostBW`) beats **`FR-FCFS (100% Cap)`** (`45.71%` slowdown = `+4.78 pp` worse, `0.02 GB/s` `WinHostBW`) and **`Batch (100% Cap)`** (`50.64%` slowdown = `+9.71 pp` worse, `0.02 GB/s` `WinHostBW`).
  - On `SPEC2006` and `SPEC2026` across targets (`3.0x -> 2.15x -> 1.75x -> 1.50x -> 1.25x`, `SPEC2026` sweep in [`ramulator/results/spec2026/qos_target_sweep/`](../ramulator/results/spec2026/qos_target_sweep/README.md) with `PIM-Only = 709,928` verified at every point), deadlines are evaluated against the fixed periodic schedule (`s0 + j * period`, including expired unfinished tail jobs `*`):

| Suite & Target (`PIM_Target_Ticks`, Eff. Duty) | `FR-FCFS` Sys `QoS%` | `Batch` Sys `QoS%` | `ST-BLC` Sys `QoS%` | `AT-BLC` Sys `QoS%` (`Ch QoS%`) | `AT-BLC` `MeanH_T` / `Wrst/Tgt` | `AT-BLC` Host Slowdown @ Iso-QoS |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`SPEC2006 3.00x`** (`2,129,784`, `27.7%`) | `60.00%` (`1.074x`) | `100.00%` (`0.840x`) | **`100.00%`** (`0.824x`) | **`100.00%`** (**`100.00%`**) | `71.0` / `0.914x` | `AT-BLC` (`32.10%`; `ST-BLC` = **`31.37%`**) |
| **`SPEC2006 2.15x`** (`1,526,345`, `38.6%`) | `0.00%` (`1.355x`) | `0.00%` (`1.250x`) | `0.00%` (`1.173x`) | **`100.00%`** (**`100.00%`**) | `36.0` / **`0.910x`** | **`AT-BLC` (`40.93%`)** *(sole `>=99%`)* |
| **`SPEC2006 1.75x`** (`1,242,374`, `47.4%`) | `0.00%` (`3.087x`, `1*`) | `0.00%` (`2.587x`, `1*`) | `0.00%` (`2.931x`, `2*`) | **`100.00%`** (**`100.00%`**) | `20.2` / **`0.910x`** | **`AT-BLC` (`49.77%`)** *(sole `>=99%`)* |
| **`SPEC2006 1.50x`** (`1,064,892`, `55.3%`) | `0.00%` (`5.208x`, `3*`) | `0.00%` (`5.428x`, `4*`) | `0.00%` (`5.026x`, `4*`) | **`100.00%`** (**`100.00%`**) | `15.7` / **`0.994x`** | **`AT-BLC` (`56.68%`)** *(sole `>=99%`)* |
| **`SPEC2006 1.25x`** (`887,410`, `66.4%`) | `0.00%` (`8.178x`, `6*`) | `0.00%` (`9.405x`, `7*`) | `0.00%` (`7.959x`, `6*`) | `0.00%` (`0.00%`) | `15.7` / `1.198x` | **Infeasible @ fixed `P=64, N_min=16`** |
| **`SPEC2026 3.00x`** (`2,129,784`, `27.7%`) | `100.00%` (`0.734x`) | `100.00%` (`0.770x`) | `100.00%` (`0.779x`) | **`100.00%`** (**`100.00%`**) | `61.5` / `0.910x` | **`AT-BLC` (`12.43%`)** *(lowest across all 4 `100%` policies)* |
| **`SPEC2026 2.15x`** (`1,526,345`, `38.6%`) | `75.00%` (`1.048x`) | `83.33%` (`1.062x`) | `30.00%` (`1.095x`) | **`100.00%`** (**`100.00%`**) | `40.8` / **`0.916x`** | **`AT-BLC` (`12.87%`)** *(sole `>=99%`)* |
| **`SPEC2026 1.75x`** (`1,242,374`, `47.4%`) | `15.79%` (`1.259x`) | `15.00%` (`1.236x`) | `6.67%` (`1.974x`, `1*`) | **`100.00%`** (**`100.00%`**) | `22.2` / **`0.919x`** | **`AT-BLC` (`15.95%`)** *(sole `>=99%`)* |
| **`SPEC2026 1.50x`** (`1,064,892`, `55.3%`) | `0.00%` (`3.005x`, `1*`) | `0.00%` (`2.926x`, `2*`) | `0.00%` (`3.495x`, `3*`) | **`95.45%`** (`96.59%`) | `15.8` / `1.013x` | `AT-BLC` (`21.22%`, `mix1:sched[5]` miss) |
| **`SPEC2026 1.25x`** (`887,410`, `66.4%`) | `0.00%` (`6.738x`, `6*`) | `0.00%` (`6.644x`, `7*`) | `0.00%` (`6.122x`, `8*`) | `0.00%` (`0.00%`, `1*`) | `15.8` / `1.268x` | **Infeasible @ fixed `P=64, N_min=16`** |

*(Note: Infeasibility at `1.25x` (`887,410` ticks) is specific to `AT-BLC` under fixed `P = 64` (per ComPASS §5.4) and `N_min = 16`; in the regenerated 2D `(N, P)` sweep, `ST-BLC` at `N=16, P=128` spans two PIM rows per turn and reaches `885,079` worst on `SPEC2006` and `896,726` worst on `SPEC2026`.)*

### 2.3 `SPEC CPU2006` Lighter QoS Regime (`2.40 GHz`, `3.0x` Target = `2,129,784` ticks)

Source: [`ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv). Matches the `GPT-3 XL`-like lighter regime where `ST-BLC` (`0.824x` worst, `100.0%` QoS) satisfies QoS alongside `AT-BLC` (`0.914x` worst, `MeanH_T = 71.0` bursts `> 64`), whereas `FR-FCFS (50%)` still misses `mix0:sched[2,3]` (`1.074x`, `60.0%` QoS). Under periodic token release, spending slack at `3.0x` to pace down toward `0.90T` yields slightly higher slowdown in `AT-BLC` (`32.10%`) than `ST-BLC` (`31.37%`), because early PIM completion already returns `100%` of idle-pause cycles to the host (`slack` is logged in timeline CSVs only, not used in `AT-BLC` control).

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`, GB/s) | `ACT/HLine` | Mode PREAs (`PREA/Job`) | `MeanH_T` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`QoS%`) | `PerJobXtra` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FR-FCFS` (`50%` Cap)** | `10.6774` | `33.78%` | `0.6260x` (`0.6217x`) | `18.40` (`13.11`) | `0.986` | `68,969` (`15,214.6`) | `—` | `2,114,058` (`0.993x`) | `1.074x` (`60.0%`) | `1,001,098` |
| **`Batch` (`PAR-BS, 50%`)** | `9.4287` | `41.52%` | `0.5419x` (`0.5362x`) | `15.82` (`10.51`) | **`0.961`** | `86,764` (`16,098.2`) | `—` | `1,749,121` (`0.821x`) | `0.840x` (`100.0%`) | `1,270,709` |
| **`ST-BLC` (`N=64, P=64`)** | **`11.0660`** | **`31.37%`** | **`0.6507x`** (**`0.6472x`**) | **`19.28`** (`14.80`) | `0.965` | **`56,169`** (`11,749.8`) | `62.1` | **`1,749,410`** (**`0.821x`**) | **`0.824x`** (**`100.0%`**) | **`921,204`** |
| **`AT-BLC` (Adaptive)** | `10.9481` | `32.10%` | `0.6350x` (`0.6296x`) | `18.59` (**`15.14`**) | `0.969` | `58,175` (**`11,668.8`**) | `71.0` | `1,929,490` (`0.906x`) | `0.914x` (`100.0%`) | `990,138` |

### 2.4 Host-Intensity Tier Mixes (`SPEC CPU2006 Low [8M] / Medium / High`, `2.40 GHz`, `2.15x`)

Source: [`intensity_low`](../ramulator/results/spec2006/intensity_low/compass_evaluation_metrics.csv) (`8M` instructions/core = `4` `AT-BLC` PIM jobs), [`intensity_medium`](../ramulator/results/spec2006/intensity_medium/compass_evaluation_metrics.csv), [`intensity_high`](../ramulator/results/spec2006/intensity_high/compass_evaluation_metrics.csv) (grouped from [`experiment/trace_classification_spec2006.csv`](../experiment/trace_classification_spec2006.csv); `translation = Random` eliminates cloned virtual-page aliasing across cores).

| Tier (`Baseline` IPC / Host BW) | Policy | Host IPC | Slowdown | Wt Spd | `WstACT/Sw` | `Stdy/Tgt` (`Wrst/Tgt`) | `QoS%` | `PerJobXtra` (DRAM) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **LOW (`8M`)** (`44.6425` / `14.72 GB/s`) | `FR-FCFS` / `Batch` | `33.3086` / `30.7678` | `25.39%` / `31.08%` | `0.7359x` / `0.6756x` | `0.55` / `0.46` | **`0.840x`** (`0.932x`) / `0.847x` (`0.908x`) | `100.0%` / `100.0%` | `651,381` / `773,221` |
| *hmmer, bzip2, gromacs, h264ref, sjeng* | `ST-BLC` / **`AT-BLC`** | **`34.3506`** / `33.6838` | **`23.05%`** / `24.55%` | **`0.7594x`** / `0.7439x` | `0.81` / `0.57` | `1.150x` (`1.184x`) / `0.903x` (**`0.907x`**) | `33.3%` / **`100.0%`** | **`537,005`** / `589,945` |
| **MEDIUM** (`9.5772` / `30.87 GB/s`) | `FR-FCFS` / `Batch` | **`5.0554`** / `4.0221` | **`47.21%`** / `58.00%` | `0.5221x` / `0.4174x` | `0.82` / `0.38` | `1.273x` (`1.298x`) / `1.151x` (`1.227x`) | `0.0%` / `0.0%` | `940,234` / `1,127,821` |
| *soplex, leslie3d, cactusadm, xalancbmk, gemsfdtd* | `ST-BLC` / **`AT-BLC`** | `5.0435` / `4.9011` | `47.34%` / `48.83%` | **`0.5235x`** / `0.5099x` | `0.61` / **`0.28`** | `1.128x` (`1.148x`, `1*`) / **`0.902x`** (**`0.916x`**) | `0.0%` / **`100.0%`** | **`896,464`** / `905,655` |
| **HIGH** (`5.0609` / `33.84 GB/s`) | `FR-FCFS` / `Batch` | **`2.7024`** / `2.0006` | **`46.60%`** / `60.47%` | **`0.5349x`** / `0.3947x` | `0.87` / `0.32` | `2.080x` (`2.741x`, `2*`) / `1.304x` (`1.374x`) | `0.0%` / `0.0%` | `1,004,476` / `1,247,017` |
| *milc, lbm, zeusmp, mcf, omnetpp, libquantum* | `ST-BLC` / **`AT-BLC`** | `2.5801` / `2.4897` | `49.02%` / `50.81%` | `0.5100x` / `0.4930x` | `0.17` / **`0.00`** | `1.103x` (`1.111x`) / **`0.902x`** (**`0.916x`**) | `0.0%` / **`100.0%`** | **`905,507`** / `908,125` |

### 2.5 Sensitivity: `50%` vs `100%` Shared Queue, `d × λ` Grid, and `3.20 GHz (1:1)`

- **Shared-Queue `50%` vs `100%` PIM Cap ([`sharedq_100pct`](../ramulator/results/spec2006/sharedq_100pct/compass_evaluation_metrics.csv), `2.4 GHz`):** Removing the `50%` host reservation (`pim_readq_cap = 1.00`) lets `PIM_READ` flood all 64 `readq` entries: `FR-FCFS (100%)` finishes PIM in `0.466x` target (`0.469x` worst), **at the cost of starving active host bandwidth to `0.02 GB/s` (`WinHostBW`) and raising host slowdown from `39.65%` (`50%`) to `45.71%` (`100%`)** (`Batch`: `50.31% -> 50.64%` with `WinHostBW = 0.02 GB/s`), confirming why both ComPASS-style starvation (`100%`) and bounded fair admission (`50%`) trail `AT-BLC` (`40.93%`, `0` misses).
- **`AT-BLC` `d × λ` Grid ([`grid_dl/parameter_sweep_dl_grid.csv`](../ramulator/results/spec2006/grid_dl/parameter_sweep_dl_grid.csv), `2.4 GHz`):** Across `d ∈ {4, 8, 16}` × `λ ∈ {0.001, 0.01, 0.05}`, `λ = 0.05` leaves less deadline headroom (`Max/T = 0.935x–0.940x`), `λ = 0.001` (`0.1%`, §7.4) tracks tightly at `9.54–9.64` IPC (`Stdy/T = 0.902x–0.906x`), and **`d = 8, λ = 0.01`** (§6) hits `9.5241` IPC with `Stdy/T = 0.9001x` and `Max/T = 0.9096x` (`0` misses).
- **Secondary `3.20 GHz (1:1)` Sensitivity ([`sensitivity_3.2ghz`](../ramulator/results/spec2006/sensitivity_3.2ghz/compass_evaluation_metrics.csv)):** At `1:1` (`--cpu-tick 1 --mem-tick 1`, deterministic `translation = Random`), `Baseline = 13.1523` IPC (`30.64 GB/s`), `FR-FCFS (50%) = 40.70%` slowdown (`Stdy/Tgt = 1.248x`), `Batch (50%) = 51.41%`, `ST-BLC = 39.75%` (`1.149x`, `Miss=True`), and `AT-BLC = 41.53%` (`Stdy/Tgt = 0.905x`, `0` misses); at primary `2.40 GHz (3:4)`, slowdowns drop across BLC policies (`ST-BLC 39.75% -> 38.31%`, `AT-BLC 41.53% -> 40.93%`).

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

> **Exact Issue-Stage Accounting:** Every DRAM command issued in `Controller::issue_cmd()` is counted per channel across `ACT`, `PIM-ACT`, `PRE`, `Mode PREA` (Host<->PIM transitions), `PIM-Row PREA` (64-col PIM row switches), `Refresh PREA`, `RD`, `WR`, and `PREA_Stall_Cycles` (cycles where a ready request is blocked solely by `PREA` turnaround).

#### A. `SPEC CPU2006` Primary (`2.40 GHz`, Aggregate Across Channels `0..3`)

| Policy | `ACT` | `PIM-ACT` | `PRE` | `Mode PREA` | `PIM-Row PREA` | `Ref PREA` | `RD` | `WR` | `PREA Stall Cycles` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`PIM-Only`** | `0` | `4,096` | `0` | `0` | `3,864` | `228` | `262,144` | `0` | `352,752` |
| **`Baseline`** | `995,201` | `0` | `926,512` | `0` | `0` | `4,656` | `1,614,285` | `540,685` | `0` |
| **`FR-FCFS` (`50%`)** | `1,158,069` | `38,595` | `543,617` | `113,974` | `12,639` | `6,177` | `3,925,280` | `584,015` | `9,779,307` |
| **`Batch` (`50%`)** | `1,171,356` | `65,217` | `480,798` | `155,653` | `17,139` | `7,958` | `4,523,546` | `597,257` | `13,167,005` |
| **`ST-BLC`** | `1,106,256` | `32,768` | `451,440` | `93,983` | `39` | `7,109` | `3,765,779` | `579,728` | `9,834,419` |
| **`AT-BLC`** | `1,063,037` | `32,768` | `603,764` | `89,745` | `1,303` | `7,051` | `3,749,724` | `569,638` | `9,234,584` |

#### B. `SPEC CPU2026` Primary (`2.40 GHz`, 2-Mix Avg Across Channels `0..3`)

| Policy | `ACT` | `PIM-ACT` | `PRE` | `Mode PREA` | `PIM-Row PREA` | `Ref PREA` | `RD` | `WR` | `PREA Stall Cycles` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `108,305` | `0` | `72,912` | `0` | `0` | `2,708` | `1,129,986` | `422,228` | `0` |
| **`FR-FCFS` (`50%`)** | `239,770` | `26,600` | `53,644` | `87,728` | `5,631` | `4,454` | `2,840,758` | `444,888` | `6,965,224` |
| **`Batch` (`50%`)** | `229,822` | `35,424` | `52,287` | `91,877` | `6,072` | `4,802` | `2,942,610` | `449,823` | `7,055,814` |
| **`ST-BLC`** | `219,727` | `20,648` | `52,293` | `58,902` | `70` | `4,314` | `2,578,068` | `440,106` | `6,143,600` |
| **`AT-BLC`** | `207,255` | `20,480` | `58,928` | `56,650` | `429` | `4,328` | `2,566,947` | `439,562` | `5,840,890` |

---

## 4. Per-Channel Behavior (`Ch 0` – `Ch 3`) & Interleaving Verification

All host and PIM traffic is balanced across channels (`~25.0%` per channel) under `RoBaRaCoCh` with `addr_map_fix = on` and deterministic `translation = Random` (`srand(0)` -> `addr_overflow_requests == 0` across all runs; Host Rank CV = `0.46%–1.51%`, BG CV = `1.67%–3.82%`). See [`ramulator/results/spec2006/target2.15/per_channel_breakdown.csv`](../ramulator/results/spec2006/target2.15/per_channel_breakdown.csv) and [`ramulator/results/spec2026/target2.15/per_channel_breakdown.csv`](../ramulator/results/spec2026/target2.15/per_channel_breakdown.csv) for exact per-channel row-by-row counters (`Host_Requests`, `PIM_Requests`, `ACT_Count`, `PIM_ACT_Count`, `PREA_Count`, `Host_BW_GBps`, `Win_Host_BW_GBps`, `PIM_BW_GBps`, `Host_Lat_ns`, `PIM_Lat_ns`, `Host_Burst_Hit_Rate_Pct`, `PIM_Hit_Rate_Pct`), with `AT-BLC` keeping cross-channel steady-state completion std dev `ChPIMStd` to **`1,513.8` ticks** on `SPEC2006` (`40.3×` lower than `FR-FCFS`'s `60,960.0` ticks).

---

## 5. Explanations for Mismatches vs. ComPASS (MICRO 2025)

Every discrepancy against the published ComPASS paper (`Yu et al., MICRO '25`) is mapped to one or more of the five required root-cause categories: **Workload**, **Timing Assumption**, **Mapping**, **Simulator Implementation**, and **Architectural Difference**.

### 5.1 `PIMSimulator` Mismatches (HBM2-PIM)

| Observed Mismatch | Primary Root Cause(s) | Quantitative Mechanism & Evidence |
| :--- | :--- | :--- |
| **Whole-run speedups (`+0.45%`–`+1.67%`) far below paper Fig. 7 (`+2.54%`–`+11.53%`)** | **Simulator Implementation** (Measurement Scope) | The test harness includes unaccelerated host data preload and readback (`GEMV` preload = `44,283 / 57,923` = `76.5%` of total cycles; `ADD/MUL/ReLU` compute region = `30.5%–34.4%`). Measured over the PIM compute region alone, `GEMV` w/o AAO (`+3.25%` region, `+2.92%` re-anchored) matches the paper's `+2.54%` within `0.4–0.7 pp`. |
| **`GEMV` with AAO (`+6.32%` region vs. `+9.65%` paper target)** | **Timing Assumption** | ComPASS §4.5 & §4.7 omit concrete SPD cycle numbers for register-only ops. Default factors (`0.5/0.6/0.6/0.5`) save `378` cycles across `2,048` `[AAO-HIST]` `optype=32` triggers; sweeping factors `[1.0..0.0]` spans `+3.19%..+11.75%` (`+10.83%` at `α=0.40`), proving the `+3.33 pp` shortfall lies inside the assumed AAO timing envelope. |
| **`ADD` (`+7.16%`) and `MUL` (`+2.36%`) below paper (`+9.68%` / `+11.38%`), and `0 pp` AAO benefit** | **Architectural Difference** & **Simulator Implementation** | `[AAO-HIST]` confirms `0` register-only ops in `ADD`/`MUL`/`ReLU`: elementwise ops access DRAM arrays directly (`OP_*_GRF_A*`). In addition, `PIM-ACT` pays a `33–37` cycle post-preload all-bank turnaround penalty (`last_preload_wr` -> first `PIM_ACT`) plus rank-wide bank synchronization overhead (`131`–`206` cycles above mode-switch removal). |
| **`ReLU` regression (`−2.75%` region / `−2.63%` whole-run vs. `+4.51% / +4.65%`)** | **Architectural Difference** & **Simulator Implementation** | `ReLU` opens `25.9%` *fewer* rows in the compute region (`8,256` vs. `11,136`), yet loses `217` region cycles (rank-wide `PIM_ACT` serializes execution across banks where HBM-PIM hardware pipelines even/odd bank pairs) and loses **`428` readback cycles** (`63%` of total slowdown) from **`+896` `#ACT` / `#PRE`** (`14` extra row cycles/ch) at open-row readback boundaries (`#PMPRE = 64` proves only one mode-clearing PREA per channel). |

### 5.2 `Ramulator` Mismatches (LPDDR5-PIM, `2.40 GHz` Primary)

| Observed Mismatch | Primary Root Cause(s) | Quantitative Mechanism & Evidence |
| :--- | :--- | :--- |
| **`TCM` missing** | **Simulator Implementation** | Our fork implements `Baseline`, `FR-FCFS`, `Batch` (`PAR-BS`), `ST-BLC`, `AT-BLC`, and gated `E-BLC`. Thread Cluster Memory (`TCM`) is unimplemented. |
| **Absolute Host Slowdown, `Host BW`, and `PIM_Completion` differ from ComPASS Fig. 8 (`7.76×`–`10.75×` PIM gains vs. `non-PIM`, `50 ms` token budget)** | **Workload**, **Mapping**, & **Bus Abstraction** | ComPASS evaluates `SPEC CPU2017` + `GAPBS` with `GPT-3 6.7B` channel-wide `PIM-ACT` (`nRCD+1`, no DQ occupancy during MACs). Ramulator models JESD209-5C `LPDDR5-6400` (`RD` occupies DQ for `nBL = 8`) plus channel-wide `pim_scope = channel`, §5.1 row-boundary `PREA`, and `+4`-tick `PIM-ACT` (`709,928`-tick `PIM-Only` at `3:4`), periodic `pim_duty_cycle = 0.83` (`65,536` reqs/ch/job), and dynamic `2.15 × PIM-Only = 1,526,345`-tick QoS target (`0.4770 ms`). |
| **`AT-BLC` outperforms `FR-FCFS` (`50%` & `100%`) and `Batch` on QoS-constrained Host Performance** | **Workload** & **Scheduler Mechanics** | At `2.40 GHz (3:4)` under uniform `pim_scope = channel`, `translation = Random`, and symmetric `32 B` burst quotas, **`AT-BLC`** is the only baseline meeting **`100.0%` fixed-schedule QoS** on both `SPEC2006` (`40.93%` slowdown, `0.910x` worst) and `SPEC2026` (`12.87%` slowdown, `0.916x` worst, `40.3×` lower channel skew on `SPEC2006`). On `SPEC2006`, `FR-FCFS (50%)` (`0.0%` QoS), `Batch (50%)` (`0.0%` QoS), and `ST-BLC` (`0.0%` QoS) miss all completed jobs; at iso-QoS (`100%`), `FR-FCFS (100% Cap)` (`45.71%` slowdown) and `Batch (100% Cap)` (`50.64%`) starve host BW (`0.02` / `0.02 GB/s`). On `SPEC2026 (2.15x)`, `FR-FCFS` (`75.0%` QoS, missing `mix0:sched[3,4]; mix1:sched[2]`), `Batch` (`83.3%`, missing `mix0:sched[3,4]`), and `ST-BLC` (`30.0%`, missing `mix0:sched[1,2,3,4,5]; mix1:sched[1,2]`) fail worst-job QoS; tightening to `1.25x` crosses **`AT-BLC`'s feasibility floor under fixed `P = 64` and `N_min = 16`** (`ST-BLC` at `N=16, P=128` reaches `885K–897K` worst vs. `887K` target). |
| **`ST-BLC` shows slightly lower whole-run host slowdown (`38.31%`) than `AT-BLC` (`40.93%`) on `SPEC2006 (2.15x)` (vs. ComPASS reporting `AT-BLC` beating `ST-BLC`)** | **Scheduler Mechanics** & **Workload** | `ST-BLC` fixes `N = P = 64` (1:1 burst quota), starving active PIM bandwidth on memory-intensive `SPEC2006` (`15.32` vs `19.60 GB/s`) and **failing every completed job (`0.0%` QoS, `Stdy/Tgt = 1.151x`, `Wrst/Tgt = 1.173x`)**. `AT-BLC` lowers mean host bursts per turn (`MeanH_T = 36.0`) to pace to ComPASS's `0.90T` safety target (`0.900x` steady, `100.0%` QoS). Under `SPEC2026` (`12.87%` vs `13.58%`) and `SPEC2006 3.0x` (`0.914x` vs `0.824x` worst), `AT-BLC` behaves cleanly (`2.15×` = `GPT-3 6.7B`-like tight QoS where `ST-BLC` misses `7/10` jobs on `SPEC2026` and `8/8` on `SPEC2006`; `3.0×` = `GPT-3 XL`-like headroom where `ST-BLC` passes `100%`). |
| **Per-job extra DRAM cycles (`~924K` on `SPEC2006`; `~986K` on `SPEC2026`) exceed `PIM-Only` (`709,928` ticks) at `P = 64`, while `LOW` intensity (`~590K`) beats the serial bound** | **Architectural Difference** & **Mode-Switch `PREA` Overhead** | Strict channel-wide `Command::PREA` at `P = 64` turns incurs `89.7K` (`SPEC2006`) and `56.7K` (`SPEC2026`) Mode `PREA`s (`5.8M–9.2M` `PREA_Stall_Cycles`), whereas `LOW` intensity runs beat the serial bound (`PerJobXtra = 589,945 < 709,928`), directly motivating rank/BG isolation and `PREA` lookahead in future extensions. |
