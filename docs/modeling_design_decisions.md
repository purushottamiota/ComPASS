# Ramulator & ComPASS Modeling & Design Decisions

**Scope:** Consolidated technical specification of the architectural, timing, protocol, scheduling, workload, and evaluation design decisions in `ramulator/` for the ComPASS baseline (`2.40 GHz / 3:4` primary + `3.20 GHz / 1:1` sensitivity, N:P turn-length verification, `AT-BLC` issued-request pacing with per-job delta reset, `50%` vs `100%` shared-queue comparison, `d × λ` grid, `Low`/`Medium`/`High` intensity mixes, and bit-identical `E-BLC [all flags off] == AT-BLC` verification).

---

## 1. Verified Benchmark Tables (`2.40 GHz / 3:4` Primary, `SPEC CPU2006` & `SPEC CPU2026`)

Ref: `PIM_Only = 709,928` ticks (`0.2219 ms`, `Active BW = 37.81 GB/s`), `2.15x Target = 1,526,345` ticks (`0.4770 ms`), `3.0x Target = 2,129,784` ticks (`0.6656 ms`).  
*(Note: Secondary `1:1 / 3.20 GHz` regression & sensitivity tables live in [`ramulator/results/spec2006/sensitivity_3.2ghz/`](../ramulator/results/spec2006/sensitivity_3.2ghz/).)*

### 1.1 `SPEC CPU2006` (`2.15x` Default Target, `2.40 GHz`) — [`spec2006/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `MeanH_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`P95/Tgt`, `QoS%`) | `PerJobXtra` (DRAM) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `16.1233` | `0.00%` | `1.0000x` (`1.0000x`) | `30.40` (`—`) | `0.924` (`0.00`) | `—` | `0` (`—`) | `—` | `—` | `—` | `—` | `0` | `5,445,039` |
| **`FR-FCFS` (`50%`)** | `9.7309` | `39.65%` | `0.5351x` (`0.5215x`) | `14.91` (`14.29`) | `1.019` (`0.95`) | `14.03` (`27.06`) | `113,974` (`14,839.1`) | `—` | `60,960.0` | `1,969,476` (`1.290x`) | `1.355x` (`1.344x`, `0.0%`) | `978,368` | `11,705,907` |
| **`Batch` (`50%`)** | `8.0118` | `50.31%` | `0.4363x` (`0.4247x`) | `12.39` (`11.14`) | `1.002` (`0.59`) | `15.71` (`25.92`) | `155,653` (`16,278.5`) | `—` | `36,994.6` | `1,755,105` (`1.150x`) | `1.250x` (`1.220x`, `0.0%`) | `1,137,350` | `14,499,542` |
| **`ST-BLC`** | **`9.9466`** | **`38.31%`** | **`0.5490x`** (**`0.5368x`**) | **`15.66`** (**`14.89`**) | `0.984` (`0.72`) | `15.32` (`24.68`) | `93,983` (`11,752.8`) | `62.3` | `4,684.0` | `1,756,370` (`1.151x`) | `1.173x` (`1.166x`, `0.0%`) | `930,593` | `11,028,595` |
| **`AT-BLC`** | `9.5241` | `40.93%` | `0.5327x` (`0.5223x`) | `15.53` (`10.52`) | **`0.957`** (**`0.41`**) | **`19.60`** (**`24.64`**) | **`89,745`** (**`11,381.0`**) | `36.0` | **`1,513.8`** | **`1,373,911`** (**`0.900x`**) | **`0.910x`** (**`0.909x`**, **`100.0%`**) | **`923,895`** | `10,988,409` |

### 1.2 `SPEC CPU2026` (`2.15x` Target, `2.40 GHz`, 2-Mix Avg) — [`spec2026/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `MeanH_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`P95/Tgt`, `QoS%`) | `PerJobXtra` (DRAM) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `45.3503` | `0.00%` | `1.0000x` (`1.0000x`) | `37.34` (`—`) | `0.136` (`0.00`) | `—` | `0` (`—`) | `—` | `—` | `—` | `—` | `0` | `3,162,550` |
| **`FR-FCFS` (`50%`)** | `38.0702` | `16.08%` | `0.7803x` (`0.7333x`) | `16.34` (`10.18`) | `0.273` (`1.33`) | `19.70` (`26.08`) | `87,728` (`15,420.8`) | `—` | `27,454.8` | `1,429,412` (`0.937x`) | `1.048x` (`1.044x`, `75.0%`) | `1,068,213` | `7,969,508` |
| **`Batch` (`50%`)** | `36.3752` | `19.93%` | `0.7397x` (`0.6899x`) | `15.53` (`9.82`) | `0.259` (**`1.15`**) | **`19.78`** (`25.45`) | `91,877` (`15,230.2`) | `—` | `20,902.4` | `1,426,820` (`0.935x`) | `1.062x` (`1.030x`, `83.3%`) | `1,114,728` | `8,476,599` |
| **`ST-BLC`** | `39.2032` | `13.58%` | `0.8136x` (`0.7792x`) | `18.73` (**`15.32`**) | `0.251` (`1.66`) | `16.71` (`24.73`) | `58,902` (`11,669.2`) | `55.1` | **`1,102.5`** | `1,610,092` (`1.055x`) | `1.095x` (`1.089x`, `30.0%`) | `990,334` | `6,906,858` |
| **`AT-BLC`** | **`39.5019`** | **`12.87%`** | **`0.8197x`** (**`0.7847x`**) | **`18.82`** (`11.94`) | **`0.238`** (`1.53`) | `19.44` (**`24.69`**) | **`56,650`** (**`11,397.6`**) | `40.8` | `2,253.9` | **`1,382,226`** (**`0.906x`**) | **`0.916x`** (**`0.913x`**, **`100.0%`**) | **`986,333`** | `6,861,298` |

### 1.3 `SPEC CPU2006` (`3.0x` Lighter QoS Regime, `2.40 GHz`, `Target = 2,129,784` ticks) — [`spec2006/target3.0/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` | Mode PREAs (`PREA/Job`) | `MeanH_T` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`QoS%`) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FR-FCFS` (`50%`)** | `10.6774` | `33.78%` | `0.6260x` (`0.6217x`) | `18.40` (`13.11`) | `0.986` | `68,969` (`15,214.6`) | `—` | `2,114,058` (`0.993x`) | `1.074x` (`60.0%`) | `9,199,158` |
| **`Batch` (`50%`)** | `9.4287` | `41.52%` | `0.5419x` (`0.5362x`) | `15.82` (`10.51`) | **`0.961`** | `86,764` (`16,098.2`) | `—` | `1,749,121` (`0.821x`) | `0.840x` (`100.0%`) | `11,163,229` |
| **`ST-BLC`** | **`11.0660`** | **`31.37%`** | **`0.6507x`** (**`0.6472x`**) | **`19.28`** (`14.80`) | `0.965` | **`56,169`** (`11,749.8`) | `62.1` | **`1,749,410`** (**`0.821x`**) | **`0.824x`** (**`100.0%`**) | `8,749,680` |
| **`AT-BLC`** | `10.9481` | `32.10%` | `0.6350x` (`0.6296x`) | `18.59` (**`15.14`**) | `0.969` | `58,175` (**`11,668.8`**) | `71.0` | `1,929,490` (`0.906x`) | `0.914x` (`100.0%`) | `9,158,055` |

*(†Each metric bolds best-in-column across the baseline policies (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`). `ST-BLC` has the lowest raw slowdown on `SPEC2006` (`38.31%` while missing QoS at `2.15x`; `31.37%` vs. `AT-BLC` `32.10%` at `3.0x` because early PIM completion yields unconstrained idle-pause host cycles, whereas spending large `3.0x` slack to slow PIM down trades idle FR-FCFS cycles for active mode-switch cycles). `AT-BLC` is the only policy meeting `100.0%` QoS at `2.15x` on `SPEC2006` and achieves the lowest slowdown (`12.87%` vs `13.58%` `ST-BLC`) and `100.0%` QoS on `SPEC2026`. `E-BLC` hooks in `Controller.h` match `AT-BLC` bit-for-bit with all `eblc_*` flags `off` and are gated behind `--include-eblc` in `evaluate_policies.py` for future BLP/QoS/PREA extensions.)*

---

## 2. Active Modeling & Design Decisions

### Decision Group A — Clock Domain, Processor Pipeline & Termination
1. **Primary CPU:DRAM Tick Ratio = `3:4` (`2.40 GHz` CPU vs. `3200 MHz` WCK / `800 MHz` CK):** [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg), [`Main.cpp`](../ramulator/src/Main.cpp). `tCK_sim = 0.3125 ns`. Secondary `1:1` (`3.20 GHz`) sensitivity is preserved via `--cpu-tick 1 --mem-tick 1` in [`sensitivity_3.2ghz`](../ramulator/results/spec2006/sensitivity_3.2ghz/).
2. **`16`-Core OOO Model (`cache = no`, Filtered Pin Traces, `translation = Random`):** [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp), [`Memory.h`](../ramulator/src/Memory.h). `ipc = 4`, `ROB = 128`, per-`Trace` writeback tracking, and `srand(0)` deterministic 4 KB random page mapping (`addr_overflow_requests == 0`). `Core::receive()` filters strictly by `if (req.coreid != id) return;` and each `64 B` host cache line (`host_line_bursts = 2`) splits into `(b0, b1)`, waking the ROB only when **both** bursts complete.
1. **Warmup Isolation & Termination:** `warmup_insts = 200,000` runs forced host-only `FR-FCFS` (`Controller.h`) so all policies exit warmup identically (`567,749` DRAM ticks on `SPEC2006`; `172,341` on `SPEC2026` at `3:4`). `expected_limit_insts = 2,000,000` with `early_exit = on`; `Core::tick()` increments `cpu_inst` per filtered trace line/writeback, and per-core IPC uses captured `record_insts / record_cycs` at the `2M` checkpoint (`per_core_time_to_limit.csv`).
4. **Headline Metrics & Unit Consistency:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py). Steady-state (`jobs >= 1`) `Stdy/Tgt`, `ExecLat`, `Harmonic_Speedup`, `Worst_Core_Slowdown_Pct`, `Ch_PIM_Comp_StdDev_Ticks`, `ACTs_Per_Host_Line`, `Wasted_ACTs_Per_Switch`, and `PerJob_Extra_Cyc` (using `dram_cycles`, matching `PIM_Only_Ticks` in DRAM ticks) are primary.

### Decision Group B — LPDDR5 Geometry, AC Timings & Channel-Wide `PREA` Scope
1. **Organization & Mapping:** `LPDDR5_8Gb_x16 @ LPDDR5_6400`, `4 Ch × 2 Ranks × 4 BG × 4 Banks/BG` (`1<<15` rows, `2 KB` page, `8.00 GiB`, `51.2 GB/s`), `RoBaRaCoCh`.
2. **AC Timings (`0.3125 ns` ticks) & Cross-Rank Turnaround Alignment:** [`LPDDR5.h`](../ramulator/src/LPDDR5.h) & [`LPDDR5.cpp`](../ramulator/src/LPDDR5.cpp). Updated for regeneration to JESD209-5C Table 339 WCK equivalents (`nBL=8`, `nCL=68`, `nRCD=60`, `nRPpb=60`, **`nRPab=68`**, `nCWL=36`, **`nRAS=136`**, `nRC=196`, **`nRTP=24`**, `nWR=112`, `WR->PRE/PREA = 160` incl. `+4` WCK / `1 CK`, `nREFI=12,480`, `nRFCab=672` `8Gb`), plus sibling-rank `RD->WR` (`48` WCK), `WR->WR` (`10` WCK), `WR->RD`, and rank refresh safety (`ACT->REF = nRC`, `RDA/WRA->REF`, `REF->PREA = nRFCab`). *(Archived tables above predating the JESD209-5C rebuild used the earlier `nCL=58`, `nCWL=30`, `nWR=60` preset.)*
3. **Channel-Wide Mode (`pim_scope = channel` Default) & Rank-Scope Assumption:** [`Controller.h`](../ramulator/src/Controller.h). Per ComPASS §5.1 (*"PIM-ACT changes the state of all banks within a channel"*), ALL baseline policies use `channel_in_pim_mode` + atomic `channel_switch_in_progress`. `pim_scope = rank` (independent per-rank `CS0`/`CS1` `PREA` domains via `rank_in_pim_mode`) is treated as an explicit architectural assumption beyond ComPASS §5.1 and isolated cleanly via `Delta_Scope` (`AT-BLC (rank) - AT-BLC (channel)`) in the BLP attribution waterfall.

### Decision Group C — PIM Execution Model, Periodic Release & Schedulers
1. **Sequential `PIM_READ` Stream + DQ Occupancy + §4.1/§5.1 Serialization:** `65,536` `PIM_READ`s/ch/job (`1,024` 64-col rows), `nBL = 8` DQ occupancy, row-boundary `Command::PREA` (`PIM_Row_PREAs`), and `+4`-tick `PIM-ACT` `tRCD` decode penalty -> `PIM-Only = 709,928` ticks at `3:4` (`37.81 GB/s`).
2. **Dynamic Target, Fixed Periodic Release (`0.83` Duty Cycle) & Tail Misses:** `pim_target_time = 2.15 × PIM_Only = 1,526,345` ticks at `3:4` (`3.0x = 2,129,784`); `next_pim_job_release_clk = max(clk, sched_start + period)` where `period = round(T / 0.83)`. Deadlines (`Wrst/Tgt`, `QoS%`, `Stdy/Tgt`) are evaluated against the fixed arrival schedule (`s0 + j * period`), including expired unfinished tail jobs (`s0 + j * period + T <= dram_cycles`). Idle pauses run unconstrained Host `FR-FCFS`.
3. **Shared-Queue Baselines (`50%` vs `100%` Cap):** `readq/writeq = 64/64`; `FR-FCFS` & `Batch` (`batch_size = 64`, `current_batch_id > 0` guarded) default to `pim_readq_cap = 0.50` (`<= 32/64`), with `1.00` (`100%`) reported in [`sharedq_100pct`](../ramulator/results/spec2006/sharedq_100pct/summary_table.txt).
4. **Symmetric `32 B` Turn Quotas & Unified `BLC` Core (`AT-BLC` & `E-BLC`):** `pim_q.max = 2`, `P_limit = 64` (fixed per ComPASS §5.4), `N_limit = 64 ∈ [16, 128]` count `32 B` bursts (`(type, line)` pairing keeps `64 B` cache lines atomic). `AT-BLC` resets `last_epoch_delta = 0.0` at every job release and tracks `W_cur = pim_job_work_issued` (`d = 8`, `λ = 0.01` validated by [`grid_dl`](../ramulator/results/spec2006/grid_dl/parameter_sweep_dl_grid.csv)); `slack` is logged to timeline CSVs only (not used in `AT-BLC` control). `E-BLC` puts clamped host quota (`min(N_max, N_limit + lent)`) in `compute_host_turn_quota()`, bounds consumed lending bursts by granted bursts (`eblc_lent_consumed_bursts <= eblc_lent_granted_bursts`), and gates features on 4 default-`off` flags (`eblc_lending`, `eblc_blp`, `eblc_qos` implemented per [`eblc_qos_control_design_and_results.md`](./eblc_qos_control_design_and_results.md), and `eblc_prea_look` implemented per [`eblc_prea_lookahead_design_and_results.md`](./eblc_prea_lookahead_design_and_results.md)). Note that `1.25x` infeasibility (`Wrst/Tgt = 1.268x`) is specific to `AT-BLC` under fixed `P = 64` and `N_min = 16` (`ST-BLC` at `N=16, P=128` keeps worst jobs down to `885K–897K` vs. `887K` target, while `E-BLC (eblc_qos)` escalates `P = 128` via `compute_pim_turn_quota()`).

---

## 3. Open Architectural Questions & Next-Phase Extensions

1. **Physical DQ Occupancy vs. In-Memory Compute (`PIM-ACT` + `nBL=8`):** Current modeling charges *both* `524,288` DQ burst ticks *and* `352,752` rank-wide row-boundary `PREA` stall ticks per PIM job (`709,928` `PIM-Only` ticks at `3:4`), leaving `Beats_Serial_Bound = False` across the baseline suites (`PerJobXtra` `924K–986K > 709,928`, except `LOW` intensity `589,945`) as a structural property of the channel-wide, bus-bound (`nBL = 8`) PIM baseline. Evaluating DQ-free MAC bursts (`PIM-Only ~ 350K–420K` ticks per ComPASS §4.1/§5.1) vs. DQ-read PIM is an important sensitivity axis for follow-on work.
2. **Per-Bank / Bank-Group (`4 BG`) Mode Isolation + `PREA` Lookahead (`eblc_prea_look`):** Under strict channel-wide mode (`pim_scope = channel`), `AT-BLC` pays `89.7K` (`SPEC2006`) and `56.7K` (`SPEC2026`) Mode `PREA`s (`9.2M` stall cycles on `SPEC2006`, `5.8M` on `SPEC2026`). Rank-level isolation (`eblc_blp`) + Section 4.2 slack-aware QoS control (`eblc_qos`, see [`eblc_qos_control_design_and_results.md`](./eblc_qos_control_design_and_results.md)) + `eblc_prea_look` are implemented (`E-BLC` archived against pre-JESD209-5C baselines); `BG`-level (`4 BG`) isolation remains a next-phase lever to break further below the serial bound.
3. **`1:1` (`3.20 GHz` CPU) vs. `3:4` (`2.40 GHz` CPU) Host Pressure:** Under `3:4` (`2.40 GHz` CPU) + `translation = Random` (`srand(0)`), measured standalone host bandwidth is **`30.40 GB/s` (`59.4%` of `51.2 GB/s` peak)** on `SPEC CPU2006` (`30.64 GB/s` / `59.9%` at `1:1`; earlier pre-fix `translation = None` runs reported `31.04 GB/s` with `~64%` virtual-address aliasing) and **`37.34 GB/s` (`72.9%` of peak)** on `SPEC CPU2026` (`Low = 14.72 GB/s / 28.8%`, `Medium = 30.87 GB/s / 60.3%`, `High = 33.84 GB/s / 66.1%`). Stepping down from `1:1` to `3:4` reduces `AT-BLC` slowdown (`41.53% -> 40.93%`) while high-intensity `SPEC2006` still exercises the tight `N_limit` headroom regime.

---

## 4. Key Implementation & Result References

1. [`ramulator/configs/LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg)
2. [`ramulator/src/Controller.h`](../ramulator/src/Controller.h) (`Controller::tick`, `find_best_req`, `get_mode_aware_cmd`, `issue_cmd`, `compute_host_turn_quota`, `record_pim_completion`, `finish`)
3. [`ramulator/src/Main.cpp`](../ramulator/src/Main.cpp) & [`ramulator/evaluate_policies.py`](../ramulator/evaluate_policies.py)
4. [`ramulator/results/spec2006/target2.15/summary_table.txt`](../ramulator/results/spec2006/target2.15/summary_table.txt), [`ramulator/results/spec2026/target2.15/summary_table.txt`](../ramulator/results/spec2026/target2.15/summary_table.txt), & [`ramulator/results/spec2006/target3.0/summary_table.txt`](../ramulator/results/spec2006/target3.0/summary_table.txt)
