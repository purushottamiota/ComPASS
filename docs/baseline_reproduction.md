# Section 3: ComPASS Baseline & Modeling Correction Report (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC`)

This document captures the verified ComPASS Evaluation Baseline & Modeling Corrections across **all 6 configurations (`Baseline`, `FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC`)**, incorporating all correctness, protocol, scheduler, accounting, periodic PIM release, and Section 3 freeze refinements documented in [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md) inside [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp), [`LPDDR5.h`](../ramulator/src/LPDDR5.h), [`Request.h`](../ramulator/src/Request.h), [`Memory.h`](../ramulator/src/Memory.h), [`Config.h`](../ramulator/src/Config.h), [`Main.cpp`](../ramulator/src/Main.cpp), [`Controller.h`](../ramulator/src/Controller.h), and [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg):
- **Primary `3:4` Clock Configuration (`2.40 GHz` CPU / `3.20 GHz` WCK) + `1:1` (`3.20 GHz`) Sensitivity:** Set `cpu_tick = 3`, `mem_tick = 4` (`2.40 GHz` CPU, matching ComPASS) as the primary baseline while retaining `1:1` (`3.20 GHz`) in [`results/spec2006/sensitivity_3.2ghz/`](../ramulator/results/spec2006/sensitivity_3.2ghz/). Fixed `PerJob_Extra_Cyc` and `Beats_Serial_Bound` to subtract `dram_cycles` so per-job overhead stays strictly in DRAM ticks (`0.3125 ns`).
- **Simulator & Accounting Refinements:** Per-`Trace` writeback state; `LPDDR5_8Gb_x16` `8.00 GiB` geometry; synchronized `64 B` split reads; uniform ComPASS §4.1/§5.1 row-boundary `PREA` + `+4`-tick `PIM-ACT` + channel-wide `pim_scope = channel` across all policies; per-channel turn-length counters + 6-bin histograms (`MeanH_T`, `MeanP_T`); `AT-BLC` `W_cur` switched to issued requests (`pim_job_work_issued`) with per-job `last_epoch_delta = 0.0` resets; steady-state (`j >= 1`) `Stdy/Tgt`, `ExecLat`, `Harmonic_Speedup`, `Worst_Core_Slowdown_Pct`, `Ch_PIM_Comp_StdDev_Ticks`, `ACTs_Per_Host_Line`, `Wasted_ACTs_Per_Switch`, and `per_core_time_to_limit.csv` replacing capped-instruction window heuristics.
- **Unified Core & `E-BLC` Preparation Scaffolding:** `ST_BLC`, `AT_BLC`, and `E_BLC` share one loop with default-`off` flags (`eblc_lending`, `eblc_blp`, placeholders `eblc_qos` and `eblc_prea_look`), verified **bit-for-bit identical to `AT-BLC`** when all flags are `off` (`[PARITY-PASS]`); `evaluate_policies.py` sets `eblc_lending=on` on the `E-BLC` configuration without constant tuning or QoS/PREA-lookahead control logic.
- **Dynamic QoS Scaling:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py) sets `pim_target_time` dynamically to **`2.15 × PIM-Only` = `1,505,219` ticks** (`0.4704 ms` vs. `700,102`-tick `PIM-Only` at `3:4`), modeling a tight **`GPT-3 6.7B`-like** regime where static `ST-BLC` fails QoS, paired with a lighter **`3.0 ×` (`GPT-3 XL`-like, `2,100,306` ticks)** regime where `ST-BLC` passes.

> **Anchor Policy Summary (`2.4 GHz`, `3:4`):** **`AT-BLC`** (`N_init = 64 ∈ [16, 128]`, `P = 64`, `d = 8`, `λ = 0.01`, fixed `0.90T`, `translation = Random` with `srand(0)` -> `0` address overflows) achieves **`100.0%` QoS compliance (`0` missed jobs)** across **all** evaluated regimes (`SPEC2006 2.15x`, `SPEC2006 3.0x`, `SPEC2026 2.15x`, and `LOW`/`MEDIUM`/`HIGH` host-intensity mixes). On `SPEC2006 (2.15x)`, **`AT-BLC`** (`38.85%` slowdown, `100.0%` QoS) beats `FR-FCFS (50% Cap)` (`40.39%`, `0.0%` QoS), `Batch (50% Cap)` (`51.68%`, `0.0%` QoS), and `ST-BLC` (`36.19%`, `0.0%` QoS) at iso-QoS; on `SPEC2026 (2.15x)`, **`AT-BLC`** (`12.54%` slowdown, `0.880x` steady, `0.921x` worst, `100.0%` QoS) is the sole Section 3 baseline meeting every completed job without misses (`FR-FCFS` `72.7%` / `Batch` `83.3%` / `ST-BLC` `33.3%`). *(Note: `E-BLC` with `eblc_lending=on` and all other flags `off` yields `~0%` gain under channel scope (`blp_bypasses=0`) and serves only as the parity-verified Section 4 starting stub.)* For the full correction log, see [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md); for consolidated design decisions, see [`docs/modeling_design_decisions.md`](./modeling_design_decisions.md).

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

Metrics below are extracted directly from the rebuilt 6-policy simulation runs ([`ramulator/evaluate_policies.py`](../ramulator/evaluate_policies.py)).

- **Primary Configuration (see [`docs/lpddr5_and_simulation_specs.md`](./lpddr5_and_simulation_specs.md)):**
  - `16` OOO cores, **`3:4` CPU:DRAM clock ratio (`2.40 GHz` CPU / `3.20 GHz` WCK, `tCK_sim = 0.3125 ns`, `CK = 800 MHz`)** primary (`1:1` `3.20 GHz` kept as secondary sensitivity in §2.5), `200K` warmup (forced host-only `FR-FCFS` so every policy exits warmup identically) + `2M` instruction limit (`early_exit = on`), `translation = Random` (`srand(0)` deterministic physical 4 KB pages, `addr_overflow_requests == 0`), `Core::receive` `req.coreid == id` isolation, `64`-entry `readq`/`writeq` (`50%` PIM cap default vs `100%` sensitivity in §2.5; `2`-entry `pim_q` for `BLC`).
  - `4` channels × `2` ranks × `16` banks/rank (`4 BG × 4 B`), `LPDDR5_8Gb_x16 @ LPDDR5_6400` (`8,589,934,592` B = `8.00 GiB`, `51.2 GB/s` peak system BW), `RoBaRaCoCh` with `addr_map_fix = on`.
  - Periodic PIM job release `pim_streaming = on`, `pim_duty_cycle = 0.83`, `pim_scope = channel` (`65,536` reqs/ch/job = `8 MiB` per job), dynamic QoS target = **`2.15 × PIM-Only` = `1,505,219` ticks** (`0.4704 ms`), `PIM-Only` reference = **`700,102` ticks** (`0.2188 ms`, `PIMLat = 127.41 ns`, `Active PIM BW = 38.34 GB/s`, `PIM_ACT = 4,096`, `PIMRowPREA = 3,892`, `Refresh PREA = 200`, `RD = 262,144`, `PREA_Stall_Cycles = 339,052`).

> **Metric Conventions:** Headline QoS uses **`Jobs_Meeting_QoS_Pct`** (`QoS%` of completed jobs `<= target_time`) and **`Worst_Job_Over_Target`** (`Wrst/Tgt`), paired with **`P95/Tgt`** and steady-state (`jobs >= 1`) mean **`Stdy/Tgt`**; **`ExecLat`** (`PIM_Exec_Lat_ns`) is reported for cross-policy DRAM service latency (free of shared/dedicated queue inflation); **`ACT/HLine`** (`ACT / HostLines_64B`), **`WstACT/Sw`** (`extra Host ACTs / Mode PREA`), and **`Host_Burst_Hit_Rate_Pct`** (`(read_row_hits + write_row_hits) / total_host_accesses`) replace negative host row-hit percentages; **`ChPIMStd`** (`Ch_PIM_Comp_StdDev_Ticks`) measures Fig. 9-style cross-channel steady-state skew; **`MeanH_T` / `MeanP_T`** verify enforced turn lengths (`0` for non-BLC policies). **Structural Bus-Bound Disclosure:** Across Section 3 (`SPEC2006 2.15x/3.0x`, `SPEC2026 2.15x`, `MEDIUM/HIGH`), `Beats_Serial_Bound = False` (`PerJobXtra` `882K–934K` DRAM ticks > `PIM-Only` `700,102` ticks; only `LOW` intensity `554,655` beats it) is a structural property of the channel-wide, DQ-occupying (`nBL = 8`) PIM baseline (`~86K` Mode PREAs / `7.5M` stall cycles on `SPEC2006`), directly motivating Section 4 rank/BG isolation and `PREA` lookahead.

### 2.1 SPEC CPU2006 Primary (`2.40 GHz`, `16`-Core Mix, `2.15x` Target)

Source: [`ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv) (`[PARITY-PASS] E-BLC (all flags off) == AT-BLC` verified on Mix 0: `cpu_cyc=10,077,907`, `dram_cyc=13,437,209`, `ipc=10.2275`, `addr_overflow_requests=0`).

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | WstCore | Host BW (`WinHostBW`, GB/s) | HostLat (ns) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (GB/s) | ExecLat (ns) | Mode PREAs (`PREA/Job`) | `MeanH_T / MeanP_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`P95/Tgt`, `QoS%`) | `PerJobXtra` (DRAM) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `16.7262` | `0.00%` | `1.0000x` (`1.0000x`) | `0.00%` | `32.09` (`—`) | `107.30` | `0.928` (`0.00`) | `—` | `—` | `0` (`—`) | `—` | `—` | `—` | `—` | `0` |
| **`FR-FCFS` (`50%` Cap)** | `9.9712` | `40.39%` | `0.5316x` (`0.5191x`) | `56.44%` | `15.67` (`14.98`) | **`173.86`** | `1.026` (`1.04`) | `14.77` | `23.89` | `106,931` (`14,823.1`) | `—` | `43,115.8` | `1,817,249` (`1.207x`) | `1.250x` (`1.245x`, `0.0%`) | `988,057` |
| **`Batch` (`PAR-BS, 50%`)** | `8.0821` | `51.68%` | `0.4265x` (`0.4155x`) | `65.82%` | `12.90` (`11.48`) | `243.20` | `1.009` (`0.63`) | `16.14` | `22.74` | `147,985` (`16,281.8`) | `—` | `30,125.3` | `1,662,690` (`1.105x`) | `1.213x` (`1.205x`, `0.0%`) | `1,142,735` |
| **`ST-BLC` (`N=64, P=64`)** | **`10.6735`** | **`36.19%`** | **`0.5674x`** (**`0.5544x`**) | **`52.67%`** | **`16.99`** (**`15.64`**) | `211.63` | `0.988` (`0.76`) | `16.19` | `21.41` | `87,818` (`11,771.7`) | `62.0 / 64.0` | `4,928.1` | `1,658,377` (`1.102x`) | `1.114x` (`1.112x`, `0.0%`) | `896,561` |
| **`AT-BLC` (Adaptive)** | `10.2275` | `38.85%` | `0.5519x` (`0.5416x`) | `53.25%` | `16.70` (`11.91`) | `205.15` | **`0.965`** (**`0.47`**) | **`19.79`** | **`21.40`** | **`86,190`** (**`11,539.8`**) | `39.9 / 64.0` | **`1,729.2`** | **`1,356,306`** (**`0.901x`**) | **`0.918x`** (**`0.918x`**, **`100.0%`**) | **`882,138`** |
| `E-BLC`† *(stub)* | `10.2282` | `38.85%` | `0.5522x` (`0.5419x`) | `52.67%` | `16.73` (`12.03`) | `207.14` | `0.965` (`0.47`) | `19.81` | `21.40` | `86,834` (`11,602.0`) | `39.6 / 64.0` | `1,818.5` | `1,355,049` (`0.900x`) | `0.909x` (`0.909x`, `100.0%`) | `879,384` |

*(†Under channel scope, `E-BLC` with `eblc_lending=on` only (`quota_lends=5,869`, `lent_granted_bursts=14,354`, `lent_consumed_bursts=12,596`, `blp_bypasses=0`) matches `AT-BLC` within `~0%` (`~0.001x` noise) and serves strictly as the parity-verified Section 4 starting stub; all `eblc_*` flags default `off` in `LPDDR5-PIM.cfg`.)*

### 2.2 `SPEC CPU2026` Primary (`2.40 GHz`, `26` Traces / `2 × 16`-Core Mixes, `2.15x` Target)

Source: [`ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv) (`[PARITY-PASS] E-BLC (all flags off) == AT-BLC` verified on Mix 0: `cpu_cyc=7,915,454`, `dram_cyc=10,553,938`, `ipc=36.9562`, `addr_overflow_requests=0`).

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | WstCore | Host BW (`WinHostBW`, GB/s) | HostLat (ns) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (GB/s) | ExecLat (ns) | Mode PREAs (`PREA/Job`) | `MeanH_T / MeanP_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`P95/Tgt`, `QoS%`) | `PerJobXtra` (DRAM) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `45.5088` | `0.00%` | `1.0000x` (`1.0000x`) | `0.00%` | `39.35` (`—`) | `70.51` | `0.133` (`0.00`) | `—` | `—` | `0` (`—`) | `—` | `—` | `—` | `—` | `0` |
| **`FR-FCFS` (`50%` Cap)** | `38.1648` | `16.18%` | `0.7808x` (`0.7354x`) | `58.36%` | `17.80` (`10.62`) | `131.65` | `0.258` (`1.35`) | `20.14` | `22.84` | `79,742` (`15,277.3`) | `—` | `14,618.1` | `1,336,297` (`0.888x`) | `1.039x` (`1.028x`, `72.7%`) | `1,058,574` |
| **`Batch` (`PAR-BS, 50%`)** | `36.6451` | `19.62%` | `0.7432x` (`0.6924x`) | `61.90%` | `16.42` (`10.23`) | `157.35` | `0.253` (**`1.16`**) | `20.17` | `22.24` | `88,078` (`15,474.3`) | `—` | `19,872.9` | `1,335,670` (`0.887x`) | `1.082x` (`1.038x`, `83.3%`) | `1,089,928` |
| **`ST-BLC` (`N=64, P=64`)** | `39.4412` | `13.37%` | `0.8169x` (`0.7833x`) | **`53.37%`** | **`19.92`** (**`15.90`**) | `131.71` | `0.246` (`1.65`) | `18.21` | `21.43` | `57,886` (`11,654.5`) | `53.4 / 64.0` | **`2,310.3`** | `1,476,728` (`0.981x`) | `1.033x` (`1.032x`, `33.3%`) | `936,458` |
| **`AT-BLC` (Adaptive)** | **`39.7954`** | **`12.54%`** | **`0.8241x`** (**`0.7892x`**) | `53.51%` | `19.84` (`12.93`) | **`126.47`** | **`0.237`** (`1.55`) | **`20.29`** | **`21.42`** | **`56,872`** (**`11,407.0`**) | `42.1 / 64.0` | `4,582.1` | **`1,323,888`** (**`0.880x`**) | **`0.921x`** (**`0.916x`**, **`100.0%`**) | **`934,094`** |
| `E-BLC`† *(stub)* | `39.7585` | `12.64%` | `0.8233x` (`0.7885x`) | `53.53%` | `19.89` (`12.85`) | `126.29` | `0.236` (`1.54`) | `20.44` | `21.42` | `56,954` (`11,422.9`) | `41.5 / 64.0` | `3,122.1` | `1,314,550` (`0.873x`) | `0.912x` (`0.912x`, `100.0%`) | `936,841` |

*(†`E-BLC` with `eblc_lending=on`: `quota_lends=7,728`, `lent_granted_bursts=35,978`, `lent_consumed_bursts=6,205`, `blp_bypasses=0`. At `2.15x` on `SPEC2026`, all policies satisfy steady-state mean `Stdy/Tgt = 0.873x–0.981x`, while `FR-FCFS` misses `mix0:sys[2,3,4]` (`72.7%` QoS; `ex_J0 = 66.7%`), `Batch` misses `mix0:sys[2,4]` (`83.3%`; `ex_J0 = 80.0%`), and `ST-BLC` misses `mix0:sys[1,2,3,4]; mix1:sys[1,2]` (`33.3%`; `ex_J0 = 14.3%`); `AT-BLC` (`100.0%`, `0.921x` worst) meets all 10 completed jobs without misses. Note: post-overrun `win_job_*` windows start when the slowest channel closed the prior job.)*

#### Per-Core Fairness & Iso-QoS Host Slowdown Summary

- **Per-Core Fairness Callout (`per_core_time_to_limit.csv` / `per_benchmark_ipc.csv`):**
  - `SPEC2006 (2.15x)`: `AT-BLC` improves harmonic speedup (`0.5416x` vs `0.5191x` `FR-FCFS`, `0.4155x` `Batch`) and caps worst-core slowdown at **`53.25%`** (Core 6; followed by Core 1 at `52.00%`, Core 2 at `51.36%`) vs. `56.44%` in `FR-FCFS` and `65.82%` in `Batch`.
  - `SPEC2026 (2.15x)`: `AT-BLC` achieves the lowest average slowdown (`12.54%`), highest harmonic speedup (**`0.7892x`** vs `0.7354x` `FR-FCFS`, `0.6924x` `Batch`), and lowers worst-core slowdown to **`53.51%`** (vs `58.36%` `FR-FCFS`, `61.90%` `Batch`). Across unique `cpu2026-1.0.1` benchmarks (`per_benchmark_ipc.csv`), the top-3 worst-hit benchmarks under `AT-BLC` are `736.ocio_r` (`54.89%` vs `61.64%` `FR-FCFS`), `782.lbm_r` (`52.12%` vs `55.08%`), and `722.palm_r` (`51.99%` vs `58.87%`).
- **Iso-QoS Host Slowdown Comparison (`Jobs_Meeting_QoS_Pct >= 99%`):**
  - On `SPEC2006 (2.15x)`, `FR-FCFS (50%)`, `Batch (50%)`, and `ST-BLC` achieve **`0.0%` QoS** (`0/8`, `0/10`, `0/7` jobs) and fail iso-QoS filtering. Comparing strictly among policies meeting **`100.0%` QoS**, **`AT-BLC`** (**`38.85%`** slowdown, `11.91 GB/s` active `WinHostBW`) beats **`FR-FCFS (100% Cap)`** (`45.57%` slowdown = `+6.72 pp` worse, `0.05 GB/s` `WinHostBW`) and **`Batch (100% Cap)`** (`51.25%` slowdown = `+12.40 pp` worse, `0.02 GB/s` `WinHostBW`).
  - On `SPEC2026` across tightening targets (`2.15x -> 1.75x -> 1.50x -> 1.25x`, generated in [`ramulator/results/spec2026/qos_target_sweep/`](../ramulator/results/spec2026/qos_target_sweep/README.md) with `PIM-Only = 700,102` verified at every point), shortening `T` also shortens `period = T / 0.83`, raising effective PIM duty cycle (`38.6% -> 47.4% -> 55.3% -> 66.4%`):

| Target (`PIM_Target_Ticks`, Eff. Duty) | `FR-FCFS` Sys `QoS%` | `Batch` Sys `QoS%` | `ST-BLC` Sys `QoS%` | `AT-BLC` Sys `QoS%` (`Ch QoS%`) | `AT-BLC` `MeanH_T` / `Wrst/Tgt` | `AT-BLC` Host Slowdown @ Iso-QoS |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`2.15x`** (`1,505,219`, `38.6%`) | `72.73%` | `83.33%` | `33.33%` | **`100.00%`** (`—`) | `42.1` / **`0.921x`** | **`AT-BLC` (`12.54%`)** *(sole Sec.3 `>=99%`)* |
| **`1.75x`** (`1,225,178`, `47.4%`) | `16.67%` | `10.53%` | `7.69%` | **`100.00%`** (**`100.00%`**) | `24.8` / **`0.916x`** | **`AT-BLC` (`16.09%`)** *(sole Sec.3 `>=99%`)* |
| **`1.50x`** (`1,050,153`, `55.3%`) | `0.00%` | `0.00%` | `0.00%` | **`100.00%`** (**`100.00%`**) | `15.9` / **`0.978x`** | **`AT-BLC` (`21.26%`)** *(sole Sec.3 `>=99%`)* |
| **`1.25x`** (`875,128`, `66.4%`) | `0.00%` | `0.00%` | `0.00%` | `0.00%` (`0.00%`) | `15.8` / `1.175x` | *Infeasible floor (clamped at `N_min = 16`)* |

### 2.3 `SPEC CPU2006` Lighter QoS Regime (`2.40 GHz`, `3.0x` Target = `2,100,306` ticks)

Source: [`ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv). Matches the `GPT-3 XL`-like lighter regime where `ST-BLC` (`0.792x` worst, `100.0%` QoS) satisfies QoS alongside `AT-BLC` (`0.912x` worst, `MeanH_T = 77.1` bursts `> 64`), whereas `FR-FCFS (50%)` still misses Job 2 (`1.003x`, `75.0%` QoS).

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`, GB/s) | `ACT/HLine` | Mode PREAs (`PREA/Job`) | `MeanH_T` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`QoS%`) | `PerJobXtra` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FR-FCFS` (`50%` Cap)** | `11.0035` | `34.21%` | `0.6221x` (`0.6182x`) | `19.06` (`14.16`) | `0.992` | `64,495` (`14,450.5`) | `—` | `1,859,307` (`0.885x`) | `1.003x` (`75.0%`) | `990,550` |
| **`Batch` (`PAR-BS, 50%`)** | `9.6079` | `42.56%` | `0.5351x` (`0.5299x`) | `16.29` (`11.49`) | `0.970` | `87,897` (`16,376.7`) | `—` | **`1,654,656`** (**`0.788x`**) | `0.934x` (`100.0%`) | `1,268,651` |
| **`ST-BLC` (`N=64, P=64`)** | **`11.6783`** | **`30.18%`** | **`0.6607x`** (**`0.6570x`**) | **`21.09`** (`15.57`) | **`0.967`** | **`50,108`** (`11,770.2`) | `61.9` | `1,659,811` (`0.790x`) | **`0.792x`** (**`100.0%`**) | **`885,541`** |
| **`AT-BLC` (Adaptive)** | `11.6362` | `30.43%` | `0.6504x` (`0.6448x`) | `20.30` (**`16.84`**) | `0.973` | `53,342` (**`11,713.9`**) | `77.1` | `1,909,192` (`0.909x`) | `0.912x` (`100.0%`) | `964,839` |
| `E-BLC`† *(stub)* | `11.5624` | `30.87%` | `0.6491x` (`0.6441x`) | `20.36` (`16.87`) | `0.974` | `53,334` (`11,748.9`) | `76.8` | `1,900,489` (`0.905x`) | `0.910x` (`100.0%`) | `962,784` |

### 2.4 Host-Intensity Tier Mixes (`SPEC CPU2006 Low / Medium / High`, `2.40 GHz`, `2.15x`)

Source: [`intensity_low`](../ramulator/results/spec2006/intensity_low/compass_evaluation_metrics.csv), [`intensity_medium`](../ramulator/results/spec2006/intensity_medium/compass_evaluation_metrics.csv), [`intensity_high`](../ramulator/results/spec2006/intensity_high/compass_evaluation_metrics.csv) (grouped from [`experiment/trace_classification_spec2006.csv`](../experiment/trace_classification_spec2006.csv); `translation = Random` eliminates cloned virtual-page aliasing across cores).

| Tier (`Baseline` IPC / Host BW) | Policy | Host IPC | Slowdown | Wt Spd | `WstACT/Sw` | `Stdy/Tgt` (`Wrst/Tgt`) | `QoS%` | `PerJobXtra` (DRAM) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **LOW** (`43.6655` / `13.99 GB/s`) | `FR-FCFS` / `Batch` | `31.6226` / `28.6969` | `27.58%` / `34.28%` | `0.7175x` / `0.6482x` | `0.58` / `0.51` | `0.781x` / `0.779x` | `100.0%` / `100.0%` | `578,725` / `741,618` |
| *hmmer, bzip2, gromacs, h264ref, sjeng* | `ST-BLC` / **`AT-BLC`** | `32.2832` / **`32.2905`** | `26.07%` / **`26.05%`** | `0.7331x` / **`0.7333x`** | `0.51` / `0.53` | `0.722x` / **`0.724x`** | `100.0%` / **`100.0%`** | `561,035` / **`554,655`** |
| **MEDIUM** (`9.9877` / `32.28 GB/s`) | `FR-FCFS` / `Batch` | `5.2681` / `4.1453` | `47.25%` / `58.50%` | `0.5215x` / `0.4123x` | `0.86` / `0.35` | `1.204x` (`1.296x`) / `1.087x` (`1.157x`) | `0.0%` / `0.0%` | `947,772` / `1,123,359` |
| *soplex, leslie3d, cactusadm, xalancbmk, gemsfdtd* | `ST-BLC` / **`AT-BLC`** | `5.4070` / **`5.3214`** | `45.86%` / **`46.72%`** | `0.5384x` / **`0.5293x`** | `0.62` / **`0.34`** | `1.094x` (`1.107x`) / **`0.904x`** (**`0.915x`**) | `0.0%` / **`100.0%`** | `858,034` / **`865,064`** |
| **HIGH** (`5.3734` / `35.88 GB/s`) | `FR-FCFS` / `Batch` | `2.8663` / `2.0534` | `46.66%` / `61.79%` | `0.5346x` / `0.3815x` | `0.89` / `0.25` | `1.379x` (`1.648x`) / `1.170x` (`1.274x`) | `0.0%` / `0.0%` | `987,924` / `1,266,150` |
| *milc, lbm, zeusmp, mcf, omnetpp, libquantum* | `ST-BLC` / **`AT-BLC`** | `2.8358` / **`2.6667`** | `47.22%` / **`50.37%`** | `0.5279x` / **`0.4977x`** | `0.11` / **`0.00`** | `1.057x` (`1.069x`) / **`0.900x`** (**`0.914x`**) | `0.0%` / **`100.0%`** | `860,887` / **`881,885`** |

### 2.5 Sensitivity: `50%` vs `100%` Shared Queue, `d × λ` Grid, and `3.20 GHz (1:1)`

- **Shared-Queue `50%` vs `100%` PIM Cap ([`sharedq_100pct`](../ramulator/results/spec2006/sharedq_100pct/compass_evaluation_metrics.csv), `2.4 GHz`):** Removing the `50%` host reservation (`pim_readq_cap = 1.00`) lets `PIM_READ` flood all 64 `readq` entries: `FR-FCFS (100%)` slashes `ModePRA` to `149` and finishes PIM in `0.466x` target (`702,154` steady ticks), **at the cost of starving active host bandwidth to `0.05 GB/s` (`WinHostBW`) and raising host slowdown from `40.39%` (`50%`) to `45.57%` (`100%`)** (`Batch`: `51.68% -> 51.25%` with `WinHostBW = 0.02 GB/s`), confirming why both ComPASS-style starvation (`100%`) and bounded fair admission (`50%`) trail `AT-BLC` (`38.85%`, `0` misses).
- **`AT-BLC` `d × λ` Grid ([`grid_dl/parameter_sweep_dl_grid.csv`](../ramulator/results/spec2006/grid_dl/parameter_sweep_dl_grid.csv), `2.4 GHz`):** Across `d ∈ {4, 8, 16}` × `λ ∈ {0.001, 0.01, 0.05}`, `λ = 0.05` leaves less deadline headroom (`Max/T = 0.929x–0.945x`), `λ = 0.001` (`0.1%`, §7.4) tracks tightly at `10.16–10.27` IPC (`Stdy/T = 0.900x–0.904x`), and **`d = 8, λ = 0.01`** (§6) hits `10.2275` IPC with `Stdy/T = 0.9011x` and `Max/T = 0.9180x` (`0` misses).
- **Secondary `3.20 GHz (1:1)` Sensitivity ([`sensitivity_3.2ghz`](../ramulator/results/spec2006/sensitivity_3.2ghz/compass_evaluation_metrics.csv)):** At `1:1` (`--cpu-tick 1 --mem-tick 1`, deterministic `translation = Random`), `Baseline = 13.6157` IPC (`32.40 GB/s`), `FR-FCFS (50%) = 40.66%` slowdown (`Stdy/Tgt = 1.223x`), `FR-FCFS (100%) = 47.83%` (`WinHostBW = 0.01 GB/s`), `Batch (50%) = 51.62%`, `ST-BLC = 37.87%` (`1.101x`, `Miss=True`), and `AT-BLC = 39.80%` (`Stdy/Tgt = 0.900x`, `0` misses, `[PARITY-PASS]`); at primary `2.40 GHz (3:4)`, slowdowns drop consistently (`FR-FCFS 40.66% -> 40.39%`, `ST-BLC 37.87% -> 36.19%`, `AT-BLC 39.80% -> 38.85%`).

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
| **`PIM-Only`** | `0` | `4,096` | `0` | `0` | `3,892` | `200` | `262,144` | `0` | `339,052` |
| **`Baseline`** | `986,427` | `0` | `921,979` | `0` | `0` | `4,344` | `1,593,865` | `532,171` | `0` |
| **`FR-FCFS` (`50%`)** | `1,154,707` | `36,299` | `563,098` | `106,931` | `11,943` | `5,866` | `3,776,341` | `576,117` | `8,794,536` |
| **`Batch` (`50%`)** | `1,170,297` | `63,674` | `501,247` | `147,985` | `17,743` | `7,547` | `4,394,443` | `593,955` | `12,115,654` |
| **`ST-BLC`** | `1,104,109` | `30,577` | `494,789` | `87,818` | `53` | `6,573` | `3,616,613` | `575,842` | `7,710,795` |
| **`AT-BLC`** | `1,056,724` | `30,891` | `590,852` | `86,190` | `837` | `6,527` | `3,607,268` | `560,687` | `7,492,381` |
| **`E-BLC`†** | `1,057,153` | `30,883` | `581,479` | `86,834` | `640` | `6,544` | `3,606,866` | `560,907` | `7,535,750` |

#### B. `SPEC CPU2026` Primary (`2.40 GHz`, 2-Mix Avg Across Channels `0..3`)

| Policy | `ACT` | `PIM-ACT` | `PRE` | `Mode PREA` | `PIM-Row PREA` | `Ref PREA` | `RD` | `WR` | `PREA Stall Cycles` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `106,002` | `0` | `71,683` | `0` | `0` | `2,572` | `1,126,300` | `428,708` | `0` |
| **`FR-FCFS` (`50%`)** | `228,276` | `24,490` | `54,335` | `79,742` | `5,227` | `4,176` | `2,700,378` | `447,666` | `6,012,816` |
| **`Batch` (`50%`)** | `220,464` | `33,536` | `52,502` | `88,078` | `5,450` | `4,495` | `2,835,786` | `445,796` | `6,374,473` |
| **`ST-BLC`** | `214,949` | `20,314` | `52,996` | `57,886` | `94` | `4,122` | `2,552,724` | `444,010` | `4,970,297` |
| **`AT-BLC`** | `206,288` | `20,480` | `57,711` | `56,872` | `356` | `4,104` | `2,563,135` | `441,636` | `4,932,964` |
| **`E-BLC`†** | `206,636` | `20,480` | `58,477` | `56,954` | `336` | `4,114` | `2,567,060` | `445,389` | `4,936,136` |

---

## 4. Per-Channel Behavior (`Ch 0` – `Ch 3`) & Interleaving Verification

All host and PIM traffic is balanced across channels (`24.7%–25.3%` per channel) under `RoBaRaCoCh` with `addr_map_fix = on` and deterministic `translation = Random` (`srand(0)` -> `addr_overflow_requests == 0` across all runs; Host Rank CV = `0.90%–4.90%`, BG CV = `1.06%–8.21%`). See [`ramulator/results/spec2006/target2.15/per_channel_breakdown.csv`](../ramulator/results/spec2006/target2.15/per_channel_breakdown.csv) and [`ramulator/results/spec2026/target2.15/per_channel_breakdown.csv`](../ramulator/results/spec2026/target2.15/per_channel_breakdown.csv) for exact per-channel row-by-row counters (`Host_Requests`, `PIM_Requests`, `ACT_Count`, `PIM_ACT_Count`, `PREA_Count`, `Host_BW_GBps`, `Win_Host_BW_GBps`, `PIM_BW_GBps`, `Host_Lat_ns`, `PIM_Lat_ns`, `Host_Burst_Hit_Rate_Pct`, `PIM_Hit_Rate_Pct`), with `AT-BLC` keeping cross-channel steady-state completion std dev `ChPIMStd` to **`1,729.2` ticks** on `SPEC2006` (`24.9×` lower than `FR-FCFS`'s `43,115.8` ticks).

---

## 5. Explanations for Mismatches vs. ComPASS (MICRO 2025)

Every discrepancy against the published ComPASS paper (`Yu et al., MICRO '25`) is mapped to one or more of the five required root-cause categories: **Workload**, **Timing Assumption**, **Mapping**, **Simulator Implementation**, and **Architectural Difference**.

### 5.1 Part A Mismatches (`PIMSimulator`, HBM-PIM)

| Observed Mismatch | Primary Root Cause(s) | Quantitative Mechanism & Evidence |
| :--- | :--- | :--- |
| **Whole-run speedups (`+0.45%`–`+1.67%`) far below paper Fig. 7 (`+2.54%`–`+11.53%`)** | **Simulator Implementation** (Measurement Scope) | The test harness includes unaccelerated host data preload and readback (`GEMV` preload = `44,283 / 57,923` = `76.5%` of total cycles; `ADD/MUL/ReLU` compute region = `30.5%–34.4%`). Measured over the PIM compute region alone, `GEMV` w/o AAO (`+3.25%` region, `+2.92%` re-anchored) matches the paper's `+2.54%` within `0.4–0.7 pp`. |
| **`GEMV` with AAO (`+6.32%` region vs. `+9.65%` paper target)** | **Timing Assumption** | ComPASS §4.5 & §4.7 omit concrete SPD cycle numbers for register-only ops. Default factors (`0.5/0.6/0.6/0.5`) save `378` cycles across `2,048` `[AAO-HIST]` `optype=32` triggers; sweeping factors `[1.0..0.0]` spans `+3.19%..+11.75%` (`+10.83%` at `α=0.40`), proving the `+3.33 pp` shortfall lies inside the assumed AAO timing envelope. |
| **`ADD` (`+7.16%`) and `MUL` (`+2.36%`) below paper (`+9.68%` / `+11.38%`), and `0 pp` AAO benefit** | **Architectural Difference** & **Simulator Implementation** | `[AAO-HIST]` confirms `0` register-only ops in `ADD`/`MUL`/`ReLU`: elementwise ops access DRAM arrays directly (`OP_*_GRF_A*`). In addition, `PIM-ACT` pays a `33–37` cycle post-preload all-bank turnaround penalty (`last_preload_wr` -> first `PIM_ACT`) plus rank-wide bank synchronization overhead (`131`–`206` cycles above mode-switch removal). |
| **`ReLU` regression (`−2.75%` region / `−2.63%` whole-run vs. `+4.51% / +4.65%`)** | **Architectural Difference** & **Simulator Implementation** | `ReLU` opens `25.9%` *fewer* rows in the compute region (`8,256` vs. `11,136`), yet loses `217` region cycles (rank-wide `PIM_ACT` serializes execution across banks where HBM-PIM hardware pipelines even/odd bank pairs) and loses **`428` readback cycles** (`63%` of total slowdown) from **`+896` `#ACT` / `#PRE`** (`14` extra row cycles/ch) at open-row readback boundaries (`#PMPRE = 64` proves only one mode-clearing PREA per channel). |

### 5.2 Part B Mismatches (`Ramulator`, LPDDR5-PIM, `2.40 GHz` Primary)

| Observed Mismatch | Primary Root Cause(s) | Quantitative Mechanism & Evidence |
| :--- | :--- | :--- |
| **`TCM` missing** | **Simulator Implementation** | Our fork implements `Baseline`, `FR-FCFS`, `Batch` (`PAR-BS`), `ST-BLC`, `AT-BLC`, and `E-BLC`. Thread Cluster Memory (`TCM`) is unimplemented. |
| **Absolute Host Slowdown, `Host BW`, and `PIM_Completion` differ from ComPASS Fig. 8 (`7.76×`–`10.75×` PIM gains vs. `non-PIM`, `50 ms` token budget)** | **Workload**, **Mapping**, & **Bus Abstraction** | ComPASS evaluates `SPEC CPU2017` + `GAPBS` with `GPT-3 6.7B` channel-wide `PIM-ACT` (`nRCD+1`, no DQ occupancy during MACs). Ramulator models JEDEC `LPDDR5-6400` (`RD` occupies DQ for `nBL = 8`) plus channel-wide `pim_scope = channel`, §5.1 row-boundary `PREA`, and `+4`-tick `PIM-ACT` (`700,102`-tick `PIM-Only` at `3:4`), periodic `pim_duty_cycle = 0.83` (`65,536` reqs/ch/job), and dynamic `2.15 × PIM-Only = 1,505,219`-tick QoS target (`0.4704 ms`). |
| **`AT-BLC` outperforms `FR-FCFS` (`50%` & `100%`) and `Batch` on QoS-constrained Host Performance** | **Workload** & **Scheduler Mechanics** | At `2.40 GHz (3:4)` under uniform `pim_scope = channel`, `translation = Random`, and symmetric `32 B` burst quotas, **`AT-BLC`** is the only Section 3 baseline meeting **`100.0%` QoS** on both `SPEC2006` (`38.85%` slowdown, `0.918x` worst) and `SPEC2026` (`12.54%` slowdown, `0.921x` worst, `24.9×` lower channel skew on `SPEC2006`). On `SPEC2006`, `FR-FCFS (50%)` (`0.0%` QoS), `Batch (50%)` (`0.0%` QoS), and `ST-BLC` (`0.0%` QoS) miss all completed jobs; at iso-QoS (`100%`), `FR-FCFS (100% Cap)` (`45.57%` slowdown) and `Batch (100% Cap)` (`51.25%`) starve host BW (`0.05` / `0.02 GB/s`). On `SPEC2026 (2.15x)`, all policies pass steady-state mean (`0.873x–0.981x`), but `FR-FCFS` (`72.7%` QoS, missing `mix0:sys[2,3,4]`), `Batch` (`83.3%`, missing `mix0:sys[2,4]`), and `ST-BLC` (`33.3%`, missing `mix0:sys[1,2,3,4]; mix1:sys[1,2]`) fail worst-job QoS (post-overrun `win_job_*` starts when the slowest channel closed the prior job). |
| **`ST-BLC` shows slightly lower whole-run host slowdown (`36.19%`) than `AT-BLC` (`38.85%`) on `SPEC2006 (2.15x)` (vs. ComPASS reporting `AT-BLC` beating `ST-BLC`)** | **Scheduler Mechanics** & **Workload** | `ST-BLC` fixes `N = P = 64` (1:1 burst quota), starving active PIM bandwidth on memory-intensive `SPEC2006` (`16.19` vs `19.79 GB/s`) and **failing every completed job (`0.0%` QoS, `Stdy/Tgt = 1.102x`, `Wrst/Tgt = 1.114x`)**. `AT-BLC` lowers mean host bursts per turn (`MeanH_T = 39.9`) to pace to ComPASS's `0.90T` safety target (`0.901x` steady, `100.0%` QoS). Under `SPEC2026` (`12.54%` vs `13.37%`) and `SPEC2006 3.0x` (`0.912x` vs `0.792x` worst), `AT-BLC` behaves cleanly (`2.15×` = `GPT-3 6.7B`-like tight QoS where `ST-BLC` misses `6/9` jobs on `SPEC2026` and `7/7` on `SPEC2006`; `3.0×` = `GPT-3 XL`-like headroom where `ST-BLC` passes `100%`). |
| **Per-job extra DRAM cycles (`~882K` on `SPEC2006`; `~934K` on `SPEC2026`) exceed `PIM-Only` (`700,102` ticks) at `P = 64`, while `LOW` intensity (`~555K`) beats the serial bound** | **Architectural Difference** & **Mode-Switch `PREA` Overhead** | Strict channel-wide `Command::PREA` at `P = 64` turns incurs `86.2K` (`SPEC2006`) and `56.9K` (`SPEC2026`) Mode `PREA`s (`4.9M–7.5M` `PREA_Stall_Cycles`), whereas `LOW` intensity runs beat the serial bound (`PerJobXtra = 554,655 < 700,102`), directly motivating Section 4 rank/BG isolation and `PREA` lookahead. |
