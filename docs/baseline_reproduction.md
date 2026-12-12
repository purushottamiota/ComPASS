# Section 3: Re-established ComPASS Baseline Report (Post-Fixes `#1`–`#5`)

This document completes **Section 3 ("Re-establish the Baseline after the Fixes")** of the ComPASS Extension Technical Work Plan after landing mandatory fixes `#1`–`#5` (`LPDDR5` timing/geometry calibration, `addr_map_fix` channel/bank-group interleaving, `#3` QoS completion tracking, `#4` unified `0.3125 ns` clock accounting, and `#5` AAO sensitivity calibration).

> **Frozen Baseline Anchor Policy:** Per Section 3 of the technical plan, **Adaptive Throughput Balancer (`AT-BLC`, `N ∈ [16, 128]`, `P = 64`, `d = 8`, `λ = 0.01`)** (alongside the pre-upgrade **`E-BLC`** snapshot) is frozen at the baseline numbers below. All future Week 3–4 algorithmic modifications (bank-group/channel aware scheduling, PREA-aware lookahead, slack-aware control, clock-ratio sweeps) must be evaluated against this fixed baseline.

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

Metrics below are extracted directly from the post-fix (`#1`–`#4` + `LPDDR5`) simulation outputs (without re-running `ramulator`, using existing `.stats` and `.csv` deliverables).

- **Verified Configuration (see [`docs/lpddr5_and_simulation_specs.md`](./lpddr5_and_simulation_specs.md)):**
  - `16` OOO cores, `1:1` CPU:DRAM clock ratio (`3.20 GHz`, `tCK_sim = 0.3125 ns`, `WCK = 3200 MHz` / `CK = 800 MHz`), `200K` warmup + `2M` instruction limit (`early_exit = on`).
  - `4` channels × `2` ranks × `16` banks/rank (`4 BG × 4 B`), `LPDDR5_8Gb_x16 @ LPDDR5_6400` (`51.2 GB/s` peak system BW), `RoBaRaCoCh` with `addr_map_fix = on`.
  - `pim_work = 65,536` requests/channel (`262,144` total = `8 MiB` stream), `pim_target_time = 900,000` DRAM ticks (`0.2812 ms`), `PIM-Only` reference = **`533,123` ticks** (`0.1666 ms`, `PIMLat = 183.37 ns`, `Active PIM BW = 50.35 GB/s`, `PREAs = 1,468`).

### 2.1 SPEC CPU2006 (`16`-Core Mix)

Source: [`ramulator/results/compass_evaluation_metrics.csv`](../ramulator/results/compass_evaluation_metrics.csv) and [`ramulator/results/summary_table.txt`](../ramulator/results/summary_table.txt). Traces: `core0_mcf` through `core15_xalancbmk`.

| Scheduling Policy | Host IPC | Host Slowdown | Wt Spd | HostLat (ns) | PIMLat (ns) | PIM BW (GB/s) | ActPIM BW (GB/s) | PREAs | PIM Start (ticks) | PIM Comp (ticks) | Comp / Tgt | Deadline Miss | PIM Slowdown (vs. PIM-Only) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `15.3346` | `0.00%` | `1.0000x` | `117.07` | — | — | — | `4,608` | — | — | — | — | — |
| **`FR-FCFS` (Shared Q)** | `14.3325` | `6.53%` | `0.9346x` | `117.08` | `182.09` | `3.478` | `50.731` | `6,381` | `544,695` | `529,137` | `0.588x` | `False` | `0.9925x` |
| **`Batch` (`PAR-BS, 64`)** | `14.2838` | `6.85%` | `0.9295x` | `117.12` | `182.33` | `3.488` | `50.616` | `6,864` | `552,183` | `530,335` | `0.589x` | `False` | `0.9948x` |
| **`ST-BLC` (`N=64, P=64`)** | `14.5422` | `5.17%` | `0.9366x` | `123.59` | `29.87` | `3.481` | `28.245` | `187,746` | `544,695` | `950,386` | `1.056x` | **`True`** | `1.7827x` |
| **`AT-BLC` (Frozen Base)** | **`14.4978`** | **`5.46%`** | **`0.9340x`** | **`123.94`** | **`28.97`** | **`3.510`** | **`31.302`** | **`182,221`** | **`544,695`** | **`857,562`** | **`0.953x`** | **`False`** | **`1.6086x`** |
| `E-BLC` (Current Ref.) | `14.5176` | `5.33%` | `0.9368x` | `123.82` | `28.84` | `3.516` | `31.843` | `179,933` | `544,695` | `842,992` | `0.937x` | `False` | `1.5812x` |

### 2.2 SPEC CPU2026 (`26` Traces Averaged Across `2 × 16`-Core Mixes)

Source: [`ramulator/results/spec2026/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/compass_evaluation_metrics.csv) and [`ramulator/results/spec2026/per_mix_summary.csv`](../ramulator/results/spec2026/per_mix_summary.csv) (`Mix 0`: `706.stockfish_r..737.gmsh_r`; `Mix 1`: `748.flightdm_r..782.lbm_r` + 6 evenly sampled padding traces from `Mix 0`).

| Scheduling Policy | Host IPC (Avg) | Host Slowdown | Wt Spd | HostLat (ns) | PIMLat (ns) | PIM BW (GB/s) | ActPIM BW (GB/s) | PREAs | PIM Start (ticks) | PIM Comp (ticks) | Comp / Tgt | Deadline Miss | PIM Slowdown (vs. PIM-Only) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `43.7557` | `0.00%` | `1.0000x` | `77.49` | — | — | — | `3,040` | — | — | — | — | — |
| **`FR-FCFS` (Shared Q)** | `39.6084` | `9.34%` | `0.9039x` | `77.47` | `182.81` | `5.185` | `50.520` | `4,706` | `147,364` | `531,349` | `0.590x` | `False (0/2)` | `0.9967x` |
| **`Batch` (`PAR-BS, 64`)** | `39.7629` | `9.00%` | `0.9068x` | `77.57` | `182.64` | `5.145` | `50.573` | `4,739` | `152,007` | `530,790` | `0.590x` | `False (0/2)` | `0.9956x` |
| **`ST-BLC` (`N=64, P=64`)** | `42.7396` | `2.31%` | `0.9661x` | `84.74` | `29.07` | `5.100` | `31.658` | `63,166` | `147,364` | `850,170` | `0.945x` | `False (0/2)` | `1.5947x` |
| **`AT-BLC` (Frozen Base)** | **`42.5560`** | **`2.76%`** | **`0.9616x`** | **`85.32`** | **`28.59`** | **`5.114`** | **`33.316`** | **`59,809`** | **`147,364`** | **`805,725`** | **`0.895x`** | **`False (0/2)`** | **`1.5113x`** |
| `E-BLC` (Current Ref.) | `42.5848` | `2.68%` | `0.9625x` | `85.33` | `28.65` | `5.110` | `33.107` | `61,420` | `147,364` | `810,816` | `0.901x` | `False (0/2)` | `1.5209x` |

**Per-Mix Breakdown (`SPEC CPU2026`):**
- **Mix 0** (`Baseline` IPC `38.9999`, HostLat `89.17 ns`): `FR-FCFS` `35.8530` (`8.07%` slow, PIMComp `530,514`), `Batch` `35.9397` (`7.85%`, `530,425`), `ST-BLC` `38.1589` (`2.16%`, `893,902` — `0.993x` target), **`AT-BLC`** `37.8713` (`2.89%`, `805,277`), `E-BLC` `37.9236` (`2.76%`, `809,138`).
- **Mix 1** (`Baseline` IPC `48.5114`, HostLat `65.82 ns`): `FR-FCFS` `43.3637` (`10.61%` slow, PIMComp `532,184`), `Batch` `43.5861` (`10.15%`, `531,156`), `ST-BLC` `47.3203` (`2.46%`, `806,437`), **`AT-BLC`** `47.2407` (`2.62%`, `806,173`), `E-BLC` `47.2459` (`2.61%`, `812,494`).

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

### 3.2 `Ramulator` Command & Row-Outcome Accounting (`SPEC2006` + `SPEC2026` Mix 0 / Mix 1)

> **Accounting Metric Note:** Ramulator models PIM scheduling inside [`Controller.h`](../ramulator/src/Controller.h) and tracks: (a) `32 B` BL16 bursts via `read_transaction_bytes / 32` (`RD`), `write_transaction_bytes / 32` (`WR`), and `pim_transaction_bytes / 32` (`PIM_RD`); (b) **`PREA`** (`prea_count`, incremented on rank-level closing `PRE` commands and every `host ↔ PIM` turn boundary); and (c) row outcomes (`row_hits`, `row_misses`, `row_conflicts`). Ramulator does **not** emit separate scalar counters for `PIM_ACT` vs. per-bank `ACT`; therefore total row activations are reported as `ACT_est = row_misses + row_conflicts`.

#### A. `SPEC CPU2006` (Aggregate Across Channels `0..3`)

| Policy | Host Reqs (`RD` + `WR`) | `PIM_RD` Reqs | `PREA` Count | `ACT_est` (`Miss+Conf`) | Row Hits (`H`) | Misses / Conflicts (`M / C`) | Host Row-Hit % | PIM Row-Hit % | Total Row-Hit % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`PIM-Only`** | `0` (`0 + 0`) | `262,144` | `1,468` | `4,096` | `258,048` | `4,096 / 0` | — | `98.44%` | `98.44%` |
| **`Baseline`** | `2,181,412` (`1,634,221 + 547,191`) | `0` | `4,608` | `952,016` | `1,229,396` | `120,304 / 831,712` | `56.36%` | — | `56.36%` |
| **`FR-FCFS`** | `2,182,836` (`1,634,948 + 547,888`) | `262,144` | `6,381` | `956,901` | `1,488,079` | `124,086 / 832,815` | `56.35%` | `98.44%` | `60.86%` |
| **`Batch`** | `2,174,599` (`1,628,456 + 546,143`) | `262,144` | `6,864` | `955,033` | `1,481,710` | `124,607 / 830,426` | `56.27%` | `98.44%` | `60.81%` |
| **`ST-BLC`** | `2,186,138` (`1,636,513 + 549,625`) | `262,144` | `187,746` | `964,466` | `1,483,816` | `127,785 / 836,681` | `56.11%` | `98.07%` | `60.61%` |
| **`AT-BLC`** | `2,165,823` (`1,621,650 + 544,173`) | `262,144` | `182,221` | `958,667` | `1,469,300` | `127,832 / 830,835` | `55.96%` | `98.17%` | `60.52%` |
| **`E-BLC`** | `2,166,911` (`1,621,624 + 545,287`) | `262,144` | `179,933` | `956,211` | `1,472,844` | `127,328 / 828,883` | `56.10%` | `98.13%` | `60.63%` |

#### B. `SPEC CPU2026 Mix 0` & `Mix 1` (Aggregate Across Channels `0..3`)

| Mix / Policy | Host Reqs (`RD` + `WR`) | `PIM_RD` Reqs | `PREA` Count | `ACT_est` (`Miss+Conf`) | Row Hits (`H`) | Misses / Conflicts (`M / C`) | Host Row-Hit % | PIM Row-Hit % | Total Row-Hit % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Mix0 / Baseline`** | `2,014,182` (`1,489,803 + 524,379`) | `0` | `3,504` | `149,303` | `1,864,879` | `43,068 / 106,235` | `92.59%` | — | `92.59%` |
| **`Mix0 / FR-FCFS`** | `2,009,438` (`1,487,946 + 521,492`) | `262,144` | `5,187` | `153,987` | `2,117,595` | `46,921 / 107,066` | `92.54%` | `98.44%` | `93.22%` |
| **`Mix0 / Batch`** | `2,020,423` (`1,494,943 + 525,480`) | `262,144` | `5,223` | `155,343` | `2,127,224` | `47,599 / 107,744` | `92.51%` | `98.44%` | `93.19%` |
| **`Mix0 / ST-BLC`** | `2,053,473` (`1,518,801 + 534,672`) | `262,144` | `68,801` | `163,958` | `2,151,659` | `49,621 / 114,337` | `92.23%` | `98.30%` | `92.92%` |
| **`Mix0 / AT-BLC`** | `2,046,382` (`1,513,760 + 532,622`) | `262,144` | `63,742` | `163,261` | `2,145,265` | `49,581 / 113,680` | `92.24%` | `98.33%` | `92.93%` |
| **`Mix0 / E-BLC`** | `2,043,389` (`1,512,085 + 531,304`) | `262,144` | `65,086` | `163,196` | `2,142,337` | `49,574 / 113,622` | `92.23%` | `98.32%` | `92.92%` |
| **`Mix1 / Baseline`** | `1,264,100` (`928,016 + 336,084`) | `0` | `2,576` | `82,138` | `1,181,962` | `26,440 / 55,698` | `93.50%` | — | `93.50%` |
| **`Mix1 / FR-FCFS`** | `1,264,597` (`928,513 + 336,084`) | `262,144` | `4,226` | `86,495` | `1,440,246` | `30,563 / 55,932` | `93.48%` | `98.44%` | `94.33%` |
| **`Mix1 / Batch`** | `1,264,871` (`928,787 + 336,084`) | `262,144` | `4,255` | `87,156` | `1,439,859` | `30,545 / 56,611` | `93.43%` | `98.44%` | `94.29%` |
| **`Mix1 / ST-BLC`** | `1,275,585` (`939,501 + 336,084`) | `262,144` | `57,532` | `92,758` | `1,444,971` | `31,490 / 61,268` | `93.08%` | `98.30%` | `93.97%` |
| **`Mix1 / AT-BLC`** | `1,275,032` (`938,948 + 336,084`) | `262,144` | `55,876` | `91,572` | `1,445,604` | `31,041 / 60,531` | `93.16%` | `98.32%` | `94.04%` |
| **`Mix1 / E-BLC`** | `1,275,087` (`939,003 + 336,084`) | `262,144` | `57,753` | `92,441` | `1,444,790` | `31,156 / 61,285` | `93.10%` | `98.31%` | `93.99%` |

*(For `Mix 0 / Mix 1`, `PIM-Only` is identical at `262,144` `PIM_RD`, `PREA = 1,468`, `ACT_est = 4,096`, `98.44%` hit rate.)*

---

## 4. Per-Channel Behavior (`Ch 0` – `Ch 3`) & Interleaving Verification

All host and PIM traffic is balanced across channels (~`25.0%` per channel) and all `32` bank groups (`4 ch × 2 ranks × 4 BG`):
- **Bank-Group Check (Host Requests Across All `32` BGs):**
  - `SPEC2006 Baseline`: `min = 64,482`, `max = 72,310` (`~3.1%` per BG); channel sums `[544,930, 543,438, 543,452, 549,688]`.
  - `SPEC2006 AT-BLC`: `min = 64,228`, `max = 71,864`; channel sums `[540,864, 539,692, 539,392, 545,946]`.
  - `SPEC2026 Mix0 AT-BLC`: `min = 63,176`, `max = 64,922`; channel sums `[511,780, 511,386, 511,548, 511,714]`.
  - `SPEC2026 Mix1 AT-BLC`: `min = 39,224`, `max = 40,472`; channel sums `[318,980, 318,682, 318,780, 318,592]`.

### 4.1 `SPEC CPU2006` Per-Channel Breakdown (`Ch 0..Ch 3`)

Sources: [`ramulator/results/per_channel_breakdown.csv`](../ramulator/results/per_channel_breakdown.csv) and `ramulator/results/exp_*.stats`.

| Policy | Ch | Host Reqs (`RD/WR`) | PIM Reqs | Host Hit % | PIM Hit % | Total Hit % | `ACT_est` (`M+C`) | `PREA` | HostLat (ns) | PIMLat (ns) | Host / PIM BW (GB/s) |
| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Baseline` | `0` | `544,904` | `0` | `56.37%` | — | `56.37%` | `237,755` | `1,152` | `117.07` | — | `7.764 / 0.000` |
| | `1` | `543,436` | `0` | `56.40%` | — | `56.40%` | `236,924` | `1,152` | `116.25` | — | `7.743 / 0.000` |
| | `2` | `543,423` | `0` | `56.28%` | — | `56.28%` | `237,560` | `1,152` | `116.52` | — | `7.743 / 0.000` |
| | `3` | `549,649` | `0` | `56.38%` | — | `56.38%` | `239,777` | `1,152` | `118.40` | — | `7.831 / 0.000` |
| `FR-FCFS` | `0` | `545,178` | `65,536` | `56.30%` | `98.44%` | `60.82%` | `239,286` | `1,589` | `116.77` | `182.12` | `7.233 / 0.869` |
| | `1` | `543,885` | `65,536` | `56.39%` | `98.44%` | `60.92%` | `238,188` | `1,594` | `116.78` | `182.08` | `7.216 / 0.869` |
| | `2` | `543,668` | `65,536` | `56.33%` | `98.44%` | `60.86%` | `238,448` | `1,598` | `116.78` | `182.08` | `7.213 / 0.869` |
| | `3` | `550,105` | `65,536` | `56.38%` | `98.44%` | `60.86%` | `240,979` | `1,600` | `118.00` | `182.08` | `7.298 / 0.869` |
| `Batch` | `0` | `543,067` | `65,536` | `56.25%` | `98.44%` | `60.79%` | `238,627` | `1,634` | `117.08` | `182.47` | `7.226 / 0.872` |
| | `1` | `541,845` | `65,536` | `56.31%` | `98.44%` | `60.86%` | `237,753` | `1,628` | `116.42` | `182.38` | `7.210 / 0.872` |
| | `2` | `541,629` | `65,536` | `56.27%` | `98.44%` | `60.82%` | `237,873` | `1,616` | `116.22` | `182.45` | `7.207 / 0.872` |
| | `3` | `548,058` | `65,536` | `56.25%` | `98.44%` | `60.76%` | `240,780` | `1,986` | `118.75` | `182.04` | `7.292 / 0.872` |
| `ST-BLC` | `0` | `545,912` | `65,536` | `56.06%` | `98.09%` | `60.57%` | `241,099` | `46,346` | `123.35` | `29.79` | `7.250 / 0.870` |
| | `1` | `544,792` | `65,536` | `56.17%` | `98.04%` | `60.67%` | `240,067` | `46,847` | `122.45` | `29.86` | `7.235 / 0.870` |
| | `2` | `544,503` | `65,536` | `56.08%` | `98.09%` | `60.60%` | `240,383` | `46,625` | `123.14` | `29.86` | `7.231 / 0.870` |
| | `3` | `550,931` | `65,536` | `56.14%` | `98.06%` | `60.60%` | `242,917` | `47,928` | `125.39` | `29.97` | `7.316 / 0.870` |
| **`AT-BLC`** | `0` | `540,859` | `65,536` | `55.95%` | `98.16%` | `60.52%` | `239,426` | `45,400` | `124.11` | `28.88` | `7.242 / 0.878` |
| | `1` | `539,687` | `65,536` | `56.01%` | `98.19%` | `60.58%` | `238,587` | `45,541` | `122.72` | `29.01` | `7.226 / 0.878` |
| | `2` | `539,385` | `65,536` | `55.91%` | `98.16%` | `60.48%` | `239,045` | `45,398` | `123.67` | `28.97` | `7.222 / 0.878` |
| | `3` | `545,892` | `65,536` | `55.96%` | `98.18%` | `60.48%` | `241,609` | `45,882` | `125.24` | `29.03` | `7.309 / 0.878` |
| `E-BLC` | `0` | `541,171` | `65,536` | `56.06%` | `98.14%` | `60.61%` | `238,989` | `44,981` | `123.83` | `28.72` | `7.259 / 0.879` |
| | `1` | `539,915` | `65,536` | `56.14%` | `98.16%` | `60.69%` | `238,016` | `45,306` | `123.35` | `28.84` | `7.242 / 0.879` |
| | `2` | `539,591` | `65,536` | `56.07%` | `98.11%` | `60.62%` | `238,303` | `45,356` | `122.99` | `28.89` | `7.237 / 0.879` |
| | `3` | `546,234` | `65,536` | `56.13%` | `98.10%` | `60.62%` | `240,903` | `44,290` | `125.09` | `28.90` | `7.326 / 0.879` |

### 4.2 `SPEC CPU2026` Per-Channel Breakdown (Mix 0, Mix 1, and Averaged CSV)

Sources: `ramulator/results/spec2026/exp_*_mix{0,1}.stats` and [`ramulator/results/spec2026/per_channel_breakdown.csv`](../ramulator/results/spec2026/per_channel_breakdown.csv). Every channel services **`65,536`** PIM requests across all co-execution policies (`98.29%–98.44%` PIM hit rate; `0` host requests in `PIM-Only` with `PREA = 367/ch`).

| Policy | Ch | `Mix 0` Host Reqs | `Mix 0` Host / Tot Hit % | `Mix 0` `PREA` | `Mix 1` Host Reqs | `Mix 1` Host / Tot Hit % | `Mix 1` `PREA` | Avg HostLat / PIMLat (ns) | Avg Host / PIM BW (GB/s) |
| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Baseline` | `0` | `503,703` | `92.59% / 92.59%` | `876` | `316,594` | `93.43% / 93.43%` | `644` | `77.99 / —` | `8.739 / 0.000` |
| | `1` | `503,327` | `92.60% / 92.60%` | `876` | `316,001` | `93.50% / 93.50%` | `644` | `77.78 / —` | `8.728 / 0.000` |
| | `2` | `503,497` | `92.58% / 92.58%` | `876` | `316,310` | `93.45% / 93.45%` | `644` | `77.16 / —` | `8.734 / 0.000` |
| | `3` | `503,655` | `92.58% / 92.58%` | `876` | `315,195` | `93.63% / 93.63%` | `644` | `77.04 / —` | `8.721 / 0.000` |
| `FR-FCFS` | `0` | `502,520` | `92.55% / 93.23%` | `1,312` | `316,705` | `93.41% / 94.27%` | `1,060` | `78.34 / 182.81` | `7.854 / 1.296` |
| | `1` | `502,136` | `92.54% / 93.22%` | `1,297` | `316,166` | `93.47% / 94.33%` | `1,055` | `77.38 / 182.81` | `7.845 / 1.296` |
| | `2` | `502,305` | `92.54% / 93.22%` | `1,291` | `316,420` | `93.46% / 94.32%` | `1,058` | `77.06 / 182.81` | `7.849 / 1.296` |
| | `3` | `502,477` | `92.53% / 93.21%` | `1,287` | `315,306` | `93.60% / 94.43%` | `1,053` | `77.11 / 182.81` | `7.838 / 1.296` |
| `Batch` | `0` | `505,268` | `92.50% / 93.18%` | `1,308` | `316,751` | `93.37% / 94.24%` | `1,073` | `77.97 / 182.64` | `7.814 / 1.286` |
| | `1` | `504,878` | `92.55% / 93.23%` | `1,304` | `316,284` | `93.43% / 94.29%` | `1,068` | `77.34 / 182.64` | `7.806 / 1.286` |
| | `2` | `505,051` | `92.49% / 93.17%` | `1,314` | `316,484` | `93.38% / 94.25%` | `1,058` | `77.42 / 182.64` | `7.810 / 1.286` |
| | `3` | `505,226` | `92.52% / 93.20%` | `1,297` | `315,352` | `93.55% / 94.39%` | `1,056` | `77.54 / 182.64` | `7.798 / 1.286` |
| `ST-BLC` | `0` | `513,563` | `92.21% / 92.90%` | `17,758` | `319,108` | `93.04% / 93.94%` | `14,914` | `85.15 / 29.06` | `7.828 / 1.275` |
| | `1` | `513,136` | `92.27% / 92.96%` | `16,831` | `318,804` | `93.09% / 93.98%` | `14,343` | `84.84 / 29.04` | `7.821 / 1.275` |
| | `2` | `513,317` | `92.22% / 92.91%` | `17,145` | `318,916` | `93.08% / 93.97%` | `14,158` | `84.65 / 29.05` | `7.824 / 1.275` |
| | `3` | `513,457` | `92.22% / 92.91%` | `17,067` | `318,757` | `93.10% / 93.99%` | `14,117` | `84.30 / 29.10` | `7.823 / 1.275` |
| **`AT-BLC`** | `0` | `511,774` | `92.22% / 92.91%` | `16,452` | `318,978` | `93.12% / 94.01%` | `14,403` | `85.70 / 28.63` | `7.834 / 1.279` |
| | `1` | `511,362` | `92.25% / 92.94%` | `15,223` | `318,680` | `93.17% / 94.04%` | `13,594` | `85.00 / 28.57` | `7.827 / 1.279` |
| | `2` | `511,536` | `92.24% / 92.93%` | `15,423` | `318,784` | `93.19% / 94.07%` | `13,775` | `85.06 / 28.54` | `7.830 / 1.279` |
| | `3` | `511,710` | `92.24% / 92.93%` | `16,644` | `318,590` | `93.17% / 94.05%` | `14,104` | `85.52 / 28.63` | `7.829 / 1.279` |
| `E-BLC` | `0` | `511,035` | `92.21% / 92.90%` | `17,390` | `318,995` | `93.07% / 93.96%` | `14,812` | `85.87 / 28.65` | `7.826 / 1.278` |
| | `1` | `510,634` | `92.26% / 92.95%` | `15,630` | `318,701` | `93.11% / 93.99%` | `14,295` | `84.71 / 28.64` | `7.820 / 1.278` |
| | `2` | `510,789` | `92.22% / 92.91%` | `15,933` | `318,794` | `93.10% / 93.99%` | `14,361` | `85.30 / 28.65` | `7.822 / 1.278` |
| | `3` | `510,931` | `92.23% / 92.92%` | `16,133` | `318,597` | `93.11% / 94.00%` | `14,285` | `85.43 / 28.67` | `7.821 / 1.278` |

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
| **`TCM` policy missing from local reproduction** | **Simulator Implementation** | Our fork implements `FR-FCFS`, `Batch` (`PAR-BS`), `ST-BLC`, `AT-BLC`, and `E-BLC`. Thread Cluster Memory (`TCM`) is not implemented here and remains outside the frozen `AT-BLC` baseline. |
| **Absolute Host Slowdown, `Host BW`, and `PIM_Completion` differ from ComPASS Fig. 8 (`7.76×`–`10.75×` PIM gains vs. `non-PIM`, `50 ms` token budget)** | **Workload** & **Mapping** | ComPASS evaluates `SPEC CPU2017` (`CPU-hi1..3`, `CPU-low1..3`) + `GAPBS` (`BFS`, `PR`) co-executed with full `GPT-3 6.7B / XL` matrix sizes (`83%` of `50 ms` token SLA). Our baseline uses `SPEC CPU2006` (`56.36%` baseline row-hit) and `SPEC CPU2026` (`92.59%–93.50%` row-hit) (`2M`-inst mixes) paired with a `65,536`-req/channel (`8 MiB`) sequential PIM stream distributed uniformly across `4` channels × `4` BGs (`addr_map_fix = on`) against a scaled `900,000`-tick (`0.2812 ms`) QoS target. |
| **`ST-BLC` (`N=64, P=64`) misses deadline on `SPEC2006` (`950,386` ticks, `1.056×`) but passes on `SPEC2026` (`850,170`, `0.945×`)** | **Workload** & **Architectural Difference** | Higher CPU row-conflict pressure in `SPEC2006` (`56.36%` host hit rate vs. `92.59%–93.50%` in `SPEC2026`) forces more host interruptions and `3×` more `PREA` transitions (`187,746` vs. `63,166`), pushing fixed-threshold `ST-BLC` past `900,000` ticks. `AT-BLC` dynamically lowers `N` when PIM falls behind `0.90 × T`, completing both suites within SLA (`857,562` and `805,725` ticks) and beating `FR-FCFS`/`Batch` on host slowdown (`5.46%` vs. `6.53%–6.85%`; `2.76%` vs. `9.00%–9.34%`). |
| **`FR-FCFS`/`Batch` have `~6.3×` higher `PIMLat` (`182 ns` vs. `29 ns`), lower `PREA` (`~5K–6.8K` vs. `59K–182K`), yet faster `PIMComp` (`~530K` vs. `805K–857K`) than `ST-BLC`/`AT-BLC`** | **Simulator Implementation** (Queueing & Turn Switching) | `FR-FCFS` and `Batch` place PIM requests behind host traffic in a single `64`-entry shared queue (raising average `req.depart - req.arrive` `PIMLat` to `182 ns`) and then drain contiguous `98.44%` row-hit bursts with few host↔PIM mode switches (`PREA ≈ 4.7K–6.8K`, `ActPIM BW ≈ 50.6 GB/s`) at the expense of higher host slowdown (`6.53%–9.34%`). `ST-BLC`/`AT-BLC` inject into a dedicated `2`-entry `pim_q` (`~29 ns` service latency) and force frequent `N:P` turns (`59K–182K` `PREA`s, `ActPIM BW ≈ 31.3–33.3 GB/s`), exchanging PIM slack up to `900K` (`0.895×–0.953×`) for up to `6.6 pp` lower host slowdown (`SPEC2026`). |
| **CPU:DRAM clock ratio fixed at `1:1` (`3.20 GHz` CPU vs. ComPASS `2.4 GHz` CPU) & `LPDDR5_8Gb_x16` default vs. `12Gb`** | **Timing Assumption** & **Architectural Difference** | `#4` standardizes `tCK_sim = 0.3125 ns` (`WCK = 3200 MHz`, `CK = 800 MHz`) with `cpu_tick:mem_tick = 1:1` (`3.20 GHz` CPU) rather than the paper's `2.4 GHz` CPU (`3:1` relative to `800 MHz` CK). `LPDDR5_8Gb_x16` remains active default per TA instruction while Micron/Rayson `LPDDR5_12Gb_x16` (`49,152` rows, `tRFCab=280 ns`, `tRFCpb=140 ns`) and `nPBR2PBR=288`, `nPBR2ACT=24` are implemented and verified. |
