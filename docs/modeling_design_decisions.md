# Ramulator & ComPASS Modeling & Design Decisions

**Scope:** Consolidated technical specification of the architectural, timing, protocol, scheduling, workload, and evaluation design decisions in `ramulator/` for the ComPASS baseline (`2.40 GHz / 3:4` primary + `3.20 GHz / 1:1` sensitivity, N:P turn-length verification, `AT-BLC` issued-request pacing with per-job delta reset, `50%` vs `100%` shared-queue comparison, `d × λ` grid, `Low`/`Medium`/`High` intensity mixes, and bit-identical `E-BLC [all flags off] == AT-BLC` verification).

---

## 1. Verified Benchmark Tables (`2.40 GHz / 3:4` Primary, `SPEC CPU2006` & `SPEC CPU2026`)

Ref: `PIM_Only = 700,102` ticks (`0.2188 ms`, `Active BW = 38.34 GB/s`), `2.15x Target = 1,505,219` ticks (`0.4704 ms`), `3.0x Target = 2,100,306` ticks (`0.6563 ms`).  
*(Note: Secondary `1:1 / 3.20 GHz` regression & sensitivity tables live in [`ramulator/results/spec2006/sensitivity_3.2ghz/`](../ramulator/results/spec2006/sensitivity_3.2ghz/).)*

### 1.1 `SPEC CPU2006` (`2.15x` Default Target, `2.40 GHz`) — [`spec2006/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `MeanH_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`P95/Tgt`, `QoS%`) | `PerJobXtra` (DRAM) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `16.7262` | `0.00%` | `1.0000x` (`1.0000x`) | `32.09` (`—`) | `0.928` (`0.00`) | `—` | `0` (`—`) | `—` | `—` | `—` | `—` | `0` | `5,088,456` |
| **`FR-FCFS` (`50%`)** | `9.9199` | `40.69%` | `0.5256x` (`0.5118x`) | `15.34` (`14.83`) | `1.026` (`1.04`) | `14.97` (`23.82`) | `106,339` (`14,283.9`) | `—` | `28,746.0` | `1,859,033` (`1.235x`) | `1.273x` (`1.264x`, `0.0%`) | `990,907` | `11,302,768` |
| **`Batch` (`50%`)** | `8.0893` | `51.64%` | `0.4275x` (`0.4169x`) | `13.02` (`11.88`) | `1.010` (`0.64`) | `16.25` (`22.76`) | `149,558` (`16,592.5`) | `—` | `21,846.4` | `1,724,350` (`1.146x`) | `1.213x` (`1.205x`, `0.0%`) | `1,138,360` | `13,690,248` |
| **`ST-BLC`** | **`10.6735`** | **`36.19%`** | **`0.5674x`** (**`0.5544x`**) | **`16.99`** (**`15.64`**) | `0.988` (`0.76`) | `16.19` (`21.41`) | `87,818` (`11,771.7`) | `62.0` | `4,928.1` | `1,663,256` (`1.105x`) | `1.114x` (`1.112x`, `0.0%`) | `896,561` | `10,107,819` |
| **`AT-BLC`** | `10.2275` | `38.85%` | `0.5519x` (`0.5416x`) | `16.70` (`11.91`) | **`0.965`** (**`0.47`**) | **`19.79`** (**`21.40`**) | **`86,190`** (**`11,539.8`**) | `39.9` | **`1,729.2`** | **`1,363,386`** (**`0.906x`**) | **`0.918x`** (**`0.918x`**, **`100.0%`**) | **`882,138`** | `10,077,907` |

### 1.2 `SPEC CPU2026` (`2.15x` Target, `2.40 GHz`, 2-Mix Avg) — [`spec2026/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `MeanH_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`P95/Tgt`, `QoS%`) | `PerJobXtra` (DRAM) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `45.5088` | `0.00%` | `1.0000x` (`1.0000x`) | `39.35` (`—`) | `0.133` (`0.00`) | `—` | `0` (`—`) | `—` | `—` | `—` | `—` | `0` | `3,007,124` |
| **`FR-FCFS` (`50%`)** | `38.1648` | `16.18%` | `0.7808x` (`0.7354x`) | `17.80` (`10.62`) | `0.258` (`1.35`) | `20.14` (`22.84`) | `79,742` (`15,277.3`) | `—` | `14,618.1` | `1,385,883` (`0.921x`) | `1.039x` (`1.028x`, `72.7%`) | `1,058,574` | `7,373,740` |
| **`Batch` (`50%`)** | `36.6451` | `19.62%` | `0.7432x` (`0.6924x`) | `16.42` (`10.23`) | `0.253` (**`1.16`**) | `20.17` (`22.24`) | `88,078` (`15,474.3`) | `—` | `19,872.9` | `1,375,756` (`0.914x`) | `1.082x` (`1.038x`, `83.3%`) | `1,089,928` | `7,911,799` |
| **`ST-BLC`** | `39.4412` | `13.37%` | `0.8169x` (`0.7833x`) | **`19.92`** (**`15.90`**) | `0.246` (`1.65`) | `18.21` (`21.43`) | `57,886` (`11,654.5`) | `53.4` | **`2,310.3`** | `1,481,124` (`0.984x`) | `1.033x` (`1.032x`, `33.3%`) | `936,458` | `6,490,226` |
| **`AT-BLC`** | **`39.7954`** | **`12.54%`** | **`0.8241x`** (**`0.7892x`**) | `19.84` (`12.93`) | **`0.237`** (`1.55`) | **`20.29`** (**`21.42`**) | **`56,872`** (**`11,407.0`**) | `42.1` | `4,582.1` | **`1,324,528`** (**`0.880x`**) | **`0.921x`** (**`0.916x`**, **`100.0%`**) | **`934,094`** | `6,509,976` |

### 1.3 `SPEC CPU2006` (`3.0x` Lighter QoS Regime, `2.40 GHz`, `Target = 2,100,306` ticks) — [`spec2006/target3.0/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` | Mode PREAs (`PREA/Job`) | `MeanH_T` | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`QoS%`) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FR-FCFS` (`50%`)** | `11.0035` | `34.21%` | `0.6221x` (`0.6182x`) | `19.06` (`14.16`) | `0.992` | `64,495` (`14,450.5`) | `—` | `2,031,952` (`0.968x`) | `1.003x` (`75.0%`) | `8,788,898` |
| **`Batch` (`50%`)** | `9.6079` | `42.56%` | `0.5351x` (`0.5299x`) | `16.29` (`11.49`) | `0.970` | `87,897` (`16,376.7`) | `—` | `1,740,571` (`0.829x`) | `0.934x` (`100.0%`) | `10,797,384` |
| **`ST-BLC`** | **`11.6783`** | **`30.18%`** | **`0.6607x`** (**`0.6570x`**) | **`21.09`** (`15.57`) | **`0.967`** | **`50,108`** (`11,770.2`) | `61.9` | **`1,659,812`** (**`0.790x`**) | **`0.792x`** (**`100.0%`**) | `7,917,929` |
| **`AT-BLC`** | `11.6362` | `30.43%` | `0.6504x` (`0.6448x`) | `20.30` (**`16.84`**) | `0.973` | `53,342` (**`11,713.9`**) | `77.1` | `1,912,314` (`0.910x`) | `0.912x` (`100.0%`) | `8,391,956` |

*(†Each metric bolds best-in-column across the baseline policies (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`). `ST-BLC` has the lowest raw slowdown on `SPEC2006` (`36.19%` while missing QoS at `2.15x`; `30.18%` vs. `AT-BLC` `30.43%` at `3.0x` because early PIM completion yields unconstrained idle-pause host cycles, whereas spending large `3.0x` slack to slow PIM down trades idle FR-FCFS cycles for active mode-switch cycles). `AT-BLC` is the only policy meeting `100.0%` QoS at `2.15x` on `SPEC2006` and achieves the lowest slowdown (`12.54%` vs `13.37%` `ST-BLC`) and `100.0%` QoS on `SPEC2026`. `E-BLC` hooks in `Controller.h` match `AT-BLC` bit-for-bit with all `eblc_*` flags `off` and are gated behind `--include-eblc` in `evaluate_policies.py` for future BLP/QoS/PREA extensions.)*

---

## 2. Active Modeling & Design Decisions

### Decision Group A — Clock Domain, Processor Pipeline & Termination
1. **Primary CPU:DRAM Tick Ratio = `3:4` (`2.40 GHz` CPU vs. `3200 MHz` WCK / `800 MHz` CK):** [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg), [`Main.cpp`](../ramulator/src/Main.cpp). `tCK_sim = 0.3125 ns`. Secondary `1:1` (`3.20 GHz`) sensitivity is preserved via `--cpu-tick 1 --mem-tick 1` in [`sensitivity_3.2ghz`](../ramulator/results/spec2006/sensitivity_3.2ghz/).
2. **`16`-Core OOO Model (`cache = no`, Filtered Pin Traces, `translation = Random`):** [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp), [`Memory.h`](../ramulator/src/Memory.h). `ipc = 4`, `ROB = 128`, per-`Trace` writeback tracking, and `srand(0)` deterministic 4 KB random page mapping (`addr_overflow_requests == 0`). `Core::receive()` filters strictly by `if (req.coreid != id) return;` and each `64 B` host cache line (`host_line_bursts = 2`) splits into `(b0, b1)`, waking the ROB only when **both** bursts complete.
3. **Warmup Isolation & Termination:** `warmup_insts = 200,000` runs forced host-only `FR-FCFS` (`Controller.h`) so all policies exit warmup identically (`540,201` DRAM ticks on `SPEC2006`; `164,495` on `SPEC2026` at `3:4`). `expected_limit_insts = 2,000,000` with `early_exit = on`; `Core::tick()` increments `cpu_inst` per filtered trace line/writeback, and per-core IPC uses captured `record_insts / record_cycs` at the `2M` checkpoint (`per_core_time_to_limit.csv`).
4. **Headline Metrics & Unit Consistency:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py). Steady-state (`jobs >= 1`) `Stdy/Tgt`, `ExecLat`, `Harmonic_Speedup`, `Worst_Core_Slowdown_Pct`, `Ch_PIM_Comp_StdDev_Ticks`, `ACTs_Per_Host_Line`, `Wasted_ACTs_Per_Switch`, and `PerJob_Extra_Cyc` (using `dram_cycles`, matching `PIM_Only_Ticks` in DRAM ticks) are primary.

### Decision Group B — LPDDR5 Geometry, AC Timings & Channel-Wide `PREA` Scope
1. **Organization & Mapping:** `LPDDR5_8Gb_x16 @ LPDDR5_6400`, `4 Ch × 2 Ranks × 4 BG × 4 Banks/BG` (`1<<15` rows, `2 KB` page, `8.00 GiB`, `51.2 GB/s`), `RoBaRaCoCh`.
2. **AC Timings (`0.3125 ns` ticks) & Cross-Rank Turnaround Alignment:** [`LPDDR5.h`](../ramulator/src/LPDDR5.h) & [`LPDDR5.cpp`](../ramulator/src/LPDDR5.cpp). Updated for regeneration to JESD209-5C Table 339 WCK equivalents (`nBL=8`, `nCL=68`, `nRCD=60`, `nRPpb=60`, **`nRPab=68`**, `nCWL=36`, **`nRAS=136`**, `nRC=196`, **`nRTP=24`**, `nWR=112`, `WR->PRE/PREA = 160` incl. `+4` WCK / `1 CK`, `nREFI=12,480`, `nRFCab=672` `8Gb`), plus sibling-rank `RD->WR` (`48` WCK), `WR->WR` (`10` WCK), `WR->RD`, and rank refresh safety (`ACT->REF = nRC`, `RDA/WRA->REF`, `REF->PREA = nRFCab`). *(Archived tables above predating the JESD209-5C rebuild used the earlier `nCL=58`, `nCWL=30`, `nWR=60` preset.)*
3. **Channel-Wide Mode (`pim_scope = channel` Default) & Rank-Scope Assumption:** [`Controller.h`](../ramulator/src/Controller.h). Per ComPASS §5.1 (*"PIM-ACT changes the state of all banks within a channel"*), ALL baseline policies use `channel_in_pim_mode` + atomic `channel_switch_in_progress`. `pim_scope = rank` (independent per-rank `CS0`/`CS1` `PREA` domains via `rank_in_pim_mode`) is treated as an explicit architectural assumption beyond ComPASS §5.1 and isolated cleanly via `Delta_Scope` (`AT-BLC (rank) - AT-BLC (channel)`) in the BLP attribution waterfall.

### Decision Group C — PIM Execution Model, Periodic Release & Schedulers
1. **Sequential `PIM_READ` Stream + DQ Occupancy + §4.1/§5.1 Serialization:** `65,536` `PIM_READ`s/ch/job (`1,024` 64-col rows), `nBL = 8` DQ occupancy, row-boundary `Command::PREA` (`PIM_Row_PREAs`), and `+4`-tick `PIM-ACT` `tRCD` decode penalty -> `PIM-Only = 700,102` ticks at `3:4` (`38.34 GB/s`).
2. **Dynamic Target, Fixed Periodic Release (`0.83` Duty Cycle) & Tail Misses:** `pim_target_time = 2.15 × PIM_Only = 1,505,219` ticks at `3:4` (`3.0x = 2,100,306`); `next_pim_job_release_clk = max(clk, sched_start + period)` where `period = round(T / 0.83)`. Deadlines (`Wrst/Tgt`, `QoS%`, `Stdy/Tgt`) are evaluated against the fixed arrival schedule (`s0 + j * period`), including expired unfinished tail jobs (`s0 + j * period + T <= dram_cycles`). Idle pauses run unconstrained Host `FR-FCFS`.
3. **Shared-Queue Baselines (`50%` vs `100%` Cap):** `readq/writeq = 64/64`; `FR-FCFS` & `Batch` (`batch_size = 64`, `current_batch_id > 0` guarded) default to `pim_readq_cap = 0.50` (`<= 32/64`), with `1.00` (`100%`) reported in [`sharedq_100pct`](../ramulator/results/spec2006/sharedq_100pct/summary_table.txt).
4. **Symmetric `32 B` Turn Quotas & Unified `BLC` Core (`AT-BLC` & `E-BLC`):** `pim_q.max = 2`, `P_limit = 64` (fixed per ComPASS §5.4), `N_limit = 64 ∈ [16, 128]` count `32 B` bursts (`(type, line)` pairing keeps `64 B` cache lines atomic). `AT-BLC` resets `last_epoch_delta = 0.0` at every job release and tracks `W_cur = pim_job_work_issued` (`d = 8`, `λ = 0.01` validated by [`grid_dl`](../ramulator/results/spec2006/grid_dl/parameter_sweep_dl_grid.csv)); `slack` is logged to timeline CSVs only (not used in `AT-BLC` control). `E-BLC` puts clamped host quota (`min(N_max, N_limit + lent)`) in `compute_host_turn_quota()`, bounds consumed lending bursts by granted bursts (`eblc_lent_consumed_bursts <= eblc_lent_granted_bursts`), and gates features on 4 default-`off` flags (`eblc_lending`, `eblc_blp`, `eblc_qos` implemented per [`eblc_qos_control_design_and_results.md`](./eblc_qos_control_design_and_results.md), and `eblc_prea_look` implemented per [`eblc_prea_lookahead_design_and_results.md`](./eblc_prea_lookahead_design_and_results.md)). Note that `1.25x` infeasibility (`Wrst/Tgt = 1.175x`) is specific to `AT-BLC` under fixed `P = 64` and `N_min = 16` (`ST-BLC` at `N=16, P=128` keeps all jobs `< 875K`, while `E-BLC (eblc_qos)` escalates `P = 128` via `compute_pim_turn_quota()` to tighten `SPEC2006 1.25x` down to `1.0616x`).

---

## 3. Open Architectural Questions & Next-Phase Extensions

1. **Physical DQ Occupancy vs. In-Memory Compute (`PIM-ACT` + `nBL=8`):** Current modeling charges *both* `524,288` DQ burst ticks *and* `339,052` rank-wide row-boundary `PREA` stall ticks per PIM job (`700,102` `PIM-Only` ticks at `3:4`), consuming ~46% of channel time even in `PIM-Only`. Consequently, `Beats_Serial_Bound = False` holds across the baseline suites (`PerJobXtra` `882K–934K > 700,102`, except `LOW` intensity `529,373`) as a structural property of the channel-wide, bus-bound (`nBL = 8`) PIM baseline. Evaluating DQ-free MAC bursts (`PIM-Only ~ 350K–420K` ticks per ComPASS §4.1/§5.1) vs. DQ-read PIM is an important sensitivity axis for follow-on work.
2. **Per-Bank / Bank-Group (`4 BG`) Mode Isolation + `PREA` Lookahead (`eblc_prea_look`):** Under strict channel-wide mode (`pim_scope = channel`), `AT-BLC` pays `86.2K` (`SPEC2006`) and `56.9K` (`SPEC2026`) Mode `PREA`s (`7.5M` stall cycles on `SPEC2006`, `4.9M` on `SPEC2026`). Rank-level isolation (`eblc_blp`) + Section 4.2 slack-aware QoS control (`eblc_qos`, see [`eblc_qos_control_design_and_results.md`](./eblc_qos_control_design_and_results.md)) already cut `2.15x` `Mode PREAs` to `54.7K` (`+9.12%` IPC vs. `AT-BLC`) while holding `100.0%` QoS; `BG`-level (`4 BG`) isolation and `eblc_prea_look` remain next-phase levers to break further below the serial bound.
3. **`1:1` (`3.20 GHz` CPU) vs. `3:4` (`2.40 GHz` CPU) Host Pressure:** Under `3:4` (`2.40 GHz` CPU) + `translation = Random` (`srand(0)`), measured standalone host bandwidth is **`32.09 GB/s` (`62.7%` of `51.2 GB/s` peak)** on `SPEC CPU2006` (`32.40 GB/s` / `63.3%` at `1:1`; earlier pre-fix `translation = None` runs reported `31.04 GB/s` with `~64%` virtual-address aliasing) and **`39.35 GB/s` (`76.9%` of peak)** on `SPEC CPU2026` (`Low = 13.99 GB/s / 27.3%`, `Medium = 32.28 GB/s / 63.0%`, `High = 35.88 GB/s / 70.1%`). Stepping down from `1:1` to `3:4` reduces `AT-BLC` slowdown (`39.80% -> 38.85%`) while high-intensity `SPEC2006` still exercises the tight `N_limit` headroom regime.

---

## 4. Key Implementation & Result References

1. [`ramulator/configs/LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg)
2. [`ramulator/src/Controller.h`](../ramulator/src/Controller.h) (`Controller::tick`, `find_best_req`, `get_mode_aware_cmd`, `issue_cmd`, `compute_host_turn_quota`, `record_pim_completion`, `finish`)
3. [`ramulator/src/Main.cpp`](../ramulator/src/Main.cpp) & [`ramulator/evaluate_policies.py`](../ramulator/evaluate_policies.py)
4. [`ramulator/results/spec2006/target2.15/summary_table.txt`](../ramulator/results/spec2006/target2.15/summary_table.txt), [`ramulator/results/spec2026/target2.15/summary_table.txt`](../ramulator/results/spec2026/target2.15/summary_table.txt), & [`ramulator/results/spec2006/target3.0/summary_table.txt`](../ramulator/results/spec2006/target3.0/summary_table.txt)
