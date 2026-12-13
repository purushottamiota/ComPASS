# Section 3: ComPASS Baseline & Modeling Correction Report (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC`)

This document captures the verified ComPASS Evaluation Baseline & Modeling Corrections on branch `modelling_correction` across **all 6 configurations (`Baseline`, `FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC`)**, incorporating all correctness, protocol, scheduler, accounting, and periodic PIM release fixes documented in [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md) inside [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp), [`LPDDR5.h`](../ramulator/src/LPDDR5.h), [`Request.h`](../ramulator/src/Request.h), [`Memory.h`](../ramulator/src/Memory.h), [`Main.cpp`](../ramulator/src/Main.cpp), [`Controller.h`](../ramulator/src/Controller.h), and [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg):
- **Simulator Correctness Fixes:** Per-`Trace` writeback state (`has_write`/`write_addr`/`line_num`); `LPDDR5_8Gb_x16` row geometry fixed to `1<<15` (`8,589,934,592` B = `8.00 GiB`); synchronized `64 B` split read callbacks (`b0` + `b1`); per-core window instruction snapshots capped at `expected_limit_insts`.
- **Uniform `PIM-ACT` + Row-Boundary `PREA` & Substrate 1:** Enforced ComPASS §4.1/§5.1 row-boundary `Command::PREA` (`PIM_Row_PREAs`) + `+4`-tick (`+1 CK = 1.25 ns`) `PIM-ACT` `tRCD` decode penalty uniformly across ALL policies, retaining bank-group mode tracking (`bg_in_pim_mode`, `4 BG x 4 banks/rank`) for Section 4 extensions.
- **Table 2 Queues, Scheduler & Periodic Duty Cycle Fixes:** Restored `readq/writeq = 64/64`, `pim_q = 2`, `batch_size = 64`, `N = 64 [16, 128]`, `P = 64`, `d = 8`, `λ = 0.01`; removed the `128`-tick anti-starvation ping-pong in `FR-FCFS`/`Batch`; added `actq`-aware drain-only guards, `(type, line)` pairing (`is_line_first_half`), `altq` fallback on `write_mode`, `last_ref_epoch` reset, `rem_host <= 4` switch guard, `pim_duty_cycle = 0.83` periodic PIM release with unconstrained `pim_idle` host execution, accurate `prea_stall_cycles`, and fractional-job `PerJob_Extra_Cyc`.
- **Dynamic QoS Scaling:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py) sets `pim_target_time` dynamically to **`2.15 × PIM-Only` = `1,501,571` ticks** (`0.4692 ms` vs. `698,405`-tick `PIM-Only`).

> **Anchor Policies:** **Adaptive Throughput Balancer (`AT-BLC`, `N ∈ [16, 128]`, `P = 64`, `d = 8`, `λ = 0.01`, fixed `0.90T`)** and **Elastic Balancer (`E-BLC`)** both achieve `0` missed PIM jobs across `SPEC CPU2006` and `SPEC CPU2026`. For the complete bug-by-bug root-cause log, see [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md); for the full consolidated catalog of active modeling decisions and open review hypotheses (especially regarding `SPEC CPU2006`), see [`docs/modeling_decisions_for_review.md`](./modeling_decisions_for_review.md).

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
  - Periodic PIM job release `pim_streaming = on`, `pim_duty_cycle = 0.83` (`65,536` requests/channel per job = `262,144` total = `8 MiB` per job), dynamic QoS target = **`2.15 × PIM-Only` = `1,501,571` ticks** (`0.4692 ms`), `PIM-Only` reference = **`698,405` ticks** (`0.2183 ms`, `PIMLat = 127.21 ns`, `Active PIM BW = 38.44 GB/s`, `PIM_ACT = 4,096`, `PIMRowPREA = 3,668`, `Refresh PREA = 420`, `RD = 262,144`, `PREA_Stall_Cycles = 321,524`).

### 2.1 SPEC CPU2006 (`16`-Core Mix)

Source: [`ramulator/results/compass_evaluation_metrics.csv`](../ramulator/results/compass_evaluation_metrics.csv) and [`ramulator/results/summary_table.txt`](../ramulator/results/summary_table.txt). Traces: `core0_mcf` through `core15_xalancbmk`.

| Scheduling Policy | Host IPC | Host Slowdown | Win Slow (`j>=1`) | Job0 Win Slow | Iso Slow | Wt Spd | HostLat (ns) | PIMLat (ns) | ActPIM BW (GB/s) | Mode PREAs | PIM Start (ticks) | Job0 Comp (ticks) | Steady Mean (ticks) | Max Job (ticks) | Jobs / Missed | Max / Tgt |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `13.5963` | `0.00%` | `0.00%` | `0.00%` | `0.00%` | `1.0000x` | `117.04` | — | — | `0` | — | — | — | — | — | — |
| **`FR-FCFS` (Shared Q)** | `9.8547` | `27.52%` | `8.71%` | `24.62%` | `47.14%` | `0.6772x` | `169.79` | `287.28` | `14.962` | `55,724` | `548,117` | `1,671,263` | `1,794,065` | `1,839,248` | `6.00 / 6` (`True`) | `1.225x` |
| **`Batch` (`PAR-BS, 64`)** | `10.0088` | `26.39%` | `9.58%` | `21.57%` | `46.63%` | `0.6821x` | `170.14` | `288.71` | `14.942` | `55,735` | `548,117` | `1,715,425` | `1,796,501` | `1,847,475` | `6.00 / 6` (`True`) | `1.230x` |
| **`ST-BLC` (`N=64, P=64`)** | `9.7757` | `28.10%` | `24.58%` | `16.66%` | `46.65%` | `0.6579x` | `184.62` | `45.57` | `10.213` | `35,029` | `548,117` | `2,623,301` | `2,628,394` | `2,656,985` | `4.00 / 4` (`True`) | `1.769x` |
| **`AT-BLC` (Adaptive)** | **`8.1164`** | **`40.30%`** | **`26.67%`** | **`43.13%`** | **`56.89%`** | **`0.5393x`** | **`227.15`** | **`33.52`** | **`19.779`** | **`61,940`** | **`548,117`** | **`1,361,386`** | **`1,357,167`** | **`1,363,819`** | **`8.00 / 0`** (`False`) | **`0.908x`** |
| **`E-BLC` (Elastic)** | **`8.2208`** | **`39.54%`** | **`24.80%`** | **`42.72%`** | **`56.74%`** | **`0.5471x`** | **`225.34`** | **`33.51`** | **`19.834`** | **`62,113`** | **`548,117`** | **`1,366,951`** | **`1,353,404`** | **`1,366,951`** | **`8.00 / 0`** (`False`) | **`0.910x`** |

### 2.2 `SPEC CPU2026` (`26` Traces Averaged Across `2 × 16`-Core Mixes)

Source: [`ramulator/results/spec2026/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/compass_evaluation_metrics.csv) and [`ramulator/results/spec2026/per_mix_summary.csv`](../ramulator/results/spec2026/per_mix_summary.csv) (`Mix 0`: `706.stockfish_r..737.gmsh_r`; `Mix 1`: `748.flightdm_r..782.lbm_r` + 6 evenly sampled padding traces from `Mix 0`).

| Scheduling Policy | Host IPC (Avg) | Host Slowdown | Win Slow (`j>=1`) | Job0 Win Slow | Iso Slow | Wt Spd | HostLat (ns) | PIMLat (ns) | ActPIM BW (GB/s) | Mode PREAs | PIM Start (ticks) | Job0 Comp (ticks) | Steady Mean (ticks) | Max Job (ticks) | Jobs / Missed | Max / Tgt |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `41.7103` | `0.00%` | `0.00%` | `0.00%` | `0.00%` | `1.0000x` | `77.72` | — | — | `0` | — | — | — | — | — | — |
| **`FR-FCFS` (Shared Q)** | `36.4385` | `12.69%` | `52.02%` | `11.41%` | `57.87%` | `0.8254x` | `114.76` | `195.03` | `23.234` | `31,518` | `147,364` | `1,086,244` | `1,164,132` | `1,355,254` | `4.50 / 0` (`0/2`) | `0.903x` |
| **`Batch` (`PAR-BS, 64`)** | `36.4462` | `12.68%` | `47.88%` | `11.41%` | `57.87%` | `0.8257x` | `115.07` | `203.08` | `22.021` | `33,370` | `147,364` | `1,086,244` | `1,232,169` | `1,468,221` | `4.50 / 0` (`0/2`) | `0.978x` |
| **`ST-BLC` (`N=64, P=64`)** | `36.8028` | `11.77%` | `N/A` | `8.66%` | `58.31%` | `0.8276x` | `123.94` | `38.98` | `12.867` | `32,071` | `147,364` | `1,258,065` | `2,120,532` | `2,503,047` | `4.00 / 5` (`2/2`) | `1.667x` |
| **`AT-BLC` (Adaptive)** | `36.6201` | `12.24%` | `58.46%` | `8.98%` | `58.34%` | `0.8160x` | `146.50` | `32.94` | `20.517` | `44,881` | `147,364` | `1,244,086` | `1,309,464` | `1,365,823` | `6.00 / 0` (`0/2`) | `0.910x` |
| **`E-BLC` (Elastic)** | **`36.9727`** | **`11.41%`** | `59.69%` | **`8.28%`** | `58.21%` | **`0.8285x`** | **`137.94`** | **`33.07`** | **`19.830`** | **`42,040`** | **`147,364`** | **`1,251,006`** | **`1,353,714`** | **`1,360,944`** | **`5.00 / 0`** (`0/2`) | **`0.906x`** |

**Per-Mix Breakdown (`SPEC CPU2026`):**
- **Mix 0** (`Baseline` IPC `38.3496`, HostLat `88.91 ns`, `PIM_Start = 127,482`): `FR-FCFS` `33.2161` (`13.39%` slow, `5` jobs, MaxJob `1,355,254`), `Batch` `33.2305` (`13.35%`, `5` jobs, MaxJob `1,468,221`), `ST-BLC` `33.8397` (`11.76%`, MaxJob `2,503,047` — `3` misses), `AT-BLC` `33.5020` (`12.64%`, `7` jobs, MaxJob `1,365,823` — `0` misses), **`E-BLC`** **`33.7375`** (**`12.03%`**, `6` jobs, MaxJob **`1,360,944`**, **`0` misses**).
- **Mix 1** (`Baseline` IPC `45.0711`, HostLat `66.52 ns`, `PIM_Start = 167,245`): `FR-FCFS` `39.6609` (`12.00%` slow, `4` jobs, MaxJob `1,138,759`), `Batch` `39.6618` (`12.00%`, `4` jobs, MaxJob `1,220,448`), `ST-BLC` `39.7660` (`11.77%`, MaxJob `2,340,719` — `2` misses; steady `Job 1` finishes past Baseline `3,987,173` cycles, hence steady `WinSlow = N/A`), `AT-BLC` `39.7382` (`11.83%`, `5` jobs, MaxJob `1,363,714` — `0` misses), **`E-BLC`** **`40.2079`** (**`10.79%`**, `4` jobs, MaxJob **`1,360,499`**, **`0` misses**).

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
| **`PIM-Only`** | `0` | `4,096` | `0` | `0` | `3,668` | `420` | `262,144` | `0` | `321,524` |
| **`Baseline`** | `952,921` | `0` | `885,322` | `0` | `0` | `4,544` | `1,609,221` | `538,252` | `0` |
| **`FR-FCFS`** | `1,070,737` | `29,261` | `747,536` | `55,724` | `2,578` | `6,652` | `3,219,968` | `566,267` | `3,715,995` |
| **`Batch`** | `1,070,803` | `29,248` | `746,525` | `55,735` | `2,500` | `6,685` | `3,216,636` | `565,233` | `3,704,555` |
| **`ST-BLC`** | `1,053,768` | `18,333` | `750,852` | `35,029` | `44` | `7,298` | `2,850,801` | `582,632` | `3,532,153` |
| **`AT-BLC`** | `1,027,202` | `32,768` | `708,234` | `61,940` | `501` | `8,785` | `3,767,641` | `576,044` | `5,958,336` |
| **`E-BLC`** | `1,011,346` | `32,768` | `690,137` | `62,113` | `385` | `8,732` | `3,759,547` | `569,991` | `5,978,683` |

#### B. `SPEC CPU2026` (`Mix 0` & `Mix 1` Aggregate Across Channels `0..3`)

| Mix / Policy | `ACT` | `PIM-ACT` | `PRE` | `Mode PREA` | `PIM-Row PREA` | `Ref PREA` | `RD` | `WR` | `PREA Stall Cycles` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Mix0 / Baseline`** | `152,143` | `0` | `113,405` | `0` | `0` | `3,472` | `1,474,854` | `520,626` | `0` |
| **`Mix0 / FR-FCFS`** | `206,537` | `23,899` | `108,278` | `37,036` | `5,473` | `5,567` | `2,891,178` | `542,508` | `2,905,878` |
| **`Mix0 / Batch`** | `208,594` | `24,371` | `105,999` | `39,990` | `4,272` | `5,610` | `2,894,918` | `541,066` | `3,030,668` |
| **`Mix0 / ST-BLC`** | `248,143` | `17,967` | `132,494` | `34,441` | `59` | `6,236` | `2,760,810` | `548,318` | `3,287,842` |
| **`Mix0 / AT-BLC`** | `271,126` | `28,672` | `133,419` | `53,437` | `846` | `7,523` | `3,489,284` | `546,822` | `5,218,608` |
| **`Mix0 / E-BLC`** | `255,372` | `26,042` | `125,626` | `49,215` | `429` | `6,986` | `3,300,284` | `546,544` | `4,924,929` |
| **`Mix1 / Baseline`** | `82,422` | `0` | `57,622` | `0` | `0` | `2,552` | `916,035` | `336,084` | `0` |
| **`Mix1 / FR-FCFS`** | `107,542` | `18,157` | `49,590` | `25,999` | `4,935` | `4,130` | `2,024,817` | `336,084` | `2,280,875` |
| **`Mix1 / Batch`** | `107,980` | `18,278` | `48,813` | `26,751` | `4,595` | `4,124` | `2,024,797` | `336,084` | `2,314,399` |
| **`Mix1 / ST-BLC`** | `129,201` | `16,384` | `60,727` | `29,701` | `880` | `4,589` | `2,045,300` | `336,084` | `2,928,054` |
| **`Mix1 / AT-BLC`** | `135,480` | `20,480` | `62,332` | `36,325` | `1,507` | `5,089` | `2,315,909` | `336,084` | `3,671,699` |
| **`Mix1 / E-BLC`** | `132,208` | `19,178` | `60,261` | `34,866` | `990` | `4,889` | `2,230,780` | `336,084` | `3,550,839` |

---

## 4. Per-Channel Behavior (`Ch 0` – `Ch 3`) & Interleaving Verification

All host and PIM traffic is balanced across channels (~`25.0%` per channel) under `RoBaRaCoCh` with `addr_map_fix = on`:

### 4.1 `SPEC CPU2006` Per-Channel Breakdown (`Ch 0..Ch 3`)

Source: [`ramulator/results/per_channel_breakdown.csv`](../ramulator/results/per_channel_breakdown.csv).

| Policy | Ch | Host Reqs (`Win Host`) | PIM Reqs | `ACT` / `PIM-ACT` | `PRE` | `Mode / Row / Ref PREA` | `RD` / `WR` | `PREA Stall Cycles` | PIM Hit % | HostLat / PIMLat (ns) | Host / Win / PIM BW (GB/s) |
| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Baseline` | `0` | `536,404` (`0`) | `0` | `238,064 / 0` | `221,119` | `0 / 0 / 1,136` | `401,770 / 134,631` | `0` | — | `116.74 / —` | `7.754 / 0.000 / 0.000` |
| | `1` | `534,979` (`0`) | `0` | `236,984 / 0` | `220,037` | `0 / 0 / 1,136` | `401,079 / 133,906` | `0` | — | `116.50 / —` | `7.733 / 0.000 / 0.000` |
| | `2` | `534,941` (`0`) | `0` | `237,196 / 0` | `220,318` | `0 / 0 / 1,136` | `400,748 / 134,183` | `0` | — | `116.25 / —` | `7.733 / 0.000 / 0.000` |
| | `3` | `541,152` (`0`) | `0` | `240,677 / 0` | `223,848` | `0 / 0 / 1,136` | `405,624 / 135,532` | `0` | — | `118.68 / —` | `7.823 / 0.000 / 0.000` |
| `FR-FCFS` | `0` | `550,711` (`80,597`) | `394,771` | `267,820 / 7,290` | `187,287` | `13,890 / 626 / 1,666` | `803,926 / 141,559` | `920,240` | `98.15%` | `169.60 / 286.54` | `5.160 / 5.050 / 3.699` |
| | `1` | `549,235` (`79,576`) | `395,544` | `266,342 / 7,355` | `185,674` | `14,041 / 658 / 1,649` | `803,961 / 140,832` | `938,890` | `98.14%` | `169.89 / 285.27` | `5.146 / 5.023 / 3.706` |
| | `2` | `549,399` (`81,068`) | `395,392` | `266,619 / 7,298` | `186,130` | `13,842 / 663 / 1,678` | `803,628 / 141,160` | `926,881` | `98.16%` | `168.85 / 286.25` | `5.147 / 5.051 / 3.705` |
| | `3` | `556,609` (`84,132`) | `394,560` | `269,956 / 7,318` | `188,445` | `13,951 / 631 / 1,659` | `808,453 / 142,716` | `929,984` | `98.15%` | `170.79 / 291.07` | `5.215 / 5.155 / 3.697` |
| `Batch` | `0` | `550,209` (`82,865`) | `394,365` | `267,296 / 7,323` | `186,707` | `13,864 / 667 / 1,683` | `803,291 / 141,281` | `926,685` | `98.14%` | `169.94 / 287.89` | `5.161 / 5.105 / 3.699` |
| | `1` | `548,800` (`81,413`) | `395,008` | `266,503 / 7,325` | `185,647` | `13,924 / 626 / 1,672` | `803,253 / 140,562` | `925,683` | `98.15%` | `170.04 / 286.92` | `5.148 / 5.081 / 3.705` |
| | `2` | `548,970` (`82,123`) | `394,752` | `266,795 / 7,290` | `185,731` | `13,939 / 603 / 1,672` | `802,807 / 140,916` | `928,269` | `98.15%` | `169.29 / 287.52` | `5.149 / 5.103 / 3.703` |
| | `3` | `556,201` (`87,986`) | `393,548` | `270,209 / 7,310` | `188,440` | `14,008 / 604 / 1,658` | `807,285 / 142,474` | `923,918` | `98.14%` | `171.25 / 292.53` | `5.217 / 5.252 / 3.691` |
| `ST-BLC` | `0` | `564,060` (`125,998`) | `292,992` | `263,523 / 4,578` | `187,870` | `8,755 / 10 / 1,819` | `711,450 / 145,598` | `886,583` | `98.44%` | `183.97 / 45.60` | `4.931 / 4.947 / 2.561` |
| | `1` | `562,883` (`125,476`) | `293,312` | `262,352 / 4,583` | `186,744` | `8,748 / 11 / 1,824` | `711,216 / 144,984` | `881,639` | `98.44%` | `182.44 / 45.57` | `4.921 / 4.935 / 2.564` |
| | `2` | `562,910` (`126,894`) | `292,425` | `262,258 / 4,570` | `186,636` | `8,726 / 15 / 1,824` | `710,082 / 145,265` | `880,127` | `98.44%` | `183.82 / 45.65` | `4.921 / 4.953 / 2.556` |
| | `3` | `570,302` (`127,165`) | `294,528` | `265,635 / 4,602` | `189,602` | `8,800 / 8 / 1,831` | `718,053 / 146,785` | `883,804` | `98.44%` | `188.21 / 45.47` | `4.985 / 5.021 / 2.575` |
| `AT-BLC` | `0` | `560,515` (`38,440`) | `524,288` | `256,409 / 8,192` | `176,812` | `15,447 / 140 / 2,198` | `940,912 / 143,892` | `1,491,492` | `98.44%` | `226.23 / 33.52` | `4.026 / 2.927 / 3.766` |
| | `1` | `559,465` (`39,097`) | `524,288` | `255,750 / 8,192` | `176,127` | `15,495 / 123 / 2,180` | `940,453 / 143,306` | `1,485,273` | `98.44%` | `223.07 / 33.56` | `4.018 / 2.941 / 3.766` |
| | `2` | `559,600` (`39,044`) | `524,288` | `255,787 / 8,192` | `176,095` | `15,492 / 115 / 2,209` | `940,250 / 143,639` | `1,493,891` | `98.44%` | `227.48 / 33.47` | `4.019 / 2.938 / 3.766` |
| | `3` | `566,938` (`39,568`) | `524,288` | `259,256 / 8,192` | `179,200` | `15,506 / 123 / 2,198` | `946,026 / 145,207` | `1,487,680` | `98.44%` | `231.78 / 33.51` | `4.072 / 2.988 / 3.766` |
| **`E-BLC`** | `0` | `556,971` (`39,442`) | `524,288` | `252,653 / 8,192` | `172,352` | `15,545 / 93 / 2,176` | `938,866 / 142,379` | `1,490,385` | `98.44%` | `225.28 / 33.50` | `4.045 / 3.017 / 3.808` |
| | `1` | `555,856` (`39,675`) | `524,288` | `251,424 / 8,192` | `171,189` | `15,496 / 106 / 2,188` | `938,399 / 141,754` | `1,490,107` | `98.44%` | `223.98 / 33.50` | `4.037 / 3.021 / 3.808` |
| | `2` | `556,128` (`39,977`) | `524,288` | `251,815 / 8,192` | `171,786` | `15,531 / 95 / 2,183` | `938,254 / 142,159` | `1,515,394` | `98.44%` | `223.59 / 33.51` | `4.039 / 3.024 / 3.808` |
| | `3` | `563,443` (`41,140`) | `524,288` | `255,454 / 8,192` | `174,810` | `15,541 / 91 / 2,185` | `944,028 / 143,699` | `1,482,797` | `98.44%` | `228.46 / 33.51` | `4.092 / 3.082 / 3.808` |

### 4.2 `SPEC CPU2026` Per-Channel Breakdown (`Ch 0..Ch 3`, Mix-Averaged CSV)

Source: [`ramulator/results/spec2026/per_channel_breakdown.csv`](../ramulator/results/spec2026/per_channel_breakdown.csv).

| Policy | Ch | Host Reqs (`Win Host`) | PIM Reqs | `ACT` / `PIM-ACT` | `PRE` | `Mode / Row / Ref PREA` | `RD` / `WR` | `PREA Stall Cycles` | PIM Hit % | HostLat / PIMLat (ns) | Host / Win / PIM BW (GB/s) |
| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Baseline` | `0` | `406,321` (`0`) | `0` | `29,522 / 0` | `21,502` | `0 / 0 / 753` | `299,226 / 107,096` | `0` | — | `78.16 / —` | `8.736 / 0.000 / 0.000` |
| | `1` | `405,808` (`0`) | `0` | `29,224 / 0` | `21,335` | `0 / 0 / 753` | `298,730 / 107,080` | `0` | — | `77.59 / —` | `8.724 / 0.000 / 0.000` |
| | `2` | `406,072` (`0`) | `0` | `29,384 / 0` | `21,380` | `0 / 0 / 753` | `298,996 / 107,078` | `0` | — | `77.59 / —` | `8.731 / 0.000 / 0.000` |
| | `3` | `405,594` (`0`) | `0` | `29,152 / 0` | `21,296` | `0 / 0 / 753` | `298,494 / 107,102` | `0` | — | `77.52 / —` | `8.718 / 0.000 / 0.000` |
| `FR-FCFS` | `0` | `428,497` (`41,642`) | `295,936` | `39,274 / 5,254` | `19,836` | `7,803 / 1,332 / 1,216` | `614,603 / 109,830` | `641,229` | `98.23%` | `114.62 / 194.54` | `5.474 / 3.891 / 3.850` |
| | `1` | `428,282` (`41,256`) | `295,904` | `39,275 / 5,246` | `19,694` | `7,942 / 1,275 / 1,208` | `614,367 / 109,820` | `648,946` | `98.24%` | `115.15 / 195.43` | `5.472 / 3.863 / 3.850` |
| | `2` | `428,429` (`40,928`) | `295,904` | `39,284 / 5,266` | `19,698` | `7,904 / 1,294 / 1,220` | `614,521 / 109,814` | `653,550` | `98.23%` | `114.58 / 195.01` | `5.473 / 3.848 / 3.850` |
| | `3` | `428,370` (`41,446`) | `295,968` | `39,206 / 5,262` | `19,707` | `7,868 / 1,303 / 1,206` | `614,506 / 109,832` | `649,651` | `98.23%` | `114.70 / 195.15` | `5.472 / 3.879 / 3.851` |
| `Batch` | `0` | `428,470` (`41,642`) | `296,288` | `39,618 / 5,339` | `19,411` | `8,290 / 1,139 / 1,218` | `615,108 / 109,650` | `666,113` | `98.21%` | `115.53 / 203.19` | `5.475 / 3.891 / 3.856` |
| | `1` | `428,260` (`41,256`) | `296,209` | `39,620 / 5,328` | `19,436` | `8,348 / 1,097 / 1,220` | `614,840 / 109,634` | `667,809` | `98.21%` | `115.12 / 203.13` | `5.473 / 3.863 / 3.856` |
| | `2` | `428,409` (`40,928`) | `296,216` | `39,457 / 5,334` | `19,280` | `8,336 / 1,110 / 1,212` | `614,992 / 109,638` | `666,232` | `98.21%` | `114.65 / 202.74` | `5.475 / 3.848 / 3.856` |
| | `3` | `428,346` (`41,446`) | `296,224` | `39,592 / 5,322` | `19,280` | `8,396 / 1,088 / 1,218` | `614,918 / 109,654` | `672,380` | `98.21%` | `114.97 / 203.25` | `5.474 / 3.879 / 3.856` |
| `ST-BLC` | `0` | `436,575` (`51,034`) | `274,720` | `47,291 / 4,292` | `24,164` | `8,002 / 122 / 1,356` | `600,736 / 110,558` | `770,699` | `98.44%` | `124.86 / 39.02` | `5.052 / 4.068 / 3.272` |
| | `1` | `436,414` (`50,309`) | `274,944` | `47,196 / 4,296` | `24,180` | `8,031 / 115 / 1,350` | `600,818 / 110,540` | `778,534` | `98.44%` | `123.53 / 38.97` | `5.050 / 4.032 / 3.274` |
| | `2` | `436,561` (`50,145`) | `274,880` | `47,120 / 4,295` | `24,140` | `8,014 / 120 / 1,352` | `600,900 / 110,540` | `780,956` | `98.44%` | `124.05 / 38.95` | `5.052 / 4.030 / 3.274` |
| | `3` | `436,475` (`50,796`) | `274,688` | `47,064 / 4,292` | `24,127` | `8,024 / 112 / 1,355` | `600,600 / 110,562` | `777,760` | `98.44%` | `123.32 / 38.98` | `5.051 / 4.053 / 3.272` |
| `AT-BLC` | `0` | `442,840` (`49,166`) | `393,216` | `50,782 / 6,144` | `24,520` | `11,227 / 288 / 1,578` | `725,686 / 110,370` | `1,108,580` | `98.44%` | `146.99 / 32.93` | `4.374 / 3.978 / 3.943` |
| | `1` | `442,735` (`48,419`) | `393,216` | `50,839 / 6,144` | `24,402` | `11,238 / 288 / 1,573` | `725,598 / 110,354` | `1,110,572` | `98.44%` | `144.32 / 32.96` | `4.373 / 3.941 / 3.943` |
| | `2` | `442,838` (`48,064`) | `393,216` | `50,742 / 6,144` | `24,368` | `11,192 / 310 / 1,581` | `725,702 / 110,354` | `1,109,552` | `98.44%` | `146.78 / 32.93` | `4.374 / 3.937 / 3.943` |
| | `3` | `442,768` (`48,845`) | `393,216` | `50,940 / 6,144` | `24,586` | `11,224 / 291 / 1,574` | `725,610 / 110,376` | `1,116,448` | `98.44%` | `147.89 / 32.94` | `4.373 / 3.963 / 3.943` |
| **`E-BLC`** | `0` | `440,127` (`50,328`) | `361,664` | `48,535 / 5,654` | `23,330` | `10,534 / 172 / 1,482` | `691,450 / 110,339` | `1,063,680` | `98.44%` | `138.86 / 33.08` | `4.619 / 4.080 / 3.856` |
| | `1` | `440,009` (`49,772`) | `361,486` | `48,404 / 5,650` | `23,196` | `10,491 / 183 / 1,485` | `691,176 / 110,323` | `1,056,314` | `98.44%` | `138.39 / 33.09` | `4.618 / 4.044 / 3.855` |
| | `2` | `440,106` (`49,616`) | `361,644` | `48,386 / 5,652` | `23,284` | `10,482 / 186 / 1,486` | `691,443 / 110,313` | `1,058,818` | `98.44%` | `136.39 / 33.07` | `4.619 / 4.047 / 3.856` |
| | `3` | `440,040` (`50,342`) | `361,760` | `48,464 / 5,653` | `23,134` | `10,534 / 169 / 1,486` | `691,462 / 110,339` | `1,059,071` | `98.44%` | `138.11 / 33.05` | `4.618 / 4.085 / 3.858` |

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
| **Absolute Host Slowdown, `Host BW`, and `PIM_Completion` differ from ComPASS Fig. 8 (`7.76×`–`10.75×` PIM gains vs. `non-PIM`, `50 ms` token budget)** | **Workload**, **Mapping**, & **Bus Abstraction** | ComPASS evaluates `SPEC CPU2017` + `GAPBS` with `GPT-3 6.7B` channel-wide `PIM-ACT` (`nRCD+1`, no DQ occupancy during MACs). Ramulator models JEDEC `LPDDR5-6400` (`RD` occupies DQ for `nBL = 8`) plus uniform §5.1 row-boundary `PREA` + `+4`-tick `PIM-ACT` (`698,405`-tick `PIM-Only`), periodic `pim_duty_cycle = 0.83` (`65,536` reqs/ch/job), and dynamic `2.15 × PIM-Only = 1,501,571`-tick QoS target. |
| **`FR-FCFS`, `Batch`, and `ST-BLC` fail QoS while `AT-BLC` and `E-BLC` achieve `0` missed jobs** | **Workload** & **Scheduler Mechanics** | On `SPEC2006` (`60.6%` standalone BW, `55.7%` row hits), `FR-FCFS`/`Batch` finish only `6` PIM jobs and miss `6/6` deadlines (`1.84M–1.85M > 1.50M` ticks), while `ST-BLC` misses `4/4` (`2.66M`). Both `AT-BLC` and `E-BLC` complete `8/8` jobs with `0` misses (`1.35M–1.37M`), and `E-BLC` wins `SPEC2026` outright (`11.41%` slowdown, `8.28%` `Job0` window slowdown, `0/2` misses). |
| **Per-job extra host cycles (`~877K–897K` on `SPEC2006`; `~895K–926K` on `SPEC2026`) exceed `PIM-Only` (`698,405` ticks) at `P = 64`** | **Architectural Difference** & **Mode-Switch `PREA` Overhead** | Strict rank-wide `Command::PREA` at `P = 64` turns incurs `61,940`–`62,113` (`SPEC2006`) and `42,040`–`44,881` (`SPEC2026`) mode `PREA`s (`~4.2M–6.0M` `PREA_Stall_Cycles`), motivating Section 4 BG-level isolation and `PREA` lookahead. For full open suspects & sensitivity questions under investigation, see [`docs/modeling_decisions_for_review.md`](./modeling_decisions_for_review.md). |
| **CPU:DRAM clock ratio fixed at `1:1` (`3.20 GHz` CPU vs. ComPASS `2.4 GHz` CPU) & `LPDDR5_8Gb_x16` default vs. `12Gb`** | **Timing Assumption** & **Architectural Difference** | `tCK_sim = 0.3125 ns` (`WCK = 3200 MHz`, `CK = 800 MHz`) with `cpu_tick:mem_tick = 1:1` (`3.20 GHz` CPU) rather than the paper's `2.4 GHz` CPU (`3:1` relative to `800 MHz` CK). `LPDDR5_8Gb_x16` (`1<<15` rows = `8,589,934,592` B = `8.00 GiB`) is active default per TA instruction while `LPDDR5_12Gb_x16` (`49,152` rows, `tRFCab=280 ns`, `tRFCpb=140 ns`) and `nPBR2PBR=288`, `nPBR2ACT=24` remain supported. |
