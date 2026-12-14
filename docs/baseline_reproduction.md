# Section 3: ComPASS Baseline & Modeling Correction Report (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC`)

This document captures the verified ComPASS Evaluation Baseline & Modeling Corrections on branch `modelling_correction` across **all 6 configurations (`Baseline`, `FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC`)**, incorporating all correctness, protocol, scheduler, accounting, and periodic PIM release fixes documented in [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md) inside [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp), [`LPDDR5.h`](../ramulator/src/LPDDR5.h), [`Request.h`](../ramulator/src/Request.h), [`Memory.h`](../ramulator/src/Memory.h), [`Main.cpp`](../ramulator/src/Main.cpp), [`Controller.h`](../ramulator/src/Controller.h), and [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg):
- **Simulator Correctness Fixes:** Per-`Trace` writeback state (`has_write`/`write_addr`/`line_num`); `LPDDR5_8Gb_x16` row geometry fixed to `1<<15` (`8,589,934,592` B = `8.00 GiB`); synchronized `64 B` split read callbacks (`b0` + `b1`); per-core window instruction snapshots capped at `expected_limit_insts`.
- **Uniform `PIM-ACT` + Channel-Wide `PREA` & Substrate 1:** Enforced ComPASS §4.1/§5.1 row-boundary `Command::PREA` (`PIM_Row_PREAs`) + `+4`-tick (`+1 CK = 1.25 ns`) `PIM-ACT` `tRCD` decode penalty and **channel-wide PIM mode (`pim_scope = channel`, atomic `channel_switch_in_progress`)** uniformly across ALL policies, retaining rank/bank-group mode tracking (`rank_in_pim_mode`, `bg_in_pim_mode`, `4 BG x 4 banks/rank`) for Section 4 extensions.
- **Table 2 Queues, Scheduler & Periodic Duty Cycle Fixes:** Restored `readq/writeq = 64/64`, `pim_q = 2`, `batch_size = 64` (`current_batch_id > 0` guarded), symmetric `32 B` burst quotas `N = 64 [16, 128]`, `P = 64`, `d = 8`, `λ = 0.01`; removed the `128`-tick anti-starvation ping-pong in `FR-FCFS`/`Batch`; added `actq`-aware drain-only guards, `(type, line)` pairing (`turn_started_host_lines`), `altq` fallback on `write_mode`, `last_ref_epoch` reset, `rem_host <= 4` switch guard, `pim_duty_cycle = 0.83` periodic PIM release with unconstrained `pim_idle` host execution, accurate `prea_stall_cycles`, per-job PREA normalization, and separate `1 - ACT / CAS` Host (`64 B` line & `32 B` burst) and PIM (`32 B` req) row-hit rates.
- **Dynamic QoS Scaling:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py) sets `pim_target_time` dynamically to **`2.15 × PIM-Only` = `1,503,697` ticks** (`0.4699 ms` vs. `699,394`-tick `PIM-Only`).

> **Anchor Policies:** **Adaptive Throughput Balancer (`AT-BLC`, `N ∈ [16, 128]`, `P = 64`, `d = 8`, `λ = 0.01`, fixed `0.90T`)** and **Elastic Balancer (`E-BLC`)** both achieve `0` missed PIM jobs across `SPEC CPU2006` (`2.15x` and `3.0x`) and `SPEC CPU2026`, maintaining comparable whole-run host slowdown to `FR-FCFS` (`41.10%` vs. `41.31%` on SPEC2006 at `2.15x`; `13.46%` vs. `17.34%` on SPEC2026) while clearly outperforming `Batch` (`54.12%` / `20.72%`) and reducing per-job PREAs. For the complete bug-by-bug root-cause log, see [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md); for the consolidated catalog of modeling decisions, see [`docs/modeling_decisions_for_review.md`](./modeling_decisions_for_review.md).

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

- **Verified Configuration (see [`docs/lpddr5_and_simulation_specs.md`](./lpddr5_and_simulation_specs.md)):**
  - `16` OOO cores, `1:1` CPU:DRAM clock ratio (`3.20 GHz`, `tCK_sim = 0.3125 ns`, `WCK = 3200 MHz` / `CK = 800 MHz`), `200K` warmup (forced host-only `FR-FCFS` so every policy exits warmup at the exact same tick) + `2M` instruction limit (`early_exit = on`), `64`-entry `readq`/`writeq` (`2`-entry `pim_q` for `BLC`).
  - `4` channels × `2` ranks × `16` banks/rank (`4 BG × 4 B`), `LPDDR5_8Gb_x16 @ LPDDR5_6400` (`8,589,934,592` B = `8.00 GiB`, `51.2 GB/s` peak system BW), `RoBaRaCoCh` with `addr_map_fix = on`.
  - Periodic PIM job release `pim_streaming = on`, `pim_duty_cycle = 0.83`, `pim_scope = channel` (`65,536` requests/channel per job = `262,144` total = `8 MiB` per job), dynamic QoS target = **`2.15 × PIM-Only` = `1,503,697` ticks** (`0.4699 ms`), `PIM-Only` reference = **`699,394` ticks** (`0.2186 ms`, `PIMLat = 127.30 ns`, `Active PIM BW = 38.38 GB/s`, `PIM_ACT = 4,096`, `PIMRowPREA = 3,904`, `Refresh PREA = 192`, `RD = 262,144`, `PREA_Stall_Cycles = 342,176`).

> **Row-Hit Unit Note:** `HLineHit%` reports Host row-hit rate **`1 − ACT / (HostCAS / 2)` per `64 B` cache line** (`host_line_bursts = 2`, since every line splits into two `32 B` bursts whose second burst is a guaranteed row hit; the raw per-`32 B`-burst rate is `(1 − ACT / HostCAS)`, shown in §4 and `per_channel_breakdown.csv`). `PIMHit%` reports PIM row-hit rate **`1 − PIM_ACT / PIM_CAS` per `32 B` PIM request**. `PREA / Job` reports **`(Mode PREAs + Row PREAs) / Jobs`**, normalizing turnaround and row-boundary `PREA` overhead across policies that ran different numbers of PIM jobs.

### 2.1 SPEC CPU2006 (`16`-Core Mix, `2.15x` Target)

Source: [`ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv) and [`ramulator/results/spec2006/target2.15/summary_table.txt`](../ramulator/results/spec2006/target2.15/summary_table.txt). Traces: `core0_mcf` through `core15_xalancbmk`.

| Scheduling Policy | Host IPC | Whole-Run Slowdown | Wt Spd | Host BW (`WinHostBW`, GB/s) | HostLat (ns) | `HLineHit%` (`64 B`) | ActPIM BW (GB/s) | PIMLat (ns) | `PIMHit%` (`32 B`) | Mode PREAs | `PREA / Job` | Steady Mean (ticks) | Max Job (ticks) | Max / Tgt (`Miss`) | PIM Slow |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `13.5963` | `0.00%` | `1.0000x` | `31.04` (`—`) | `117.04` | `11.25%` | `—` | `—` | `—` | `0` | `—` | `—` | `—` | `—` | `—` |
| **`FR-FCFS` (Shared Q)** | `7.9803` | `41.31%` | `0.5171x` | `15.19` (`14.48`) | `187.76` | `-0.10%` | `15.06` | `287.89` | `98.29%` | `113,290` | `15,066.0` | `1,782,742` | `1,928,704` | `1.283x` (`True`) | `2.549x` |
| **`Batch` (`PAR-BS, 64`)** | `6.2385` | `54.12%` | `0.4051x` | `12.13` (`11.32`) | `267.58` | `0.48%` | `16.06` | `272.73` | `97.65%` | `164,165` | `16,519.3` | `1,671,886` | `1,855,394` | `1.234x` (`True`) | `2.390x` |
| **`ST-BLC` (`N=64, P=64`)** | `8.4767` | `37.65%` | `0.5547x` | `16.42` (`15.39`) | `229.11` | `3.43%` | `15.87` | `36.68` | `98.44%` | `94,193` | `11,779.8` | `1,690,933` | `1,704,206` | `1.133x` (`True`) | `2.418x` |
| **`AT-BLC` (Adaptive)** | `8.0086` | `41.10%` | `0.5301x` | `15.96` (`11.16`) | `221.04` | `6.31%` | `19.79` | `33.52` | `98.44%` | `90,373` | **`11,436.1`** | `1,356,098` | `1,370,058` | **`0.911x`** (`False`) | `1.939x` |
| **`E-BLC` (Elastic)** | **`8.1762`** | **`39.86%`** | **`0.5430x`** | `16.15` (`11.50`) | `223.26` | **`6.58%`** | `19.80` | `33.52` | `98.44%` | `92,024` | `11,587.2` | `1,355,614` | **`1,368,970`** | **`0.910x`** (`False`) | `1.938x` |

### 2.2 `SPEC CPU2026` (`26` Traces Averaged Across `2 × 16`-Core Mixes, `2.15x` Target)

Source: [`ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv) and [`ramulator/results/spec2026/target2.15/per_mix_summary.csv`](../ramulator/results/spec2026/target2.15/per_mix_summary.csv) (`Mix 0`: `706.stockfish_r..737.gmsh_r`; `Mix 1`: `748.flightdm_r..782.lbm_r` + 6 evenly sampled padding traces from `Mix 0`).

| Scheduling Policy | Host IPC (Avg) | Whole-Run Slowdown | Wt Spd | Host BW (`WinHostBW`, GB/s) | HostLat (ns) | `HLineHit%` (`64 B`) | ActPIM BW (GB/s) | PIMLat (ns) | `PIMHit%` (`32 B`) | Mode PREAs | `PREA / Job` | Steady Mean (ticks) | Max Job (ticks) | Max / Tgt (`Miss`) | PIM Slow |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `41.7103` | `0.00%` | `1.0000x` | `34.91` (`—`) | `77.72` | `85.79%` | `—` | `—` | `—` | `0` | `—` | `—` | `—` | `—` | `—` |
| **`FR-FCFS` (Shared Q)** | `34.5301` | `17.34%` | `0.7566x` | `16.06` (`10.42`) | `144.98` | `72.50%` | `20.10` | `221.77` | `98.31%` | `95,576` | `15,593.9` | `1,343,701` | `1,636,313` | `1.088x` (`1/2`) | `1.921x` |
| **`Batch` (`PAR-BS, 64`)** | `33.1573` | `20.72%` | `0.7210x` | `15.61` (`10.43`) | `167.97` | `74.41%` | `19.76` | `224.08` | `97.84%` | `97,181` | `15,798.2` | `1,362,290` | `1,538,175` | `1.023x` (`1/2`) | `1.948x` |
| **`ST-BLC` (`N=64, P=64`)** | `35.9055` | `14.02%` | `0.7975x` | `17.37` (`14.93`) | `152.89` | `73.29%` | `16.70` | `35.38` | `98.44%` | `68,904` | `11,668.4` | `1,608,437` | `1,771,690` | `1.178x` (`2/2`) | `2.300x` |
| **`AT-BLC` (Adaptive)** | `36.1293` | `13.46%` | `0.8023x` | `17.24` (`11.03`) | `144.19` | `74.33%` | `20.38` | `33.01` | `98.44%` | `67,366` | **`11,306.8`** | `1,318,282` | `1,377,776` | **`0.916x`** (`0/2`) | `1.885x` |
| **`E-BLC` (Elastic)** | **`36.2050`** | **`13.26%`** | **`0.8037x`** | `17.35` (`11.35`) | `147.08` | **`74.52%`** | `20.44` | `33.00` | `98.44%` | `68,427` | `11,427.2` | `1,314,787` | **`1,373,996`** | **`0.914x`** (`0/2`) | `1.880x` |

**Per-Mix Breakdown (`SPEC CPU2026`):**
- **Mix 0** (`Baseline` IPC `38.3496`, HostLat `88.91 ns`, `PIM_Start = 127,482`): `FR-FCFS` `31.1137` (`18.87%` slow, MaxJob `1,636,313` — `Miss=True`), `Batch` `29.4014` (`23.33%`, MaxJob `1,538,175` — `Miss=True`), `ST-BLC` `32.5030` (`15.25%`, MaxJob `1,750,524` — `Miss=True`), `AT-BLC` `32.8084` (`14.45%`, MaxJob `1,377,776` — `Miss=False`), **`E-BLC`** **`32.9707`** (**`14.03%`**, MaxJob **`1,373,996`**, **`Miss=False`**).
- **Mix 1** (`Baseline` IPC `45.0711`, HostLat `66.52 ns`, `PIM_Start = 167,245`): `FR-FCFS` `37.9466` (`15.81%` slow, MaxJob `1,345,729` — `Miss=False`), `Batch` `36.9132` (`18.10%`, MaxJob `1,341,546` — `Miss=False`), `ST-BLC` `39.3081` (`12.79%`, MaxJob `1,771,690` — `Miss=True`), **`AT-BLC`** **`39.4501`** (`12.47%`, MaxJob `1,377,412` — `Miss=False`), **`E-BLC`** `39.4394` (`12.50%`, MaxJob **`1,365,761`**, **`Miss=False`**).

### 2.3 `SPEC CPU2006` Lighter QoS Regime (`3.0x` Target = `2,098,182` ticks)

Source: [`ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv) and [`ramulator/results/spec2006/target3.0/summary_table.txt`](../ramulator/results/spec2006/target3.0/summary_table.txt).

| Scheduling Policy | Host IPC | Whole-Run Slowdown | Wt Spd | Host BW (`WinHostBW`, GB/s) | `HLineHit%` (`64 B`) | Mode PREAs | `PREA / Job` | Max Job (ticks) | Max / Tgt (`Miss`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FR-FCFS` (Shared Q)** | `8.7731` | `35.47%` | `0.6137x` | `18.77` (`13.96`) | `4.29%` | `68,688` | `15,126.8` | `2,133,198` | `1.017x` (`True`) |
| **`Batch` (`PAR-BS, 64`)** | `7.2881` | `46.40%` | `0.4972x` | `15.52` (`11.02`) | `5.46%` | `89,184` | `16,218.0` | `1,844,616` | `0.879x` (`False`) |
| **`ST-BLC` (`N=64, P=64`)** | `9.1473` | `32.72%` | **`0.6463x`** | `20.11` (`15.33`) | **`6.69%`** | `54,172` | `11,769.0` | `1,696,075` | `0.808x` (`False`) |
| **`AT-BLC` (Adaptive)** | **`9.1606`** | **`32.62%`** | `0.6389x` | `19.64` (`16.21`) | `5.82%` | `55,019` | `11,719.8` | **`1,906,052`** | **`0.908x`** (`False`) |
| **`E-BLC` (Elastic)** | `9.1458` | `32.73%` | `0.6379x` | `19.61` (`16.19`) | `6.11%` | `55,086` | `11,712.5` | **`1,913,714`** | **`0.912x`** (`False`) |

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

### 3.2 `Ramulator` Exact DRAM Command Accounting (`SPEC2006` + `SPEC2026` Mix 0 / Mix 1)

> **Exact Issue-Stage Accounting (`#10`):** Every DRAM command issued in `Controller::issue_cmd()` is counted per channel across `ACT`, `PIM-ACT`, `PRE`, `Mode PREA` (Host<->PIM transitions), `PIM-Row PREA` (64-col PIM row switches), `Refresh PREA`, `RD`, `WR`, and `PREA_Stall_Cycles` (cycles where a ready request is blocked solely by `PREA` turnaround).

#### A. `SPEC CPU2006` (Aggregate Across Channels `0..3`)

| Policy | `ACT` | `PIM-ACT` | `PRE` | `Mode PREA` | `PIM-Row PREA` | `Ref PREA` | `RD` | `WR` | `PREA Stall Cycles` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`PIM-Only`** | `0` | `4,096` | `0` | `0` | `3,904` | `192` | `262,144` | `0` | `342,176` |
| **`Baseline`** | `952,921` | `0` | `885,322` | `0` | `0` | `4,544` | `1,609,221` | `538,252` | `0` |
| **`FR-FCFS`** | `1,122,331` | `37,189` | `529,870` | `113,290` | `11,513` | `5,952` | `3,837,770` | `576,261` | `9,135,541` |
| **`Batch`** | `1,170,317` | `67,696` | `470,310` | `164,165` | `17,547` | `8,136` | `4,627,796` | `607,652` | `13,186,198` |
| **`ST-BLC`** | `1,117,054` | `32,768` | `483,556` | `94,193` | `45` | `7,044` | `3,813,848` | `596,647` | `8,225,004` |
| **`AT-BLC`** | `1,046,523` | `32,768` | `584,829` | `90,373` | `1,116` | `6,952` | `3,756,094` | `574,989` | `7,876,943` |
| **`E-BLC`** | `1,049,549` | `32,768` | `571,284` | `92,024` | `674` | `6,941` | `3,767,079` | `577,103` | `7,997,760` |

#### B. `SPEC CPU2026` (`Mix 0` & `Mix 1` Aggregate Across Channels `0..3`)

| Mix / Policy | `ACT` | `PIM-ACT` | `PRE` | `Mode PREA` | `PIM-Row PREA` | `Ref PREA` | `RD` | `WR` | `PREA Stall Cycles` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Mix0 / Baseline`** | `152,143` | `0` | `113,405` | `0` | `0` | `3,472` | `1,474,854` | `520,626` | `0` |
| **`Mix0 / FR-FCFS`** | `343,408` | `35,086` | `90,406` | `122,182` | `7,326` | `5,773` | `3,725,701` | `559,286` | `8,953,928` |
| **`Mix0 / Batch`** | `314,469` | `46,824` | `85,934` | `122,859` | `8,837` | `6,027` | `3,750,948` | `561,970` | `8,945,230` |
| **`Mix0 / ST-BLC`** | `319,808` | `27,845` | `115,604` | `80,338` | `14` | `5,744` | `3,438,472` | `557,763` | `6,979,051` |
| **`Mix0 / AT-BLC`** | `307,414` | `28,672` | `118,882` | `79,192` | `730` | `5,942` | `3,494,471` | `546,990` | `6,821,545` |
| **`Mix0 / E-BLC`** | `304,965` | `28,672` | `112,744` | `80,928` | `294` | `5,853` | `3,489,312` | `546,903` | `6,990,196` |
| **`Mix1 / Baseline`** | `82,422` | `0` | `57,622` | `0` | `0` | `2,552` | `916,035` | `336,084` | `0` |
| **`Mix1 / FR-FCFS`** | `160,536` | `22,042` | `41,766` | `68,970` | `4,654` | `3,757` | `2,307,127` | `336,084` | `5,355,472` |
| **`Mix1 / Batch`** | `151,892` | `27,487` | `40,007` | `71,503` | `4,169` | `3,859` | `2,307,292` | `336,084` | `5,203,673` |
| **`Mix1 / ST-BLC`** | `164,169` | `20,480` | `52,229` | `57,469` | `114` | `3,820` | `2,313,245` | `336,084` | `4,952,424` |
| **`Mix1 / AT-BLC`** | `157,432` | `20,480` | `54,223` | `55,541` | `440` | `3,880` | `2,316,005` | `336,084` | `4,783,804` |
| **`Mix1 / E-BLC`** | `155,972` | `20,480` | `53,337` | `55,926` | `330` | `3,845` | `2,315,906` | `336,084` | `4,861,659` |

---

## 4. Per-Channel Behavior (`Ch 0` – `Ch 3`) & Interleaving Verification

All host and PIM traffic is balanced across channels (~`25.0%` per channel) under `RoBaRaCoCh` with `addr_map_fix = on`. Row-hit rates are computed via **`1 − ACT / CAS`** separately for Host and PIM:
- **Host Row-Hit Rate:** Reported as **`64 B` cache-line (`1 − ACT / (HostCAS / 2)`) / `32 B` burst (`1 − ACT / HostCAS`)** since `host_line_bursts = 2` (the second `32 B` burst of each `64 B` line always hits, inflating per-burst hit rates — e.g., `Baseline` Ch 0 gives `1 − 238,064 / 536,401 = 55.62%` per burst vs. `11.24%` per line; under heavy `PREA` reopening where `ACT > HostLines`, per-line rate can dip slightly below `0%`).
- **PIM Row-Hit Rate:** Reported **per `32 B` PIM request** via **`1 − PIM_ACT / PIM_CAS`**.

### 4.1 `SPEC CPU2006` Per-Channel Breakdown (`Ch 0..Ch 3`)

Source: [`ramulator/results/spec2006/target2.15/per_channel_breakdown.csv`](../ramulator/results/spec2006/target2.15/per_channel_breakdown.csv).

| Policy | Ch | Host Reqs (`Host CAS`) | PIM Reqs | `ACT` / `PIM-ACT` | `PRE` | `Mode / Row / Ref PREA` | `RD` / `WR` | `PREA Stall Cycles` | Host Hit % (`64B Line / 32B Burst`) | PIM Hit % (`32B Req`) | HostLat / PIMLat (ns) | Host / Win / PIM BW (GB/s) |
| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Baseline` | `0` | `536,404` (`536,401`) | `0` | `238,064 / 0` | `221,119` | `0 / 0 / 1,136` | `401,770 / 134,631` | `0` | `11.24% / 55.62%` | — | `116.74 / —` | `7.754 / 0.000 / 0.000` |
| | `1` | `534,979` (`534,985`) | `0` | `236,984 / 0` | `220,037` | `0 / 0 / 1,136` | `401,079 / 133,906` | `0` | `11.41% / 55.70%` | — | `116.50 / —` | `7.733 / 0.000 / 0.000` |
| | `2` | `534,941` (`534,931`) | `0` | `237,196 / 0` | `220,318` | `0 / 0 / 1,136` | `400,748 / 134,183` | `0` | `11.32% / 55.66%` | — | `116.25 / —` | `7.733 / 0.000 / 0.000` |
| | `3` | `541,152` (`541,156`) | `0` | `240,677 / 0` | `223,848` | `0 / 0 / 1,136` | `405,624 / 135,532` | `0` | `11.05% / 55.53%` | — | `118.68 / —` | `7.823 / 0.000 / 0.000` |
| `FR-FCFS` | `0` | `559,614` (`559,623`) | `545,667` | `280,539 / 9,344` | `130,998` | `28,488 / 2,903 / 1,466` | `961,347 / 143,943` | `2,301,820` | `-0.26% / 49.87%` | `98.29%` | `191.02 / 290.08` | `3.791 / 4.161 / 3.696` |
| | `1` | `558,304` (`558,313`) | `546,560` | `278,355 / 9,363` | `134,127` | `27,788 / 2,925 / 1,509` | `961,533 / 143,340` | `2,257,327` | `0.29% / 50.14%` | `98.29%` | `182.44 / 278.44` | `3.782 / 4.111 / 3.702` |
| | `2` | `558,715` (`558,723`) | `538,386` | `280,341 / 9,227` | `130,782` | `28,418 / 2,839 / 1,479` | `953,415 / 143,694` | `2,290,632` | `-0.35% / 49.82%` | `98.29%` | `190.73 / 293.23` | `3.785 / 4.104 / 3.647` |
| | `3` | `565,825` (`565,831`) | `540,928` | `283,096 / 9,255` | `133,963` | `28,596 / 2,846 / 1,498` | `961,475 / 145,284` | `2,285,762` | `-0.06% / 49.97%` | `98.29%` | `186.84 / 289.93` | `3.833 / 4.185 / 3.664` |
| `Batch` | `0` | `586,700` (`586,696`) | `720,896` | `292,481 / 16,819` | `116,611` | `41,447 / 4,178 / 2,029` | `1,155,883 / 151,709` | `3,281,581` | `0.30% / 50.15%` | `97.67%` | `269.09 / 273.38` | `3.027 / 2.927 / 3.719` |
| | `1` | `585,756` (`585,761`) | `720,896` | `291,550 / 16,899` | `115,913` | `41,141 / 4,365 / 2,059` | `1,155,485 / 151,172` | `3,312,343` | `0.45% / 50.23%` | `97.66%` | `270.99 / 274.75` | `3.022 / 2.906 / 3.719` |
| | `2` | `585,974` (`585,972`) | `720,896` | `291,535 / 17,023` | `117,615` | `40,862 / 4,521 / 2,007` | `1,155,323 / 151,545` | `3,320,314` | `0.50% / 50.25%` | `97.64%` | `267.90 / 272.35` | `3.023 / 2.905 / 3.719` |
| | `3` | `593,434` (`593,435`) | `720,896` | `294,751 / 16,955` | `120,171` | `40,715 / 4,483 / 2,041` | `1,161,105 / 153,226` | `3,271,960` | `0.66% / 50.33%` | `97.65%` | `262.38 / 270.43` | `3.061 / 2.966 / 3.719` |
| `ST-BLC` | `0` | `577,165` (`577,160`) | `524,288` | `278,815 / 8,192` | `120,475` | `23,573 / 8 / 1,783` | `952,479 / 148,969` | `2,051,807` | `3.38% / 51.69%` | `98.44%` | `228.06 / 36.70` | `4.097 / 3.921 / 3.721` |
| | `1` | `576,116` (`576,120`) | `524,288` | `278,268 / 8,192` | `120,217` | `23,515 / 15 / 1,757` | `951,970 / 148,438` | `2,066,210` | `3.40% / 51.70%` | `98.44%` | `227.02 / 36.68` | `4.089 / 3.895 / 3.721` |
| | `2` | `576,335` (`576,333`) | `524,288` | `278,270 / 8,192` | `120,132` | `23,538 / 13 / 1,755` | `951,805 / 148,816` | `2,058,361` | `3.43% / 51.72%` | `98.44%` | `227.86 / 36.71` | `4.091 / 3.917 / 3.721` |
| | `3` | `583,728` (`583,730`) | `524,288` | `281,701 / 8,192` | `122,732` | `23,567 / 9 / 1,749` | `957,594 / 150,424` | `2,048,626` | `3.48% / 51.74%` | `98.44%` | `233.43 / 36.63` | `4.143 / 3.969 / 3.721` |
| `AT-BLC` | `0` | `557,416` (`557,416`) | `524,288` | `261,166 / 8,192` | `145,734` | `22,573 / 286 / 1,741` | `938,048 / 143,656` | `1,964,535` | `6.29% / 53.15%` | `98.44%` | `222.43 / 33.51` | `3.983 / 2.871 / 3.747` |
| | `1` | `556,287` (`556,289`) | `524,288` | `260,376 / 8,192` | `145,159` | `22,608 / 276 / 1,754` | `937,553 / 143,024` | `1,978,208` | `6.39% / 53.19%` | `98.44%` | `220.05 / 33.54` | `3.975 / 2.873 / 3.747` |
| | `2` | `556,418` (`556,418`) | `524,288` | `260,729 / 8,192` | `145,755` | `22,492 / 293 / 1,737` | `937,334 / 143,372` | `1,970,932` | `6.28% / 53.14%` | `98.44%` | `215.02 / 33.53` | `3.976 / 2.878 / 3.747` |
| | `3` | `563,803` (`563,808`) | `524,288` | `264,252 / 8,192` | `148,181` | `22,700 / 261 / 1,720` | `943,159 / 144,937` | `1,963,268` | `6.26% / 53.13%` | `98.44%` | `226.58 / 33.51` | `4.029 / 2.942 / 3.747` |
| **`E-BLC`** | `0` | `560,728` (`560,723`) | `524,288` | `261,691 / 8,192` | `142,070` | `23,062 / 151 / 1,718` | `940,864 / 144,147` | `2,000,345` | `6.66% / 53.33%` | `98.44%` | `220.76 / 33.54` | `4.030 / 3.000 / 3.768` |
| | `1` | `559,452` (`559,458`) | `524,288` | `261,193 / 8,192` | `141,712` | `22,939 / 181 / 1,753` | `940,202 / 143,544` | `2,013,749` | `6.63% / 53.31%` | `98.44%` | `218.64 / 33.53` | `4.021 / 3.003 / 3.768` |
| | `2` | `559,872` (`559,871`) | `524,288` | `261,612 / 8,192` | `142,046` | `23,083 / 146 / 1,741` | `940,227 / 143,932` | `1,999,103` | `6.55% / 53.27%` | `98.44%` | `227.28 / 33.47` | `4.024 / 3.008 / 3.768` |
| | `3` | `566,974` (`566,978`) | `524,288` | `265,053 / 8,192` | `145,456` | `22,940 / 196 / 1,729` | `945,786 / 145,480` | `1,984,563` | `6.50% / 53.25%` | `98.44%` | `226.29 / 33.55` | `4.075 / 3.050 / 3.768` |

### 4.2 `SPEC CPU2026` Per-Channel Breakdown (`Ch 0..Ch 3`, Mix-Averaged CSV)

Source: [`ramulator/results/spec2026/target2.15/per_channel_breakdown.csv`](../ramulator/results/spec2026/target2.15/per_channel_breakdown.csv).

| Policy | Ch | Host Reqs (`Host CAS`) | PIM Reqs | `ACT` / `PIM-ACT` | `PRE` | `Mode / Row / Ref PREA` | `RD` / `WR` | `PREA Stall Cycles` | Host Hit % (`64B Line / 32B Burst`) | PIM Hit % (`32B Req`) | HostLat / PIMLat (ns) | Host / Win / PIM BW (GB/s) |
| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Baseline` | `0` | `406,321` (`406,322`) | `0` | `29,522 / 0` | `21,502` | `0 / 0 / 753` | `299,226 / 107,096` | `0` | `85.70% / 92.85%` | — | `78.16 / —` | `8.736 / 0.000 / 0.000` |
| | `1` | `405,808` (`405,809`) | `0` | `29,224 / 0` | `21,335` | `0 / 0 / 753` | `298,730 / 107,080` | `0` | `85.83% / 92.91%` | — | `77.59 / —` | `8.724 / 0.000 / 0.000` |
| | `2` | `406,072` (`406,074`) | `0` | `29,384 / 0` | `21,380` | `0 / 0 / 753` | `298,996 / 107,078` | `0` | `85.75% / 92.87%` | — | `77.59 / —` | `8.731 / 0.000 / 0.000` |
| | `3` | `405,594` (`405,595`) | `0` | `29,152 / 0` | `21,296` | `0 / 0 / 753` | `298,494 / 107,102` | `0` | `85.90% / 92.95%` | — | `77.52 / —` | `8.718 / 0.000 / 0.000` |
| `FR-FCFS` | `0` | `444,442` (`444,442`) | `422,720` | `63,360 / 7,148` | `16,430` | `24,175 / 1,486 / 1,188` | `755,237 / 111,926` | `1,799,222` | `72.37% / 86.19%` | `98.31%` | `146.68 / 222.70` | `4.016 / 3.078 / 3.843` |
| | `1` | `444,352` (`444,356`) | `422,229` | `62,686 / 7,152` | `16,594` | `23,632 / 1,492 / 1,199` | `754,672 / 111,912` | `1,776,981` | `72.61% / 86.31%` | `98.31%` | `144.25 / 220.56` | `4.015 / 3.011 / 3.840` |
| | `2` | `444,460` (`444,460`) | `420,864` | `63,100 / 7,132` | `16,508` | `23,952 / 1,510 / 1,196` | `753,412 / 111,912` | `1,791,694` | `72.46% / 86.23%` | `98.31%` | `143.81 / 221.33` | `4.016 / 3.032 / 3.830` |
| | `3` | `444,386` (`444,388`) | `420,640` | `62,826 / 7,132` | `16,554` | `23,818 / 1,502 / 1,183` | `753,093 / 111,934` | `1,786,804` | `72.57% / 86.28%` | `98.31%` | `145.19 / 222.48` | `4.015 / 3.036 / 3.828` |
| `Batch` | `0` | `443,590` (`443,590`) | `425,984` | `58,242 / 9,290` | `15,773` | `24,277 / 1,624 / 1,252` | `757,309 / 112,266` | `1,765,770` | `74.45% / 87.23%` | `97.84%` | `167.77 / 223.49` | `3.903 / 2.802 / 3.765` |
| | `1` | `443,501` (`443,502`) | `425,984` | `58,334 / 9,240` | `15,844` | `24,276 / 1,578 / 1,231` | `757,242 / 112,244` | `1,763,438` | `74.36% / 87.18%` | `97.84%` | `167.03 / 223.99` | `3.903 / 2.774 / 3.765` |
| | `2` | `443,594` (`443,596`) | `425,984` | `58,407 / 9,304` | `15,782` | `24,312 / 1,648 / 1,235` | `757,332 / 112,248` | `1,770,188` | `74.38% / 87.19%` | `97.83%` | `167.74 / 223.87` | `3.904 / 2.775 / 3.765` |
| | `3` | `443,522` (`443,524`) | `425,984` | `58,197 / 9,322` | `15,572` | `24,316 / 1,654 / 1,225` | `757,237 / 112,270` | `1,775,056` | `74.46% / 87.23%` | `97.83%` | `169.35 / 224.98` | `3.903 / 2.783 / 3.765` |
| `ST-BLC` | `0` | `444,149` (`444,149`) | `386,624` | `60,534 / 6,041` | `21,060` | `17,220 / 18 / 1,206` | `719,034 / 111,739` | `1,494,106` | `73.27% / 86.64%` | `98.44%` | `153.89 / 35.38` | `4.343 / 3.651 / 3.851` |
| | `1` | `444,042` (`444,043`) | `386,592` | `60,496 / 6,040` | `20,948` | `17,226 / 14 / 1,190` | `718,914 / 111,720` | `1,493,036` | `73.28% / 86.64%` | `98.44%` | `153.29 / 35.38` | `4.342 / 3.621 / 3.851` |
| | `2` | `444,150` (`444,151`) | `386,592` | `60,556 / 6,040` | `21,009` | `17,234 / 16 / 1,186` | `719,024 / 111,719` | `1,491,704` | `73.27% / 86.63%` | `98.44%` | `152.17 / 35.37` | `4.343 / 3.622 / 3.851` |
| | `3` | `444,069` (`444,071`) | `386,560` | `60,402 / 6,040` | `20,900` | `17,223 / 16 / 1,200` | `718,886 / 111,745` | `1,486,892` | `73.34% / 86.67%` | `98.44%` | `152.22 / 35.38` | `4.342 / 3.638 / 3.850` |
| `AT-BLC` | `0` | `443,522` (`443,522`) | `393,216` | `58,078 / 6,144` | `21,712` | `16,740 / 173 / 1,229` | `726,347 / 110,390` | `1,452,530` | `74.35% / 87.17%` | `98.44%` | `144.42 / 33.04` | `4.312 / 3.692 / 3.883` |
| | `1` | `443,416` (`443,416`) | `393,216` | `57,988 / 6,144` | `21,526` | `16,866 / 128 / 1,226` | `726,259 / 110,374` | `1,456,628` | `74.37% / 87.18%` | `98.44%` | `144.06 / 32.99` | `4.311 / 3.654 / 3.883` |
| | `2` | `443,525` (`443,526`) | `393,216` | `58,123 / 6,144` | `21,617` | `16,897 / 134 / 1,232` | `726,366 / 110,376` | `1,450,732` | `74.32% / 87.16%` | `98.44%` | `143.52 / 32.99` | `4.312 / 3.656 / 3.883` |
| | `3` | `443,446` (`443,447`) | `393,216` | `58,234 / 6,144` | `21,698` | `16,863 / 151 / 1,223` | `726,266 / 110,398` | `1,442,786` | `74.28% / 87.14%` | `98.44%` | `144.76 / 33.02` | `4.311 / 3.666 / 3.883` |
| **`E-BLC`** | `0` | `442,842` (`442,840`) | `393,216` | `57,587 / 6,144` | `20,690` | `17,120 / 68 / 1,207` | `725,674 / 110,382` | `1,486,224` | `74.52% / 87.26%` | `98.44%` | `150.37 / 32.98` | `4.337 / 3.757 / 3.910` |
| | `1` | `442,756` (`442,757`) | `393,216` | `57,508 / 6,144` | `20,654` | `17,118 / 76 / 1,220` | `725,610 / 110,363` | `1,476,184` | `74.56% / 87.28%` | `98.44%` | `145.25 / 32.96` | `4.336 / 3.702 / 3.910` |
| | `2` | `442,860` (`442,861`) | `393,216` | `57,600 / 6,144` | `20,830` | `17,117 / 78 / 1,210` | `725,713 / 110,364` | `1,487,390` | `74.53% / 87.27%` | `98.44%` | `145.90 / 33.02` | `4.337 / 3.708 / 3.910` |
| | `3` | `442,778` (`442,780`) | `393,216` | `57,773 / 6,144` | `20,866` | `17,073 / 90 / 1,212` | `725,612 / 110,384` | `1,476,130` | `74.45% / 87.23%` | `98.44%` | `146.80 / 33.03` | `4.336 / 3.741 / 3.910` |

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

### 5.2 Part B Mismatches (`Ramulator`, LPDDR5-PIM)

| Observed Mismatch | Primary Root Cause(s) | Quantitative Mechanism & Evidence |
| :--- | :--- | :--- |
| **`TCM` missing** | **Simulator Implementation** | Our fork implements `Baseline`, `FR-FCFS`, `Batch` (`PAR-BS`), `ST-BLC`, `AT-BLC`, and `E-BLC`. Thread Cluster Memory (`TCM`) is unimplemented. |
| **Absolute Host Slowdown, `Host BW`, and `PIM_Completion` differ from ComPASS Fig. 8 (`7.76×`–`10.75×` PIM gains vs. `non-PIM`, `50 ms` token budget)** | **Workload**, **Mapping**, & **Bus Abstraction** | ComPASS evaluates `SPEC CPU2017` + `GAPBS` with `GPT-3 6.7B` channel-wide `PIM-ACT` (`nRCD+1`, no DQ occupancy during MACs). Ramulator models JEDEC `LPDDR5-6400` (`RD` occupies DQ for `nBL = 8`) plus channel-wide `pim_scope = channel`, §5.1 row-boundary `PREA`, and `+4`-tick `PIM-ACT` (`699,394`-tick `PIM-Only`), periodic `pim_duty_cycle = 0.83` (`65,536` reqs/ch/job), and dynamic `2.15 × PIM-Only = 1,503,697`-tick QoS target. |
| **`AT-BLC` and `E-BLC` maintain comparable host slowdown to `FR-FCFS` while meeting PIM QoS and outperforming `Batch`** | **Workload** & **Scheduler Mechanics** | Under uniform `pim_scope = channel` and symmetric `32 B` burst quotas, `FR-FCFS` (`8` misses, `Max/Tgt = 1.283x`) and `Batch` (`11` misses, `Max/Tgt = 1.234x`) fail `SPEC2006` QoS (`15,066` and `16,519` PREAs/job), and both miss `1/2` mixes on `SPEC2026`. `AT-BLC` achieves **`0` misses** on both suites with comparable host slowdown to `FR-FCFS` on `SPEC2006` (`41.10%` vs. `41.31%`, `-0.21 pp`; `0.5301x` vs. `0.5171x` WS) and lower slowdown than both `FR-FCFS` (`13.46%` vs. `17.34%`) and `Batch` (`54.12%` / `20.72%`) on `SPEC2026`, while cutting PREAs/job to `11,436` / `11,307`. |
| **`ST-BLC` shows lower whole-run host slowdown (`37.65%`) than `AT-BLC` (`41.10%`) on `SPEC2006 (2.15x)` (vs. ComPASS reporting `AT-BLC` beating `ST-BLC`)** | **Scheduler Mechanics** & **Workload** | `ST-BLC` fixes `N = P = 64` (1:1 burst quota), which starves active PIM bandwidth on memory-intensive `SPEC2006` (`15.87 GB/s` vs. `19.79 GB/s`) and **misses all `8` PIM jobs (`Max/Tgt = 1.133x`)**. `AT-BLC` dynamically lowers `N` toward `16–32` to pace to ComPASS's `0.90T` safety target, eliminating all misses (`Max/Tgt = 0.911x`, `0` misses) and finishing the 16-core run in `96,935` fewer `Total_Cycles` (`14.33M` vs. `14.43M`). When `N = 64` is SLA-feasible (`3.0x` target: `32.62%` vs. `32.72%`) or on `SPEC2026` (`13.46%` vs. `14.02%`), `AT-BLC` matches or beats `ST-BLC` on host throughput as well. |
| **Per-job extra host cycles (`~896K–906K` on `SPEC2006`; `~941K–954K` on `SPEC2026`) exceed `PIM-Only` (`699,394` ticks) under channel-wide `P = 64`** | **Architectural Difference** & **Mode-Switch `PREA` Overhead** | Strict channel-wide `Command::PREA` at `P = 64` turns incurs `90,373`–`92,024` (`SPEC2006`) and `67,366`–`68,427` (`SPEC2026`) mode `PREA`s (`~5.8M–8.0M` `PREA_Stall_Cycles`), motivating Section 4 rank/BG isolation and `PREA` lookahead. See [`docs/modeling_decisions_for_review.md`](./modeling_decisions_for_review.md) for the complete `2.15x` vs. `3.0x` sensitivity breakdown. |
| **CPU:DRAM clock ratio fixed at `1:1` (`3.20 GHz` CPU vs. ComPASS `2.4 GHz` CPU) & `LPDDR5_8Gb_x16` default vs. `12Gb`** | **Timing Assumption** & **Architectural Difference** | `tCK_sim = 0.3125 ns` (`WCK = 3200 MHz`, `CK = 800 MHz`) with `cpu_tick:mem_tick = 1:1` (`3.20 GHz` CPU) rather than the paper's `2.4 GHz` CPU (`3:1` relative to `800 MHz` CK). `LPDDR5_8Gb_x16` (`1<<15` rows = `8,589,934,592` B = `8.00 GiB`) is active default per TA instruction while `LPDDR5_12Gb_x16` (`49,152` rows, `tRFCab=280 ns`, `tRFCpb=140 ns`) and `nPBR2PBR=288`, `nPBR2ACT=24` remain supported. |
