# Ramulator & ComPASS Modeling Decisions & Audit Reference (For Independent Review)

**Branch:** `modelling_correction`  
**Purpose:** Single self-contained technical specification of every architectural, timing, protocol, scheduling, workload, and evaluation modeling decision in `ramulator/` — updated after fixing the `FR-FCFS`/`Batch` dual-rank loophole, `2:1` Host:PIM burst asymmetry, `Batch` `batch_id == 0` collision, `actq` mid-switch deadlock, and core-exhaustion window bias — so any independent reviewer or AI can verify the verified Section 3 baseline and inspect remaining physical trade-offs (e.g., DQ-bus occupancy and target scaling).

---

## 1. Verified Benchmark Tables (`SPEC CPU2006 2.15x`, `SPEC CPU2026 2.15x`, `SPEC CPU2006 3.0x`)

Ref: `PIM_Only = 699,394` ticks (`0.2186 ms`, `Active BW = 38.38 GB/s`), `2.15x Target = 1,503,697` ticks (`0.4699 ms`), `3.0x Target = 2,098,182` ticks (`0.6557 ms`).

### 1.1 `SPEC CPU2006` (`2.15x` Default Target) — [`spec2006/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | WinSlow (`Job 0`) | TailWin | Wt Spd | Combined BW (`Host+PIM`) | Mode PREAs | Stall Cycles | Jobs / Missed | MaxJob (`Max/Tgt`) | Total Cycles |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `13.5963` | `0.00%` | `0.00%` | `0.00%` | `1.0000x` | `31.04 + 0.00 = 31.04` | `0` | `0` | — | — | `7,083,851` |
| **`FR-FCFS`** | `7.9803` | `41.31%` | `31.22%` | `18.60%` | `0.5171x` | `15.19 + 14.71 = 29.90` | `113,290` | `9,135,541` | `8.00 / 8` (`True`) | `1,928,704` (`1.283x`) | `15,116,419` |
| **`Batch`** | `6.2385` | `54.12%` | `45.65%` | `18.60%` | `0.4051x` | `12.13 + 14.88 = 27.01` | `164,165` | `13,186,198` | `11.00 / 11` (`True`) | `1,855,394` (`1.234x`) | `19,850,499` |
| **`ST-BLC`** | `8.4767` | `37.65%` | `34.51%` | `17.99%` | `0.5547x` | `16.42 + 14.89 = 31.31` | `94,193` | `8,225,004` | `8.00 / 8` (`True`) | `1,704,206` (`1.133x`) | `14,426,288` |
| **`AT-BLC`** | `8.0086` | `41.10%` | `43.37%` | `30.45%` | `0.5301x` | `15.96 + 14.99 = 30.95` | `90,373` | `7,876,943` | **`8.00 / 0`** (`False`) | **`1,370,058`** (`0.911x`) | `14,329,353` |
| **`E-BLC`** | **`8.1762`** | **`39.86%`** | `42.19%` | `26.86%` | **`0.5430x`** | `16.15 + 15.07 = 31.22` | `92,024` | `7,997,760` | **`8.00 / 0`** (`False`) | **`1,368,970`** (`0.910x`) | `14,248,303` |

### 1.2 `SPEC CPU2026` (`2.15x` Target, 2-Mix Avg) — [`spec2026/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | WinSlow (`Job 0`) | TailWin | Wt Spd | Combined BW (`Host+PIM`) | Mode PREAs | Stall Cycles | Jobs / Missed | MaxJob (`Max/Tgt`) | Total Cycles |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `41.7103` | `0.00%` | `0.00%` | `0.00%` | `1.0000x` | `34.91 + 0.00 = 34.91` | `0` | `0` | — | — | `4,706,490` |
| **`FR-FCFS`** | `34.5301` | `17.34%` | `12.84%` | `-13.69%` | `0.7566x` | `16.06 + 15.34 = 31.40` | `95,576` | `7,154,700` | `6.00 / 1` (`1/2`) | `1,636,313` (`1.088x`) | `11,274,844` |
| **`Batch`** | `33.1573` | `20.72%` | `16.53%` | `-75.51%` | `0.7210x` | `15.61 + 15.06 = 30.67` | `97,181` | `7,074,452` | `6.50 / 2` (`1/2`) | `1,538,175` (`1.023x`) | `11,588,019` |
| **`ST-BLC`** | `35.9055` | `14.02%` | `10.89%` | `42.78%` | `0.7975x` | `17.37 + 15.40 = 32.77` | `68,904` | `5,965,738` | `5.50 / 8` (`2/2`) | `1,771,690` (`1.178x`) | `10,352,190` |
| **`AT-BLC`** | `36.1293` | `13.46%` | `10.19%` | `56.72%` | `0.8023x` | `17.24 + 15.53 = 32.78` | `67,366` | `5,802,674` | **`6.00 / 0`** (`0/2`) | **`1,377,776`** (`0.916x`) | `10,431,186` |
| **`E-BLC`** | **`36.2050`** | **`13.26%`** | **`10.07%`** | `51.61%` | **`0.8037x`** | **`17.35 + 15.64 = 32.98`** | `68,427` | `5,925,928` | **`6.00 / 0`** (`0/2`) | **`1,373,996`** (`0.914x`) | `10,351,489` |

### 1.3 `SPEC CPU2006` (`3.0x` Lighter QoS Regime, `Target = 2,098,182` ticks) — [`spec2006/target3.0/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | WinSlow (`Job 0`) | Wt Spd | Combined BW (`Host+PIM`) | Mode PREAs | Jobs / Missed | MaxJob (`Max/Tgt`) | Total Cycles |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FR-FCFS`** | `8.7731` | `35.47%` | `24.72%` | `0.6137x` | `18.77 + 11.16 = 29.93` | `68,688` | `5.00 / 1` (`True`) | `2,133,198` (`1.017x`) | `12,028,317` |
| **`Batch`** | `7.2881` | `46.40%` | `45.65%` | `0.4972x` | `15.52 + 10.71 = 26.23` | `89,184` | `6.00 / 0` (`False`) | `1,844,616` (`0.879x`) | `15,344,014` |
| **`ST-BLC`** | `9.1473` | `32.72%` | `34.51%` | **`0.6463x`** | `20.11 + 11.10 = 31.21` | `54,172` | `4.00 / 0` (`False`) | `1,696,075` (`0.808x`) | `11,136,352` |
| **`AT-BLC`** | **`9.1606`** | **`32.62%`** | `29.23%` | `0.6389x` | `19.64 + 11.04 = 30.67` | `55,019` | **`4.00 / 0`** (`False`) | **`1,906,052`** (`0.908x`) | `11,441,273` |
| **`E-BLC`** | `9.1458` | `32.73%` | `28.67%` | `0.6379x` | `19.61 + 11.05 = 30.66` | `55,086` | **`4.00 / 0`** (`False`) | **`1,913,714`** (`0.912x`) | `11,457,425` |

---

## 2. Exhaustive Catalog of Active Modeling Decisions

### Decision Group A — Clock Domain, Processor Pipeline & Termination
1. **CPU:DRAM Tick Ratio = `1:1` (`3.20 GHz` CPU vs. `3200 MHz` WCK / `800 MHz` CK):** [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg#L16-L17), [`Main.cpp`](../ramulator/src/Main.cpp#L123-L152). `tCK_sim = 0.3125 ns`. At `1:1`, cores run at `3.20 GHz` (vs. ComPASS `2.4 GHz`), driving `SPEC2006` standalone demand to `31.04 GB/s` (`60.6%` of `51.2 GB/s`).
2. **`16`-Core OOO Model (`cache = no`, Filtered Pin Traces):** [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp). `ipc = 4`, `ROB = 128`, per-`Trace` writeback tracking (`has_write`, `write_addr`, `line_num`). Each `64 B` host cache line (`host_line_bursts = 2`) splits into two `32 B` bursts (`b0.is_line_first_half = true`, `b1 = false`), waking the ROB only when **both** bursts complete.
3. **Warmup Isolation & Termination:** `warmup_insts = 200,000` runs forced host-only `FR-FCFS` (`Controller.h:1687`) so all policies exit warmup identically (`548,117` ticks `SPEC2006`; `127,482`/`167,245` `SPEC2026`). `expected_limit_insts = 2,000,000` with `early_exit = on`; per-core IPC uses frozen `record_insts / record_cycs` at the `2M` checkpoint.
4. **Core-Exhaustion-Free Windowing:** [`Main.cpp`](../ramulator/src/Main.cpp#L105-L270), [`evaluate_policies.py`](../ramulator/evaluate_policies.py#L632-L685). `Main.cpp` tracks `all_cores_active_dram_cycles` and `capped_host_instructions`. Primary **`WinSlow`** evaluates all-16-core active jobs (fallback `Job 0`), while late-run jobs (`j >= 1`) report separately in **`TailWin`**.

### Decision Group B — LPDDR5 Geometry, AC Timings & Channel-Wide `PREA` Scope
1. **Organization & Mapping:** `LPDDR5_8Gb_x16 @ LPDDR5_6400`, `4 Ch × 2 Ranks × 4 BG × 4 Banks/BG` (`1<<15` rows, `2 KB` page, `8.00 GiB`, `51.2 GB/s`), `RoBaRaCoCh`.
2. **AC Timings (`0.3125 ns` ticks):** [`LPDDR5.cpp`](../ramulator/src/LPDDR5.cpp). `nBL=8`, `nCL=58`, `nRCD=58`, `nRPpb=58`, **`nRPab=64`**, `nCWL=30`, **`nRAS=134`**, `nRC=192`, **`nRTP=24`**, `nWR=60` (`WR->PREA = 98`), `nREFI=12,480`, `nRFCab=672` (`8Gb`). Every rank `PREA` pays `146–256` ticks of turnaround bubble and closes all `16` open banks.
3. **Channel-Wide Mode (`pim_scope = channel` Default):** [`Controller.h:383-482, 2000-2039`](../ramulator/src/Controller.h#L383-L482). Per ComPASS §5.1 (*"PIM-ACT changes the state of all banks within a channel"*), ALL policies (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC`) use `channel_in_pim_mode` + `channel_active_pim_row`. Switching modes closes every open rank in the channel via `pick_channel_prea_addr()`, protected by atomic `channel_switch_in_progress` / `channel_switch_target_pim` (preventing old-mode hits or `find_safe_no_prea_req` fallbacks mid-switch, cleared on channel close including `otherq` refreshes). `pim_scope = rank` / `eblc_rank` and `bg_in_pim_mode` remain wired for Section 4 ablations.

### Decision Group C — PIM Execution Model, Periodic Release & Schedulers
1. **Sequential `PIM_READ` Stream + DQ Occupancy + §4.1/§5.1 Serialization:** [`PIMRequestGenerator`](../ramulator/src/Controller.h#L172-L291). `65,536` `PIM_READ`s/ch/job (`1,024` 64-col rows), `nBL = 8` DQ bus occupancy (`524,288` DQ ticks/job), uniform row-boundary `Command::PREA` (`PIM_Row_PREAs`), and `+4`-tick `PIM-ACT` `tRCD` decode penalty -> `PIM-Only = 699,394` ticks (`38.38 GB/s`).
2. **Dynamic Target & Duty Cycle (`0.83`):** `pim_target_time = 2.15 × PIM_Only = 1,503,697` ticks (`period = round(T / 0.83) = 1,811,683` ticks). Idle pauses execute unconstrained Host `FR-FCFS`.
3. **Fair Shared-Queue Baselines:** `readq/writeq = 64/64`; `FR-FCFS` (`Controller.h:1687`) & `Batch` (`batch_size = 64`, `current_batch_id > 0` guarded, `Controller.h:1699-1771`) enforce a `<= 50%` (`<= 32/64`) PIM occupancy cap in `readq`, `age_cap = -1L`, `writeq` rank protection in write mode, and `find_safe_no_prea_req` non-batch fallback.
4. **Symmetric `32 B` Turn Quotas (`N:P`) & `AT-BLC` / `E-BLC`:** [`Controller.h:1525-1555, 1773-1940, 2149-2160`](../ramulator/src/Controller.h#L1525-L1555). `pim_q.max = 2`, `P_limit = 64`, `N_limit = 64 ∈ [16, 128]` both count **`32 B` CAS bursts** (`1:1` granularity; `(type, line)` pairing in `turn_started_host_lines` + `count_host_in_flight()` keeps `64 B` cache lines atomic). `AT-BLC` adapts per `tREFI` (`12,480`) against fixed `0.90T` (`blc_step = 8`, `blc_lambda = 0.01`, `host_util > 0.50`). `E-BLC` adds turn-boundary/end-of-turn slack-gated quota lending (`eblc_elastic_quota`, Section 4 rank/BG BLP hooks ready via `pim_scope`).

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
