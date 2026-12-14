# Ramulator & ComPASS Modeling Decisions & Audit Reference (For Independent Review)

**Branch:** `modelling_correction`  
**Purpose:** Single self-contained technical specification of every architectural, timing, protocol, scheduling, workload, and evaluation modeling decision in `ramulator/` — updated for the frozen Section 3 baseline (`2.40 GHz / 3:4` primary + `3.20 GHz / 1:1` sensitivity, Gate 1 turn-length verification, `AT-BLC` issued-request pacing + per-job delta reset, `50%` vs `100%` shared-queue comparison, `d × λ` grid, `Low`/`Medium`/`High` intensity mixes, and bit-identical `E-BLC [all flags off] == AT-BLC` parity scaffolding).

---

## 1. Verified Benchmark Tables (`2.40 GHz / 3:4` Primary, `SPEC CPU2006` & `SPEC CPU2026`)

Ref: `PIM_Only = 700,102` ticks (`0.2188 ms`, `Active BW = 38.34 GB/s`), `2.15x Target = 1,505,219` ticks (`0.4704 ms`), `3.0x Target = 2,100,306` ticks (`0.6563 ms`).  
*(Note: Secondary `1:1 / 3.20 GHz` regression & sensitivity tables live in [`ramulator/results/spec2006/sensitivity_3.2ghz/`](../ramulator/results/spec2006/sensitivity_3.2ghz/).)*

### 1.1 `SPEC CPU2006` (`2.15x` Default Target, `2.40 GHz`) — [`spec2006/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `MeanH_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`, `Miss`) | `PerJobXtra` (DRAM) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `16.7262` | `0.00%` | `1.0000x` (`1.0000x`) | `32.09` (`—`) | `0.928` (`0.00`) | `—` | `0` (`—`) | `—` | `—` | `—` | `0` | `5,088,456` |
| **`FR-FCFS` (`50%`)** | `9.9712` | `40.39%` | `0.5316x` (`0.5191x`) | `15.67` (`14.98`) | `1.026` (`1.04`) | `14.77` (`23.89`) | `106,931` (`14,823.1`) | `—` | `43,115.8` | `1,817,249` (`1.207x`, `True`) | `988,057` | `11,031,256` |
| **`Batch` (`50%`)** | `8.0821` | `51.68%` | `0.4265x` (`0.4155x`) | `12.90` (`11.48`) | `1.009` (`0.63`) | `16.14` (`22.74`) | `147,985` (`16,281.8`) | `—` | `30,125.3` | `1,662,690` (`1.105x`, `True`) | `1,142,735` | `13,812,147` |
| **`ST-BLC`** | `10.6735` | `36.19%` | `0.5674x` (`0.5544x`) | `16.99` (`15.64`) | `0.988` (`0.76`) | `16.19` (`21.41`) | `87,818` (`11,771.7`) | `62.0` | `4,928.1` | `1,658,377` (`1.102x`, `True`) | `896,561` | `10,107,819` |
| **`AT-BLC`** | `10.2275` | `38.85%` | `0.5519x` (`0.5416x`) | `16.70` (`11.91`) | **`0.965`** (**`0.47`**) | `19.79` (`21.40`) | **`86,190`** (**`11,539.8`**) | `39.9` | **`1,729.2`** | `1,356,306` (`0.901x`, `False`) | `882,138` | `10,077,907` |
| **`E-BLC` (Expl.†)** | `10.2282` | `38.85%` | `0.5522x` (`0.5419x`) | `16.73` (`12.03`) | `0.965` (`0.47`) | **`19.81`** (`21.40`) | `86,834` (`11,602.0`) | `39.6` | `1,818.5` | **`1,355,049`** (**`0.900x`, `False`**) | **`879,384`** | `10,061,094` |

### 1.2 `SPEC CPU2026` (`2.15x` Target, `2.40 GHz`, 2-Mix Avg) — [`spec2026/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `MeanH_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`, `Miss`) | `PerJobXtra` (DRAM) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `45.5088` | `0.00%` | `1.0000x` (`1.0000x`) | `39.35` (`—`) | `0.133` (`0.00`) | `—` | `0` (`—`) | `—` | `—` | `—` | `0` | `3,007,124` |
| **`FR-FCFS` (`50%`)** | `38.1648` | `16.18%` | `0.7808x` (`0.7354x`) | `17.80` (`10.62`) | `0.258` (`1.35`) | `20.14` (`22.84`) | `79,742` (`15,277.3`) | `—` | `14,618.1` | `1,336,297` (`0.888x`, `1/2`) | `1,058,574` | `7,373,740` |
| **`Batch` (`50%`)** | `36.6451` | `19.62%` | `0.7432x` (`0.6924x`) | `16.42` (`10.23`) | `0.253` (`1.16`) | `20.17` (`22.24`) | `88,078` (`15,474.3`) | `—` | `19,872.9` | `1,335,670` (`0.887x`, `1/2`) | `1,089,928` | `7,911,799` |
| **`ST-BLC`** | `39.4412` | `13.37%` | `0.8169x` (`0.7833x`) | `19.92` (`15.90`) | `0.246` (`1.65`) | `18.21` (`21.43`) | `57,886` (`11,654.5`) | `53.4` | **`2,310.3`** | `1,476,728` (`0.981x`, `2/2`) | `936,458` | `6,490,226` |
| **`AT-BLC`** | **`39.7954`** | **`12.54%`** | **`0.8241x`** (**`0.7892x`**) | `19.84` (`12.93`) | `0.237` (`1.55`) | `20.29` (`21.42`) | **`56,872`** (**`11,407.0`**) | `42.1` | `4,582.1` | `1,323,888` (`0.880x`, `0/2`) | **`934,094`** | `6,509,976` |
| **`E-BLC` (Expl.†)** | `39.7585` | `12.64%` | `0.8233x` (`0.7885x`) | `19.89` (`12.85`) | **`0.236`** (`1.54`) | **`20.44`** (`21.42`) | `56,954` (`11,422.9`) | `41.5` | `3,122.1` | **`1,314,550`** (**`0.873x`, `0/2`**) | `936,841` | `6,520,279` |

### 1.3 `SPEC CPU2006` (`3.0x` Lighter QoS Regime, `2.40 GHz`, `Target = 2,100,306` ticks) — [`spec2006/target3.0/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` | Mode PREAs (`PREA/Job`) | `MeanH_T` | `SteadyMn` (`Stdy/Tgt`, `Miss`) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FR-FCFS` (`50%`)** | `11.0035` | `34.21%` | `0.6221x` (`0.6182x`) | `19.06` (`14.16`) | `0.992` | `64,495` (`14,450.5`) | `—` | `1,859,307` (`0.885x`, `True`) | `8,788,898` |
| **`Batch` (`50%`)** | `9.6079` | `42.56%` | `0.5351x` (`0.5299x`) | `16.29` (`11.49`) | `0.970` | `87,897` (`16,376.7`) | `—` | `1,654,656` (`0.788x`, `False`) | `10,797,384` |
| **`ST-BLC`** | **`11.6783`** | **`30.18%`** | **`0.6607x`** (**`0.6570x`**) | `21.09` (`15.57`) | **`0.967`** | **`50,108`** (`11,770.2`) | `61.9` | **`1,659,811`** (`0.790x`, `False`) | `7,917,929` |
| **`AT-BLC`** | `11.6362` | `30.43%` | `0.6504x` (`0.6448x`) | `20.30` (`16.84`) | `0.973` | `53,342` (`11,713.9`) | `77.1` | `1,909,192` (`0.909x`, `False`) | `8,391,956` |
| **`E-BLC` (Expl.†)** | `11.5624` | `30.87%` | `0.6491x` (`0.6441x`) | `20.36` (`16.87`) | `0.974` | `53,334` (`11,748.9`) | `76.8` | `1,900,489` (`0.905x`, `False`) | `8,370,492` |

*(†Exploratory `E-BLC` enables only `eblc_lending=on` without tuning constants, QoS control, or PREA-lookahead. `[PARITY-PASS]` verifies `E-BLC` with all 4 flags `off` matches `AT-BLC` bit-for-bit on both `SPEC2006` and `SPEC2026`.)*

---

## 2. Exhaustive Catalog of Active Modeling Decisions

### Decision Group A — Clock Domain, Processor Pipeline & Termination
1. **Primary CPU:DRAM Tick Ratio = `3:4` (`2.40 GHz` CPU vs. `3200 MHz` WCK / `800 MHz` CK):** [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg), [`Main.cpp`](../ramulator/src/Main.cpp). `tCK_sim = 0.3125 ns`. Secondary `1:1` (`3.20 GHz`) sensitivity is preserved via `--cpu-tick 1 --mem-tick 1` in [`sensitivity_3.2ghz`](../ramulator/results/spec2006/sensitivity_3.2ghz/).
2. **`16`-Core OOO Model (`cache = no`, Filtered Pin Traces, `translation = Random`):** [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp), [`Memory.h`](../ramulator/src/Memory.h). `ipc = 4`, `ROB = 128`, per-`Trace` writeback tracking, and `srand(0)` deterministic 4 KB random page mapping (`addr_overflow_requests == 0`). `Core::receive()` filters strictly by `if (req.coreid != id) return;` and each `64 B` host cache line (`host_line_bursts = 2`) splits into `(b0, b1)`, waking the ROB only when **both** bursts complete.
3. **Warmup Isolation & Termination:** `warmup_insts = 200,000` runs forced host-only `FR-FCFS` (`Controller.h`) so all policies exit warmup identically (`540,201` DRAM ticks on `SPEC2006`; `164,495` on `SPEC2026` at `3:4`). `expected_limit_insts = 2,000,000` with `early_exit = on`; `Core::tick()` increments `cpu_inst` per filtered trace line/writeback, and per-core IPC uses frozen `record_insts / record_cycs` at the `2M` checkpoint (`per_core_time_to_limit.csv`).
4. **Headline Metrics & Unit Consistency:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py). Steady-state (`jobs >= 1`) `Stdy/Tgt`, `ExecLat`, `Harmonic_Speedup`, `Worst_Core_Slowdown_Pct`, `Ch_PIM_Comp_StdDev_Ticks`, `ACTs_Per_Host_Line`, `Wasted_ACTs_Per_Switch`, and `PerJob_Extra_Cyc` (using `dram_cycles`, matching `PIM_Only_Ticks` in DRAM ticks) are primary.

### Decision Group B — LPDDR5 Geometry, AC Timings & Channel-Wide `PREA` Scope
1. **Organization & Mapping:** `LPDDR5_8Gb_x16 @ LPDDR5_6400`, `4 Ch × 2 Ranks × 4 BG × 4 Banks/BG` (`1<<15` rows, `2 KB` page, `8.00 GiB`, `51.2 GB/s`), `RoBaRaCoCh`.
2. **AC Timings (`0.3125 ns` ticks):** [`LPDDR5.cpp`](../ramulator/src/LPDDR5.cpp). `nBL=8`, `nCL=58`, `nRCD=58`, `nRPpb=58`, **`nRPab=64`**, `nCWL=30`, **`nRAS=134`**, `nRC=192`, **`nRTP=24`**, `nWR=60` (`WR->PREA = 98`), `nREFI=12,480`, `nRFCab=672` (`8Gb`). Every rank `PREA` pays `146–256` ticks of turnaround bubble and closes all `16` open banks.
3. **Channel-Wide Mode (`pim_scope = channel` Default):** [`Controller.h`](../ramulator/src/Controller.h). Per ComPASS §5.1 (*"PIM-ACT changes the state of all banks within a channel"*), ALL policies use `channel_in_pim_mode` + atomic `channel_switch_in_progress`. `rank_in_pim_mode` / `bg_in_pim_mode` remain wired (`Substrate 1`) for Section 4 ablations.

### Decision Group C — PIM Execution Model, Periodic Release & Schedulers
1. **Sequential `PIM_READ` Stream + DQ Occupancy + §4.1/§5.1 Serialization:** `65,536` `PIM_READ`s/ch/job (`1,024` 64-col rows), `nBL = 8` DQ occupancy, row-boundary `Command::PREA` (`PIM_Row_PREAs`), and `+4`-tick `PIM-ACT` `tRCD` decode penalty -> `PIM-Only = 700,102` ticks at `3:4` (`38.34 GB/s`).
2. **Dynamic Target & Duty Cycle (`0.83`):** `pim_target_time = 2.15 × PIM_Only = 1,505,219` ticks at `3:4` (`3.0x = 2,100,306`); `period = round(T / 0.83)`. Idle pauses run unconstrained Host `FR-FCFS`.
3. **Shared-Queue Baselines (`50%` vs `100%` Cap):** `readq/writeq = 64/64`; `FR-FCFS` & `Batch` (`batch_size = 64`, `current_batch_id > 0` guarded) default to `pim_readq_cap = 0.50` (`<= 32/64`), with `1.00` (`100%`) reported in [`sharedq_100pct`](../ramulator/results/spec2006/sharedq_100pct/summary_table.txt).
4. **Symmetric `32 B` Turn Quotas & Unified `BLC` Core (`AT-BLC` & `E-BLC`):** `pim_q.max = 2`, `P_limit = 64`, `N_limit = 64 ∈ [16, 128]` count `32 B` bursts (`(type, line)` pairing keeps `64 B` cache lines atomic). `AT-BLC` resets `last_epoch_delta = 0.0` at every job release and tracks `W_cur = pim_job_work_issued` (`d = 8`, `λ = 0.01` validated by [`grid_dl`](../ramulator/results/spec2006/grid_dl/parameter_sweep_dl_grid.csv)). `E-BLC` puts host quota in `compute_host_turn_quota()`, gates features on 4 default-`off` flags (`eblc_lending`, `eblc_blp`, placeholders `eblc_qos`, `eblc_prea_look`), and logs extended slack telemetry without QoS/PREA-lookahead control logic.

---

## 3. Open Architectural Questions & Next-Phase Hypotheses (Section 4 Roadmap)

1. **Physical DQ Occupancy vs. In-Memory Compute (`PIM-ACT` + `nBL=8`):** Current modeling charges *both* `524,288` DQ burst ticks *and* `342K` rank-wide row-boundary `PREA` stall ticks per PIM job (`699,394` `PIM-Only` ticks), consuming ~46% of channel time even in `PIM-Only`. Evaluating DQ-free MAC bursts (`PIM-Only ~ 350K–420K` ticks per ComPASS §4.1/§5.1) vs. DQ-read PIM is an important architectural sensitivity axis.
2. **Per-Bank / Bank-Group (`4 BG`) Mode Isolation + `PREA` Lookahead (Section 4 Extensions):** Under strict channel-wide mode (`pim_scope = channel`), `AT-BLC` & `E-BLC` pay `90K–92K` (`SPEC2006`) and `67K–68K` (`SPEC2026`) Mode `PREA`s (`8M` stall cycles on `SPEC2006`). Enabling `E-BLC`'s rank (`CS0`/`CS1`) and bank-group (`4 BG`, Substrate 1) isolation (`pim_scope = rank` / BG-level `PRE` lookahead) with slack-aware quota control is expected to recover row-buffer locality and break below the serial bound.
3. **`1:1` (`3.20 GHz` CPU) vs. `3:4` (`2.40 GHz` CPU):** Re-testing `SPEC2006` at `2.4 GHz` CPU reduces baseline host BW pressure from `60.6%` to ~`45%` of `51.2 GB/s`, giving adaptivity (`AT-BLC`/`E-BLC`) more headroom to hold `N >= 64`.

---

## 4. Suggested Reading Order for External Audit

1. [`ramulator/configs/LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg)
2. [`ramulator/src/Controller.h`](../ramulator/src/Controller.h) (`383–482`, `624–670`, `1525–1555`, `1687–2180`, `2365–2385`)
3. [`ramulator/src/Main.cpp`](../ramulator/src/Main.cpp) & [`ramulator/evaluate_policies.py`](../ramulator/evaluate_policies.py)
4. [`ramulator/results/spec2006/target2.15/summary_table.txt`](../ramulator/results/spec2006/target2.15/summary_table.txt), [`ramulator/results/spec2026/target2.15/summary_table.txt`](../ramulator/results/spec2026/target2.15/summary_table.txt), & [`ramulator/results/spec2006/target3.0/summary_table.txt`](../ramulator/results/spec2006/target3.0/summary_table.txt)
