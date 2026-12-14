# Ramulator & ComPASS Modeling Decisions & Audit Reference (For Independent Review)

**Branch:** `modelling_correction`  
**Purpose:** Single self-contained technical specification of every architectural, timing, protocol, scheduling, workload, and evaluation modeling decision in `ramulator/` — updated after fixing the `FR-FCFS`/`Batch` dual-rank loophole, `2:1` Host:PIM burst asymmetry, `Batch` `batch_id == 0` collision, `actq` mid-switch deadlock, and core-exhaustion window bias — so any independent reviewer or AI can verify the verified Section 3 baseline and inspect remaining physical trade-offs (e.g., DQ-bus occupancy and target scaling).

---

## 1. Verified Benchmark Tables (`SPEC CPU2006 2.15x`, `SPEC CPU2026 2.15x`, `SPEC CPU2006 3.0x`)

Ref: `PIM_Only = 699,394` ticks (`0.2186 ms`, `Active BW = 38.38 GB/s`), `2.15x Target = 1,503,697` ticks (`0.4699 ms`), `3.0x Target = 2,098,182` ticks (`0.6557 ms`).

### 1.1 `SPEC CPU2006` (`2.15x` Default Target) — [`spec2006/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd | Host BW (`WinHostBW`) | `HLineHit%` (`64 B`) | ActPIM BW | Mode PREAs (`PREA/Job`) | Stall Cycles | MaxJob (`Max/Tgt`, `Miss`) | Total Cycles |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `13.5963` | `0.00%` | `1.0000x` | `31.04` (`—`) | `11.25%` | `—` | `0` (`—`) | `0` | — | `7,083,851` |
| **`FR-FCFS`** | `7.9803` | `41.31%` | `0.5171x` | `15.19` (`14.48`) | `-0.10%` | `15.06` | `113,290` (`15,066.0`) | `9,135,541` | `1,928,704` (`1.283x`, `True`) | `15,116,419` |
| **`Batch`** | `6.2385` | `54.12%` | `0.4051x` | `12.13` (`11.32`) | `0.48%` | `16.06` | `164,165` (`16,519.3`) | `13,186,198` | `1,855,394` (`1.234x`, `True`) | `19,850,499` |
| **`ST-BLC`** | `8.4767` | `37.65%` | `0.5547x` | `16.42` (`15.39`) | `3.43%` | `15.87` | `94,193` (`11,779.8`) | `8,225,004` | `1,704,206` (`1.133x`, `True`) | `14,426,288` |
| **`AT-BLC`** | `8.0086` | `41.10%` | `0.5301x` | `15.96` (`11.16`) | `6.31%` | `19.79` | `90,373` (**`11,436.1`**) | `7,876,943` | **`1,370,058`** (`0.911x`, **`False`**) | `14,329,353` |
| **`E-BLC`** | **`8.1762`** | **`39.86%`** | **`0.5430x`** | `16.15` (`11.50`) | **`6.58%`** | `19.80` | `92,024` (`11,587.2`) | `7,997,760` | **`1,368,970`** (`0.910x`, **`False`**) | `14,248,303` |

### 1.2 `SPEC CPU2026` (`2.15x` Target, 2-Mix Avg) — [`spec2026/target2.15/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/target2.15/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd | Host BW (`WinHostBW`) | `HLineHit%` (`64 B`) | ActPIM BW | Mode PREAs (`PREA/Job`) | Stall Cycles | MaxJob (`Max/Tgt`, `Miss`) | Total Cycles |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `41.7103` | `0.00%` | `1.0000x` | `34.91` (`—`) | `85.79%` | `—` | `0` (`—`) | `0` | — | `4,706,490` |
| **`FR-FCFS`** | `34.5301` | `17.34%` | `0.7566x` | `16.06` (`10.42`) | `72.50%` | `20.10` | `95,576` (`15,593.9`) | `7,154,700` | `1,636,313` (`1.088x`, `1/2`) | `11,274,844` |
| **`Batch`** | `33.1573` | `20.72%` | `0.7210x` | `15.61` (`10.43`) | `74.41%` | `19.76` | `97,181` (`15,798.2`) | `7,074,452` | `1,538,175` (`1.023x`, `1/2`) | `11,588,019` |
| **`ST-BLC`** | `35.9055` | `14.02%` | `0.7975x` | `17.37` (`14.93`) | `73.29%` | `16.70` | `68,904` (`11,668.4`) | `5,965,738` | `1,771,690` (`1.178x`, `2/2`) | `10,352,190` |
| **`AT-BLC`** | `36.1293` | `13.46%` | `0.8023x` | `17.24` (`11.03`) | `74.33%` | `20.38` | `67,366` (**`11,306.8`**) | `5,802,674` | **`1,377,776`** (`0.916x`, **`0/2`**) | `10,431,186` |
| **`E-BLC`** | **`36.2050`** | **`13.26%`** | **`0.8037x`** | `17.35` (`11.35`) | **`74.52%`** | `20.44` | `68,427` (`11,427.2`) | `5,925,928` | **`1,373,996`** (`0.914x`, **`0/2`**) | `10,351,489` |

### 1.3 `SPEC CPU2006` (`3.0x` Lighter QoS Regime, `Target = 2,098,182` ticks) — [`spec2006/target3.0/compass_evaluation_metrics.csv`](../ramulator/results/spec2006/target3.0/compass_evaluation_metrics.csv)

| Policy | Host IPC | Slowdown | Wt Spd | Host BW (`WinHostBW`) | `HLineHit%` (`64 B`) | Mode PREAs (`PREA/Job`) | MaxJob (`Max/Tgt`, `Miss`) | Total Cycles |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FR-FCFS`** | `8.7731` | `35.47%` | `0.6137x` | `18.77` (`13.96`) | `4.29%` | `68,688` (`15,126.8`) | `2,133,198` (`1.017x`, `True`) | `12,028,317` |
| **`Batch`** | `7.2881` | `46.40%` | `0.4972x` | `15.52` (`11.02`) | `5.46%` | `89,184` (`16,218.0`) | `1,844,616` (`0.879x`, `False`) | `15,344,014` |
| **`ST-BLC`** | `9.1473` | `32.72%` | **`0.6463x`** | `20.11` (`15.33`) | **`6.69%`** | `54,172` (`11,769.0`) | `1,696,075` (`0.808x`, `False`) | `11,136,352` |
| **`AT-BLC`** | **`9.1606`** | **`32.62%`** | `0.6389x` | `19.64` (`16.21`) | `5.82%` | `55,019` (`11,719.8`) | **`1,906,052`** (`0.908x`, **`False`**) | `11,441,273` |
| **`E-BLC`** | `9.1458` | `32.73%` | `0.6379x` | `19.61` (`16.19`) | `6.11%` | `55,086` (`11,712.5`) | **`1,913,714`** (`0.912x`, **`False`**) | `11,457,425` |

---

## 2. Exhaustive Catalog of Active Modeling Decisions

### Decision Group A — Clock Domain, Processor Pipeline & Termination
1. **CPU:DRAM Tick Ratio = `1:1` (`3.20 GHz` CPU vs. `3200 MHz` WCK / `800 MHz` CK):** [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg#L16-L17), [`Main.cpp`](../ramulator/src/Main.cpp#L123-L152). `tCK_sim = 0.3125 ns`. At `1:1`, cores run at `3.20 GHz` (vs. ComPASS `2.4 GHz`), driving `SPEC2006` standalone demand to `31.04 GB/s` (`60.6%` of `51.2 GB/s`).
2. **`16`-Core OOO Model (`cache = no`, Filtered Pin Traces):** [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp). `ipc = 4`, `ROB = 128`, per-`Trace` writeback tracking (`has_write`, `write_addr`, `line_num`). Each `64 B` host cache line (`host_line_bursts = 2`) splits into two `32 B` bursts (`b0.is_line_first_half = true`, `b1 = false`), waking the ROB only when **both** bursts complete.
3. **Warmup Isolation & Termination:** `warmup_insts = 200,000` runs forced host-only `FR-FCFS` (`Controller.h:1687`) so all policies exit warmup identically (`548,117` ticks `SPEC2006`; `127,482`/`167,245` `SPEC2026`). `expected_limit_insts = 2,000,000` with `early_exit = on`; per-core IPC uses frozen `record_insts / record_cycs` at the `2M` checkpoint.
4. **Window Host Bandwidth & Row-Hit Metrics:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py#L405-L450). Steady-state co-execution host bandwidth (`Win_Host_BW_GBps`) is measured across steady-state jobs (`j >= 1`); noisy `TailWin`, `IsoSlow`, `WinSlow (Job 0)`, and mixed-unit `Jobs/Missed` columns were removed from baseline summary tables in favor of whole-run `Slowdown`, `WinHostBW`, `Max/Tgt`, and normalized `PREA/Job`. Row-hit rates use `1 - ACT / CAS` per channel for both Host (`per 64B line` and `per 32B burst`) and PIM (`per 32B req`).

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
