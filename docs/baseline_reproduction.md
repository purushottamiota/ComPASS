# Section 3: Re-established ComPASS Baseline Report (Post-Fixes `#1`–`#5`, Physical `PREA`, & `M1`–`M8` Audit)

This document completes **Section 3 ("Re-establish the Baseline after the Fixes")** of the ComPASS Extension Technical Work Plan after landing mandatory fixes `#1`–`#5`, **physical per-rank `Command::PREA` enforcement**, and **audit fixes `M1`/`M2`/`M5`/`M6`/`M7`/`M8`** in [`Controller.h`](../ramulator/src/Controller.h) and [`Request.h`](../ramulator/src/Request.h):
- **Physical `PREA` & Macro Alignment:** Replaced passive `last_was_pim` counting with per-rank `rank_in_pim_mode` tracking and real rank-wide `Command::PREA` closing (`nRAS`/`nRTP`/`nWR`/`nRPab`, `actq` guard), prevented `Col 63` macro-splitting `ACT` preemption (`pim_row_misses = 4,096` / `98.44%` across all policies), and counted turn quotas per request (`is_first_command`) rather than double-counting `PRE`+`ACT`.
- **Policy Separation & `AT-BLC` ComPASS §5.4 Fidelity (`M1`):** Restored ComPASS §5.3–§5.4 strict turn isolation on `ST-BLC` and `AT-BLC` with fixed `T' = 0.90 × T` and fixed `blc_step` (`d = 8`); confined cross-rank `BLP` host bypasses and elastic slack quota lending exclusively to **`E-BLC`** (`M6` excludes `BLP` bypasses from `epoch_host_served`; `M7` resets epoch/turn state at `warmup_complete`).
- **Clean Accounting & Fair Shared Queue (`M2`, `M5`, `M8`, `N1`–`N6`):** Separated mode-switch `prea_count` (`queue != &otherq`) from auto-refresh `refresh_prea_count`, restored `32`-entry `readq`/`writeq` matching ComPASS Fig. 6, restored work-conserving `PAR-BS` (`Batch`) bank-parallel fallback, added `write_mode` fallback for ready `PIM_READ`s, added `pim_exec_latency_avg` (`depart - first_cmd_clk` including mode-switch `PREA` `N2`, `~21.0–21.2 ns` across all policies), removed the unsafe warmup `current_batch_id=0` reset (`N3`), wired `nREFI` & stopped `N_timeline` growth post-PIM (`Minor`), exposed `PIM_Exec_Lat_ns` & `Refresh_PREAs` across `evaluate_policies.py`, `parameter_sweep.py`, and `experiment/run_experiment.py` (`N6`), and added `PIM_WRITE` completion handling.
- **Dynamic QoS Scaling:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py) and [`parameter_sweep.py`](../ramulator/parameter_sweep.py) now derive `pim_target_time` dynamically as **`2.15 × PIM-Only`** (`1,146,077` ticks = `0.3581 ms` for `533,059`-tick `PIM-Only`, overrideable via `--target-time` or `--target-multiplier`).

> **Frozen Baseline Anchor Policy:** Per Section 3 of the technical plan, **Adaptive Throughput Balancer (`AT-BLC`, `N ∈ [16, 128]`, `P = 64`, `d = 8`, `λ = 0.01`, fixed `0.90T`)** (alongside **`E-BLC`**) is anchored at the verified baseline numbers below.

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

Metrics below are extracted directly from the rebuilt post-fix (`#1`–`#4` + `LPDDR5` + physical per-rank `PREA`) simulation runs ([`ramulator/evaluate_policies.py`](../ramulator/evaluate_policies.py)).

- **Verified Configuration (see [`docs/lpddr5_and_simulation_specs.md`](./lpddr5_and_simulation_specs.md)):**
  - `16` OOO cores, `1:1` CPU:DRAM clock ratio (`3.20 GHz`, `tCK_sim = 0.3125 ns`, `WCK = 3200 MHz` / `CK = 800 MHz`), `200K` warmup + `2M` instruction limit (`early_exit = on`), `32`-entry `readq`/`writeq` (`2`-entry `pim_q` for `BLC`).
  - `4` channels × `2` ranks × `16` banks/rank (`4 BG × 4 B`), `LPDDR5_8Gb_x16 @ LPDDR5_6400` (`51.2 GB/s` peak system BW), `RoBaRaCoCh` with `addr_map_fix = on`.
  - `pim_work = 65,536` requests/channel (`262,144` total = `8 MiB` stream), dynamic QoS target = **`2.15 × PIM-Only` = `1,146,077` ticks** (`0.3581 ms`), `PIM-Only` reference = **`533,059` ticks** (`0.1666 ms`, `PIMLat = 101.97 ns`, `PIMExecLat = 20.97 ns`, `Active PIM BW = 50.36 GB/s`, `Mode-Switch PREAs = 0`, `Refresh PREAs = 252`).

### 2.1 SPEC CPU2006 (`16`-Core Mix)

Source: [`ramulator/results/compass_evaluation_metrics.csv`](../ramulator/results/compass_evaluation_metrics.csv) and [`ramulator/results/summary_table.txt`](../ramulator/results/summary_table.txt). Traces: `core0_mcf` through `core15_xalancbmk`.

| Scheduling Policy | Host IPC | Host Slowdown | Wt Spd | HostLat (ns) | PIMLat / ExecLat (ns) | PIM BW (GB/s) | ActPIM BW (GB/s) | Mode PREAs | PIM Start (ticks) | PIM Comp (ticks) | Comp / Tgt | Deadline Miss | PIM Slowdown |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `14.7292` | `0.00%` | `1.0000x` | `119.24` | — | — | — | `0` | — | — | — | — | — |
| **`FR-FCFS` (Shared Q)** | `13.8756` | `5.80%` | `0.9415x` | `119.18` | `101.84` / `20.97` | `3.159` | `50.430` | `5` | `583,124` | `532,290` | `0.464x` | `False` | `0.9986x` |
| **`Batch` (`PAR-BS, 64`)** | `13.8758` | `5.79%` | `0.9395x` | `119.32` | `101.87` / `20.97` | `3.151` | `50.396` | `13` | `587,045` | `532,655` | `0.465x` | `False` | `0.9992x` |
| **`ST-BLC` (`N=64, P=64`)** | `13.6357` | `7.42%` | `0.9103x` | `130.18` | `36.52` / `21.22` | `3.013` | `15.969` | `7,831` | `583,564` | `1,680,936` | `1.467x` | **`True`** | `3.1534x` |
| **`AT-BLC` (Frozen Base)** | **`13.5809`** | **`7.80%`** | **`0.9122x`** | **`129.21`** | **`30.60` / `21.22`** | **`2.991`** | **`25.523`** | **`7,740`** | **`583,564`** | **`1,051,727`** | **`0.918x`** | **`False`** | **`1.9730x`** |
| **`E-BLC` (Current Ref.)** | **`13.7007`** | **`6.98%`** | **`0.9202x`** | **`128.28`** | **`30.94` / `21.24`** | **`3.014`** | **`24.717`** | **`7,864`** | **`583,124`** | **`1,086,024`** | **`0.948x`** | **`False`** | **`2.0373x`** |

### 2.2 SPEC CPU2026 (`26` Traces Averaged Across `2 × 16`-Core Mixes)

Source: [`ramulator/results/spec2026/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/compass_evaluation_metrics.csv) and [`ramulator/results/spec2026/per_mix_summary.csv`](../ramulator/results/spec2026/per_mix_summary.csv) (`Mix 0`: `706.stockfish_r..737.gmsh_r`; `Mix 1`: `748.flightdm_r..782.lbm_r` + 6 evenly sampled padding traces from `Mix 0`).

| Scheduling Policy | Host IPC (Avg) | Host Slowdown | Wt Spd | HostLat (ns) | PIMLat / ExecLat (ns) | PIM BW (GB/s) | ActPIM BW (GB/s) | Mode PREAs | PIM Start (ticks) | PIM Comp (ticks) | Comp / Tgt | Deadline Miss | PIM Slowdown |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline` (Host-Only)** | `43.5969` | `0.00%` | `1.0000x` | `84.28` | — | — | — | `0` | — | — | — | — | — |
| **`FR-FCFS` (Shared Q)** | `39.6777` | `8.83%` | `0.9087x` | `84.62` | `101.71` / `20.97` | `4.893` | `50.519` | `8` | `147,262` | `531,352` | `0.464x` | `False (0/2)` | `0.9968x` |
| **`Batch` (`PAR-BS, 64`)** | `39.8552` | `8.45%` | `0.9122x` | `84.79` | `101.57` / `20.98` | `4.871` | `50.604` | `10` | `150,298` | `530,460` | `0.463x` | `False (0/2)` | `0.9951x` |
| **`ST-BLC` (`N=64, P=64`)** | `42.4128` | `2.72%` | `0.9594x` | `95.38` | `31.88` / `21.22` | `4.624` | `22.589` | `7,598` | `147,262` | `1,193,327` | `1.041x` | **`True (1/2)`** | `2.2386x` |
| **`AT-BLC` (Frozen Base)** | **`41.9284`** | **`3.81%`** | **`0.9484x`** | **`95.03`** | **`30.43` / `21.21`** | **`4.622`** | **`25.904`** | **`7,400`** | **`147,262`** | **`1,036,300`** | **`0.904x`** | **`False (0/2)`** | **`1.9441x`** |
| **`E-BLC` (Current Ref.)** | **`42.1917`** | **`3.21%`** | **`0.9540x`** | **`94.57`** | **`30.41` / `21.24`** | **`4.625`** | **`25.888`** | **`7,494`** | **`147,262`** | **`1,036,894`** | **`0.905x`** | **`False (0/2)`** | **`1.9452x`** |

**Per-Mix Breakdown (`SPEC CPU2026`):**
- **Mix 0** (`Baseline` IPC `38.8170`, HostLat `98.46 ns`): `FR-FCFS` `35.9374` (`7.42%` slow, PIMComp `530,662`), `Batch` `36.0131` (`7.22%`, `530,041`), `ST-BLC` `37.7551` (`2.74%`, `1,270,461` — `Miss`), **`AT-BLC`** `37.3999` (`3.65%`, `1,041,858`), **`E-BLC`** `37.6253` (`3.07%`, `1,037,309`).
- **Mix 1** (`Baseline` IPC `48.3769`, HostLat `70.09 ns`): `FR-FCFS` `43.4181` (`10.25%` slow, PIMComp `532,043`), `Batch` `43.6973` (`9.67%`, `530,878`), `ST-BLC` `47.0704` (`2.70%`, `1,116,193` — Pass), **`AT-BLC`** `46.4570` (`3.97%`, `1,030,743`), **`E-BLC`** `46.7581` (`3.35%`, `1,036,480`).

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

> **Accounting Metric Note (`M2`):** Ramulator tracks: (a) `32 B` BL16 bursts via `read_transaction_bytes / 32` (`RD`), `write_transaction_bytes / 32` (`WR`), and `pim_transaction_bytes / 32` (`PIM_RD`); (b) **mode-switch `PREA`** (`prea_count`, incremented only on rank-switching `Command::PREA` via `queue != &otherq`), kept separate from **`Refresh PREA`** (`refresh_prea_count` via `otherq`); and (c) row outcomes (`row_hits`, `row_misses`, `row_conflicts`, with `ACT_est = row_misses + row_conflicts`). Note also that `AT-BLC`/`E-BLC` epoch feedback compares `pim_work_completed` against fixed `0.90 × target_time` (`M1`).

#### A. `SPEC CPU2006` (Aggregate Across Channels `0..3`)

| Policy | Host Reqs (`RD` + `WR`) | `PIM_RD` Reqs | Mode `PREA` | Ref `PREA` | `ACT_est` (`Miss+Conf`) | Row Hits (`H`) | Misses / Conflicts (`M / C`) | Host Row-Hit % | PIM Row-Hit % | Total Row-Hit % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`PIM-Only`** | `0` (`0 + 0`) | `262,144` | `0` | `252` | `4,096` | `258,048` | `4,096 / 0` | — | `98.44%` | `98.44%` |
| **`Baseline`** | `2,229,862` (`1,669,051 + 560,811`) | `0` | `0` | `5,080` | `987,453` | `1,242,409` | `118,274 / 869,179` | `55.72%` | — | `55.72%` |
| **`FR-FCFS`** | `2,243,363` (`1,678,465 + 564,898`) | `262,144` | `5` | `5,364` | `998,521` | `1,506,986` | `123,723 / 874,798` | `55.67%` | `98.44%` | `60.15%` |
| **`Batch`** | `2,245,009` (`1,678,864 + 566,145`) | `262,144` | `13` | `5,375` | `999,422` | `1,507,731` | `123,841 / 875,581` | `55.66%` | `98.44%` | `60.14%` |
| **`ST-BLC`** | `2,264,465` (`1,692,110 + 572,355`) | `262,144` | `7,831` | `5,677` | `1,022,055` | `1,504,554` | `163,985 / 858,070` | `55.05%` | `98.44%` | `59.55%` |
| **`AT-BLC`** | `2,285,066` (`1,707,823 + 577,243`) | `262,144` | `7,740` | `5,713` | `1,024,752` | `1,522,458` | `148,776 / 875,976` | `55.33%` | `98.44%` | `59.77%` |
| **`E-BLC`** | `2,286,824` (`1,710,182 + 576,642`) | `262,144` | `7,864` | `5,663` | `1,026,619` | `1,522,349` | `151,659 / 874,960` | `55.29%` | `98.44%` | `59.72%` |

#### B. `SPEC CPU2026 Mix 0` & `Mix 1` (Aggregate Across Channels `0..3`)

| Mix / Policy | Host Reqs (`RD` + `WR`) | `PIM_RD` Reqs | Mode `PREA` | Ref `PREA` | `ACT_est` (`Miss+Conf`) | Row Hits (`H`) | Misses / Conflicts (`M / C`) | Host Row-Hit % | PIM Row-Hit % | Total Row-Hit % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Mix0 / Baseline`** | `2,030,762` (`1,507,765 + 522,997`) | `0` | `0` | `3,848` | `173,936` | `1,856,826` | `46,674 / 127,262` | `91.43%` | — | `91.43%` |
| **`Mix0 / FR-FCFS`** | `2,040,977` (`1,513,492 + 527,485`) | `262,144` | `13` | `4,132` | `180,550` | `2,122,571` | `51,120 / 129,430` | `91.35%` | `98.44%` | `92.16%` |
| **`Mix0 / Batch`** | `2,044,748` (`1,516,124 + 528,624`) | `262,144` | `12` | `4,148` | `181,627` | `2,125,265` | `51,287 / 130,340` | `91.32%` | `98.44%` | `92.13%` |
| **`Mix0 / ST-BLC`** | `2,070,094` (`1,539,216 + 530,878`) | `262,144` | `7,760` | `4,392` | `197,368` | `2,134,870` | `66,533 / 130,835` | `90.66%` | `98.44%` | `91.54%` |
| **`Mix0 / AT-BLC`** | `2,071,354` (`1,538,864 + 532,490`) | `262,144` | `7,423` | `4,405` | `195,813` | `2,137,685` | `64,333 / 131,480` | `90.74%` | `98.44%` | `91.61%` |
| **`Mix0 / E-BLC`** | `2,072,896` (`1,540,380 + 532,516`) | `262,144` | `7,482` | `4,419` | `197,056` | `2,137,984` | `64,923 / 132,133` | `90.69%` | `98.44%` | `91.56%` |
| **`Mix1 / Baseline`** | `1,267,752` (`931,668 + 336,084`) | `0` | `0` | `2,680` | `86,211` | `1,181,541` | `26,852 / 59,359` | `93.20%` | — | `93.20%` |
| **`Mix1 / FR-FCFS`** | `1,268,366` (`932,282 + 336,084`) | `262,144` | `4` | `2,932` | `90,428` | `1,440,082` | `31,257 / 59,171` | `93.19%` | `98.44%` | `94.09%` |
| **`Mix1 / Batch`** | `1,268,514` (`932,430 + 336,084`) | `262,144` | `7` | `2,948` | `90,427` | `1,440,231` | `31,296 / 59,131` | `93.19%` | `98.44%` | `94.09%` |
| **`Mix1 / ST-BLC`** | `1,285,728` (`949,644 + 336,084`) | `262,144` | `7,437` | `3,165` | `101,648` | `1,446,224` | `42,834 / 58,814` | `92.41%` | `98.44%` | `93.43%` |
| **`Mix1 / AT-BLC`** | `1,284,135` (`948,051 + 336,084`) | `262,144` | `7,378` | `3,153` | `101,238` | `1,445,041` | `42,647 / 58,591` | `92.44%` | `98.44%` | `93.45%` |
| **`Mix1 / E-BLC`** | `1,284,242` (`948,158 + 336,084`) | `262,144` | `7,505` | `3,136` | `101,394` | `1,444,992` | `42,563 / 58,831` | `92.42%` | `98.44%` | `93.44%` |

*(For `Mix 0 / Mix 1`, `PIM-Only` is identical at `262,144` `PIM_RD`, `Mode PREA = 0`, `Ref PREA = 252`, `ACT_est = 4,096`, `98.44%` hit rate.)*

---

## 4. Per-Channel Behavior (`Ch 0` – `Ch 3`) & Interleaving Verification

All host and PIM traffic is balanced across channels (~`25.0%` per channel) under `RoBaRaCoCh` with `addr_map_fix = on`:

### 4.1 `SPEC CPU2006` Per-Channel Breakdown (`Ch 0..Ch 3`)

Sources: [`ramulator/results/per_channel_breakdown.csv`](../ramulator/results/per_channel_breakdown.csv) and `ramulator/results/exp_*.stats`.

| Policy | Ch | Host Reqs (`RD/WR`) | PIM Reqs | Host Hit % | PIM Hit % | Total Hit % | `ACT_est` (`M+C`) | Mode `PREA` | HostLat (ns) | PIMLat (ns) | Host / PIM BW (GB/s) |
| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Baseline` | `0` | `556,963` | `0` | `55.70%` | — | `55.70%` | `246,728` | `0` | `118.80` | — | `7.195 / 0.000` |
| | `1` | `555,631` | `0` | `55.80%` | — | `55.80%` | `245,602` | `0` | `118.68` | — | `7.178 / 0.000` |
| | `2` | `555,538` | `0` | `55.69%` | — | `55.69%` | `246,157` | `0` | `119.24` | — | `7.176 / 0.000` |
| | `3` | `561,730` | `0` | `55.68%` | — | `55.68%` | `248,966` | `0` | `120.24` | — | `7.256 / 0.000` |
| `FR-FCFS` | `0` | `560,423` | `65,536` | `55.65%` | `98.44%` | `60.13%` | `249,564` | `2` | `118.69` | `101.84` | `6.754 / 0.790` |
| | `1` | `558,912` | `65,536` | `55.75%` | `98.44%` | `60.23%` | `248,320` | `1` | `118.94` | `101.85` | `6.736 / 0.790` |
| | `2` | `559,014` | `65,536` | `55.67%` | `98.44%` | `60.16%` | `248,837` | `1` | `119.00` | `101.84` | `6.737 / 0.790` |
| | `3` | `565,014` | `65,536` | `55.62%` | `98.44%` | `60.07%` | `251,800` | `1` | `120.07` | `101.84` | `6.810 / 0.790` |
| `Batch` | `0` | `560,829` | `65,536` | `55.58%` | `98.44%` | `60.06%` | `250,168` | `2` | `119.70` | `101.90` | `6.741 / 0.788` |
| | `1` | `559,298` | `65,536` | `55.74%` | `98.44%` | `60.21%` | `248,596` | `2` | `118.79` | `101.90` | `6.723 / 0.788` |
| | `2` | `559,457` | `65,536` | `55.67%` | `98.44%` | `60.15%` | `249,057` | `5` | `118.69` | `101.86` | `6.725 / 0.788` |
| | `3` | `565,425` | `65,536` | `55.68%` | `98.44%` | `60.12%` | `251,601` | `4` | `120.11` | `101.81` | `6.797 / 0.788` |
| `ST-BLC` | `0` | `565,406` | `65,536` | `55.00%` | `98.44%` | `59.52%` | `255,433` | `1,954` | `130.62` | `36.50` | `6.499 / 0.753` |
| | `1` | `563,952` | `65,536` | `55.11%` | `98.44%` | `59.62%` | `254,174` | `1,956` | `129.01` | `36.63` | `6.482 / 0.753` |
| | `2` | `563,999` | `65,536` | `54.99%` | `98.44%` | `59.51%` | `254,874` | `1,954` | `129.50` | `36.51` | `6.483 / 0.753` |
| | `3` | `571,108` | `65,536` | `55.08%` | `98.44%` | `59.54%` | `257,574` | `1,967` | `131.57` | `36.44` | `6.565 / 0.753` |
| **`AT-BLC`** | `0` | `570,589` | `65,536` | `55.31%` | `98.44%` | `59.75%` | `256,037` | `1,926` | `128.04` | `30.58` | `6.510 / 0.748` |
| | `1` | `569,067` | `65,536` | `55.34%` | `98.44%` | `59.79%` | `255,167` | `1,932` | `129.69` | `30.63` | `6.492 / 0.748` |
| | `2` | `569,192` | `65,536` | `55.33%` | `98.44%` | `59.78%` | `255,282` | `1,949` | `128.38` | `30.63` | `6.494 / 0.748` |
| | `3` | `576,218` | `65,536` | `55.36%` | `98.44%` | `59.76%` | `258,266` | `1,933` | `130.72` | `30.59` | `6.574 / 0.748` |
| **`E-BLC`** | `0` | `570,834` | `65,536` | `55.24%` | `98.44%` | `59.69%` | `256,534` | `1,972` | `128.17` | `30.97` | `6.562 / 0.753` |
| | `1` | `569,504` | `65,536` | `55.35%` | `98.44%` | `59.79%` | `255,321` | `1,958` | `127.89` | `30.95` | `6.547 / 0.753` |
| | `2` | `569,479` | `65,536` | `55.26%` | `98.44%` | `59.71%` | `255,822` | `1,965` | `127.73` | `30.93` | `6.547 / 0.753` |
| | `3` | `577,007` | `65,536` | `55.30%` | `98.44%` | `59.70%` | `258,942` | `1,969` | `129.31` | `30.92` | `6.633 / 0.753` |

### 4.2 `SPEC CPU2026` Per-Channel Breakdown (Mix 0, Mix 1, and Averaged CSV)

Sources: `ramulator/results/spec2026/exp_*_mix{0,1}.stats` and [`ramulator/results/spec2026/per_channel_breakdown.csv`](../ramulator/results/spec2026/per_channel_breakdown.csv). Every channel services **`65,536`** PIM requests across all co-execution policies (**`98.44%`** PIM hit rate across all 5 policies; `0` host requests in `PIM-Only`).

| Policy | Ch | `Mix 0` Host Reqs | `Mix 0` Host / Tot Hit % | `Mix 0` Mode `PREA` | `Mix 1` Host Reqs | `Mix 1` Host / Tot Hit % | `Mix 1` Mode `PREA` | Avg HostLat / PIMLat (ns) | Avg Host / PIM BW (GB/s) |
| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Baseline` | `0` | `507,885` | `91.43% / 91.43%` | `0` | `317,405` | `93.14% / 93.14%` | `0` | `84.59 / —` | `8.214 / 0.000` |
| | `1` | `507,479` | `91.44% / 91.44%` | `0` | `317,087` | `93.19% / 93.19%` | `0` | `84.48 / —` | `8.206 / 0.000` |
| | `2` | `507,615` | `91.43% / 91.43%` | `0` | `317,148` | `93.16% / 93.16%` | `0` | `84.23 / —` | `8.208 / 0.000` |
| | `3` | `507,783` | `91.44% / 91.44%` | `0` | `316,112` | `93.31% / 93.31%` | `0` | `83.81 / —` | `8.197 / 0.000` |
| `FR-FCFS` | `0` | `510,437` | `91.33% / 92.14%` | `3` | `317,561` | `93.14% / 94.05%` | `1` | `85.00 / 101.71` | `7.428 / 1.223` |
| | `1` | `510,032` | `91.37% / 92.17%` | `3` | `317,251` | `93.17% / 94.07%` | `1` | `84.90 / 101.71` | `7.422 / 1.223` |
| | `2` | `510,164` | `91.36% / 92.17%` | `4` | `317,301` | `93.17% / 94.07%` | `1` | `84.28 / 101.70` | `7.423 / 1.223` |
| | `3` | `510,344` | `91.36% / 92.17%` | `3` | `316,253` | `93.30% / 94.18%` | `1` | `84.29 / 101.71` | `7.413 / 1.223` |
| `Batch` | `0` | `511,375` | `91.32% / 92.13%` | `3` | `317,576` | `93.15% / 94.05%` | `2` | `85.16 / 101.57` | `7.402 / 1.218` |
| | `1` | `510,968` | `91.33% / 92.13%` | `3` | `317,287` | `93.16% / 94.06%` | `2` | `84.96 / 101.57` | `7.396 / 1.218` |
| | `2` | `511,125` | `91.32% / 92.13%` | `3` | `317,328` | `93.18% / 94.08%` | `2` | `84.64 / 101.57` | `7.398 / 1.218` |
| | `3` | `511,280` | `91.31% / 92.12%` | `3` | `316,323` | `93.29% / 94.17%` | `1` | `84.39 / 101.57` | `7.388 / 1.218` |
| `ST-BLC` | `0` | `517,711` | `90.66% / 91.53%` | `1,930` | `321,611` | `92.35% / 93.38%` | `1,855` | `96.14 / 31.98` | `7.125 / 1.156` |
| | `1` | `517,286` | `90.69% / 91.56%` | `1,944` | `321,358` | `92.44% / 93.46%` | `1,858` | `94.89 / 31.82` | `7.119 / 1.156` |
| | `2` | `517,485` | `90.66% / 91.53%` | `1,949` | `321,462` | `92.42% / 93.44%` | `1,870` | `95.32 / 31.85` | `7.122 / 1.156` |
| | `3` | `517,612` | `90.65% / 91.52%` | `1,937` | `321,297` | `92.43% / 93.45%` | `1,854` | `95.18 / 31.87` | `7.121 / 1.156` |
| **`AT-BLC`** | `0` | `518,029` | `90.77% / 91.63%` | `1,841` | `321,212` | `92.38% / 93.40%` | `1,858` | `94.89 / 30.48` | `7.116 / 1.155` |
| | `1` | `517,584` | `90.80% / 91.66%` | `1,847` | `320,952` | `92.50% / 93.50%` | `1,827` | `93.33 / 30.43` | `7.110 / 1.155` |
| | `2` | `517,805` | `90.82% / 91.67%` | `1,802` | `321,064` | `92.36% / 93.39%` | `1,899` | `94.93 / 30.43` | `7.113 / 1.155` |
| | `3` | `517,936` | `90.59% / 91.47%` | `1,933` | `320,907` | `92.51% / 93.52%` | `1,794` | `96.98 / 30.39` | `7.112 / 1.155` |
| **`E-BLC`** | `0` | `518,411` | `90.65% / 91.53%` | `1,903` | `321,244` | `92.38% / 93.41%` | `1,870` | `96.34 / 30.42` | `7.121 / 1.156` |
| | `1` | `517,994` | `90.82% / 91.67%` | `1,773` | `320,979` | `92.43% / 93.45%` | `1,902` | `92.89 / 30.33` | `7.115 / 1.156` |
| | `2` | `518,183` | `90.74% / 91.60%` | `1,872` | `321,089` | `92.42% / 93.44%` | `1,873` | `92.64 / 30.44` | `7.117 / 1.156` |
| | `3` | `518,308` | `90.56% / 91.44%` | `1,934` | `320,930` | `92.47% / 93.49%` | `1,860` | `96.40 / 30.46` | `7.117 / 1.156` |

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
| **Absolute Host Slowdown, `Host BW`, and `PIM_Completion` differ from ComPASS Fig. 8 (`7.76×`–`10.75×` PIM gains vs. `non-PIM`, `50 ms` token budget)** | **Workload**, **Mapping**, & **Bus Abstraction** | ComPASS evaluates `SPEC CPU2017` + `GAPBS` with full `GPT-3 6.7B` channel-wide `PIM-ACT` (`nRCD+1`, no DQ occupancy during MACs). Ramulator models a **bus/controller-level abstraction** over JEDEC `LPDDR5-6400` (`RD` occupies DQ for `nBL = 8`, giving a `533,059`-tick bus floor, and `Command::PREA` operates per-rank `M3`), paired with a `65,536`-req/channel (`8 MiB`) stream against a dynamically scaled **`2.15 × PIM-Only` = `1,146,077`-tick** target. Note also that host execution continues after PIM completes (`M4`, ~`6.5M` cycles host-only tail on `SPEC2006`). |
| **`ST-BLC` (`N=64, P=64`) misses deadline on both suites (`1.467×` / `1.041×`) while `AT-BLC` and `E-BLC` meet QoS (`0.904×–0.948×`)** | **Workload** & **Simulator Implementation** | Under real per-rank `Command::PREA` turnaround penalties (`nRAS + nRPab + nRCD`), fixed `ST-BLC` exceeds `1,146,077` ticks (`1,680,936` on `SPEC2006`; `1,270,461` on `SPEC2026` Mix 0). ComPASS-faithful `AT-BLC` (`0.90T`, `d=8`) passes on both suites (`1,051,727` and `1,036,300` ticks, `0` misses), while `E-BLC` lowers host slowdown further (`6.98%` vs `7.80%` on `SPEC2006`; `3.21%` vs `3.81%` on `SPEC2026`) via cross-rank BLP bypasses. |
| **`FR-FCFS`/`Batch` beat `AT-BLC`/`E-BLC` on `SPEC2006` (`5.79%–5.80%` vs `6.98%–7.80%`) yet lose sharply on `SPEC2026` (`8.45%–8.83%` vs `3.21%–3.81%`)** | **Workload** & **Simulator Implementation** (`PREA` + `32`-entry queue + `PAR-BS`) | On `55.7%` row-hit `SPEC2006` (`987K` `ACT_est` misses/conflicts vs `86K–174K` on `SPEC2026`), shared-queue `FR-FCFS`/`Batch` drain the `98.44%`-hit PIM burst upfront (`5–13` mode `PREA`s, `~532K` ticks), leaving `~87%` of total runtime interference-free, whereas turn-based `BLC` incurs `7,740–7,864` rank-wide `PREA`s disrupting `SPEC2006`'s open streams and miss/conflict bursts. On `91.4%–93.2%` row-hit `SPEC2026`, `FR-FCFS`/`Batch` slow host by `8.83%`/`8.45%`, giving `E-BLC` a `>2.6×–2.75×` lower host slowdown (`3.21%`) with `0/2` misses. (Earlier `Batch` `20.33%` slowdown was traced to a non-work-conserving `else if (!batch_has_any)` bug and fixed to standard work-conserving `PAR-BS`.) |
| **`FR-FCFS`/`Batch` `PIMLat` (`101.6–101.9 ns`) exceeds `BLC` (`30.4–36.5 ns`) even with `32`-entry `readq` (`M5`)** | **Simulator Implementation** (Admission Queueing) | Measuring `pim_exec_latency_avg` (`depart - first_cmd_clk`, including mode-switch `PREA` `N2`) confirms nearly identical DRAM service latency (**`20.97–21.24 ns`**) across all five policies (`+0.25 ns` in `BLC` from amortized mode-switch `PREA`s). The higher `depart - arrive` `PIMLat` in `FR-FCFS`/`Batch` comes from queueing inside the shared `32`-entry `readq` vs. the `2`-entry `pim_q`. |
| **CPU:DRAM clock ratio fixed at `1:1` (`3.20 GHz` CPU vs. ComPASS `2.4 GHz` CPU) & `LPDDR5_8Gb_x16` default vs. `12Gb`** | **Timing Assumption** & **Architectural Difference** | `#4` standardizes `tCK_sim = 0.3125 ns` (`WCK = 3200 MHz`, `CK = 800 MHz`) with `cpu_tick:mem_tick = 1:1` (`3.20 GHz` CPU) rather than the paper's `2.4 GHz` CPU (`3:1` relative to `800 MHz` CK). `LPDDR5_8Gb_x16` remains active default per TA instruction while Micron/Rayson `LPDDR5_12Gb_x16` (`49,152` rows, `tRFCab=280 ns`, `tRFCpb=140 ns`) and `nPBR2PBR=288`, `nPBR2ACT=24` are implemented and verified. |
