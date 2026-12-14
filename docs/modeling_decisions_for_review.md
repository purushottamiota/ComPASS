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
| **`Baseline`** | `16.6496` | `0.00%` | `1.0000x` (`1.0000x`) | `30.81` (`—`) | `0.880` (`0.00`) | `—` | `0` (`—`) | `—` | `—` | `—` | `0` | `5,186,956` |
| **`FR-FCFS` (`50%`)** | `9.9372` | `40.32%` | `0.5262x` (`0.5117x`) | `15.01` (`14.23`) | `0.996` (`1.12`) | `15.14` (`23.92`) | `113,245` (`15,192.3`) | `—` | `29,372.7` | `1,773,460` (`1.178x`, `True`) | `978,507` | `11,198,102` |
| **`Batch` (`50%`)** | `7.9788` | `52.08%` | `0.4192x` (`0.4034x`) | `12.07` (`11.09`) | `0.994` (`0.81`) | `15.82` (`22.74`) | `161,894` (`16,391.8`) | `—` | `28,932.4` | `1,696,349` (`1.127x`, `True`) | `1,160,948` | `14,663,218` |
| **`ST-BLC`** | `10.4255` | `37.38%` | `0.5602x` (`0.5482x`) | `16.31` (`15.30`) | `0.963` (`1.01`) | `15.81` (`21.41`) | `90,645` (`11,776.1`) | `62.1` | `4,260.3` | `1,697,931` (`1.128x`, `True`) | `905,834` | `10,419,728` |
| **`AT-BLC`** | `10.1340` | `39.13%` | `0.5455x` (`0.5341x`) | `15.81` (`11.13`) | **`0.932`** (**`0.63`**) | **`19.84`** (`21.40`) | **`90,597`** (**`11,461.6`**) | `37.5` | **`1,487.9`** | **`1,352,967`** (**`0.899x`, `False`**) | `911,024` | `10,653,097` |
| **`E-BLC` (Expl.†)** | `10.0876` | `39.41%` | `0.5464x` (`0.5361x`) | `15.87` (`11.37`) | `0.935` (`0.66`) | `19.76` (`21.40`) | `91,952` (`11,579.4`) | `38.0` | `2,128.1` | `1,358,468` (`0.903x`, `False`) | **`903,441`** | `10,607,600` |

### 1.2 `SPEC CPU2026` (`2.15x` Target, `2.40 GHz`, 2-Mix Avg) — [`spec2026/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` (`WstACT/Sw`) | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `MeanH_T` | `ChPIMStd` | `SteadyMn` (`Stdy/Tgt`, `Miss`) | `PerJobXtra` (DRAM) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `44.7104` | `0.00%` | `1.0000x` (`1.0000x`) | `34.68` (`—`) | `0.136` (`0.00`) | `—` | `0` (`—`) | `—` | `—` | `—` | `0` | `3,436,713` |
| **`FR-FCFS` (`50%`)** | `38.1222` | `14.77%` | `0.7907x` (`0.7462x`) | `16.01` (`9.80`) | `0.259` (`1.17`) | `20.54` (`22.82`) | `91,492` (`15,230.7`) | `—` | `19,433.7` | `1,315,746` (`0.874x`, `1/2`) | `1,014,810` | `8,254,262` |
| **`Batch` (`50%`)** | `36.7712` | `17.86%` | `0.7573x` (`0.7114x`) | `15.67` (`10.17`) | `0.244` (`0.99`) | `20.00` (`22.25`) | `94,692` (`15,644.2`) | `—` | `18,188.3` | `1,348,142` (`0.896x`, `1/2`) | `1,040,515` | `8,399,067` |
| **`ST-BLC`** | `39.5025` | `11.68%` | `0.8295x` (`0.7941x`) | `17.20` (`14.71`) | `0.253` (`1.50`) | `16.71` (`21.45`) | `67,385` (`11,574.8`) | `54.5` | **`1,681.1`** | `1,608,112` (`1.068x`, `2/2`) | `960,654` | `7,626,439` |
| **`AT-BLC`** | **`39.7582`** | **`11.08%`** | **`0.8348x`** (**`0.7975x`**) | `16.97` (`10.81`) | `0.245` (`1.39`) | **`20.56`** (`21.40`) | **`67,255`** (**`11,261.4`**) | `36.2` | `2,040.6` | **`1,307,414`** (**`0.869x`, `0/2`**) | `955,675` | `7,737,249` |
| **`E-BLC` (Expl.†)** | `39.6728` | `11.27%` | `0.8322x` (`0.7949x`) | `16.97` (`10.82`) | `0.245` (`1.40`) | `20.49` (`21.41`) | `67,435` (`11,287.9`) | `36.4` | `2,553.2` | `1,311,715` (`0.871x`, `0/2`) | **`954,447`** | `7,731,726` |

### 1.3 `SPEC CPU2006` (`3.0x` Lighter QoS Regime, `2.40 GHz`, `Target = 2,100,306` ticks) — [`spec2006/target3.0/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` | Mode PREAs (`PREA/Job`) | `MeanH_T` | `SteadyMn` (`Stdy/Tgt`, `Miss`) | Total CPU Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FR-FCFS` (`50%`)** | `11.0232` | `33.79%` | `0.6250x` (`0.6205x`) | `18.58` (`13.48`) | `0.954` | `69,323` (`15,261.0`) | `—` | `1,858,294` (`0.885x`, `False`) | `8,844,173` |
| **`Batch` (`50%`)** | `9.2645` | `44.36%` | `0.5095x` (`0.4988x`) | `15.46` (`10.68`) | `0.942` | `86,927` (`15,998.5`) | `—` | `1,651,295` (`0.786x`, `False`) | `11,274,771` |
| **`ST-BLC`** | **`11.4548`** | **`31.20%`** | **`0.6562x`** (**`0.6529x`**) | `20.09` (`15.23`) | **`0.929`** | **`52,859`** (`11,766.2`) | `61.9` | **`1,697,457`** (`0.808x`, `False`) | `8,546,003` |
| **`AT-BLC`** | `11.3256` | `31.98%` | `0.6389x` (`0.6332x`) | `19.24` (`15.77`) | `0.937` | `54,562` (`11,688.3`) | `73.1` | `1,909,935` (`0.909x`, `False`) | `8,808,906` |
| **`E-BLC` (Expl.†)** | `11.4398` | `31.29%` | `0.6478x` (`0.6429x`) | `19.67` (`16.23`) | `0.937` | `53,766` (`11,754.0`) | `74.3` | `1,902,835` (`0.906x`, `False`) | `8,741,111` |

*(†Exploratory `E-BLC` enables only `eblc_lending=on` without tuning constants, QoS control, or PREA-lookahead. `[PARITY-PASS]` verifies `E-BLC` with all 4 flags `off` matches `AT-BLC` bit-for-bit on both `SPEC2006` and `SPEC2026`.)*

---

## 2. Exhaustive Catalog of Active Modeling Decisions

### Decision Group A — Clock Domain, Processor Pipeline & Termination
1. **Primary CPU:DRAM Tick Ratio = `3:4` (`2.40 GHz` CPU vs. `3200 MHz` WCK / `800 MHz` CK):** [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg), [`Main.cpp`](../ramulator/src/Main.cpp). `tCK_sim = 0.3125 ns`. Secondary `1:1` (`3.20 GHz`) sensitivity is preserved via `--cpu-tick 1 --mem-tick 1` in [`sensitivity_3.2ghz`](../ramulator/results/spec2006/sensitivity_3.2ghz/).
2. **`16`-Core OOO Model (`cache = no`, Filtered Pin Traces):** [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp). `ipc = 4`, `ROB = 128`, per-`Trace` writeback tracking. Each `64 B` host cache line (`host_line_bursts = 2`) splits into `(b0, b1)`, waking the ROB only when **both** bursts complete.
3. **Warmup Isolation & Termination:** `warmup_insts = 200,000` runs forced host-only `FR-FCFS` (`Controller.h`) so all policies exit warmup identically (`540,749` DRAM ticks on `SPEC2006`; `148,249` mix-avg on `SPEC2026` at `3:4`). `expected_limit_insts = 2,000,000` with `early_exit = on`; per-core IPC uses frozen `record_insts / record_cycs` at the `2M` checkpoint (`per_core_time_to_limit.csv`).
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
