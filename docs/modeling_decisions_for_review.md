# Ramulator & ComPASS Modeling Decisions & Audit Reference (For Independent Review)

**Branch:** `modelling_correction`  
**Purpose:** Single self-contained technical specification of every architectural, timing, protocol, scheduling, workload, and evaluation modeling decision in `ramulator/` — explicitly compiled so an independent reviewer or AI can inspect why **BLC policies (`ST-BLC`, `AT-BLC`, `E-BLC`) suffer high host slowdown on `SPEC CPU2006`** (`39.54%–40.30%` whole-run, `~14.1M–14.3M` total cycles vs. `10.92M–10.93M` for `FR-FCFS`/`Batch`) and isolate any remaining modeling inaccuracies, hidden cycle overheads, or target-scaling artifacts.

---

## 1. Observed Symptom Under Investigation (`SPEC CPU2006` vs. `SPEC CPU2026`)

Verified metrics from [`ramulator/results/compass_evaluation_metrics.csv`](../ramulator/results/compass_evaluation_metrics.csv) (`SPEC CPU2006`) and [`ramulator/results/spec2026/compass_evaluation_metrics.csv`](../ramulator/results/spec2026/compass_evaluation_metrics.csv) (`SPEC CPU2026`):

### 1.1 `SPEC CPU2006` (`16`-Core Memory-Intensive Mix, `PIM_Target = 1,501,571` ticks, `PIM_Only = 698,405` ticks)

| Policy | Host IPC | Slowdown | WinSlow (`j >= 1`) | Job0 WinSlow | IsoSlow | Host BW (Win) | PIM Jobs / Missed | SteadyMn / MaxJob | Mode PREAs | Stall Cycles | Total Cycles | PerJob Extra Cyc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `13.5963` | `0.00%` | `0.00%` | `0.00%` | `0.00%` | `31.043` (—) | — | — | `0` | `0` | `7,083,851` | `0.0` |
| **`FR-FCFS`** | `9.8547` | `27.52%` | `8.71%` | `24.62%` | `47.14%` | `20.668` (`20.156`) | `6.00 / 6` (`True`) | `1,794,065 / 1,839,248` | `55,724` | `3,715,995` | `10,929,367` | `637,916.8` |
| **`Batch`** | `10.0088` | `26.39%` | `9.58%` | `21.57%` | `46.63%` | `20.675` (`20.247`) | `6.00 / 6` (`True`) | `1,796,501 / 1,847,475` | `55,735` | `3,704,555` | `10,917,096` | `636,926.8` |
| **`ST-BLC`** | `9.7757` | `28.10%` | `24.58%` | `16.66%` | `46.65%` | `19.758` (`19.700`) | `4.00 / 4` (`True`) | `2,628,394 / 2,656,985` | `35,029` | `3,532,153` | `11,713,772` | `1,034,475.8` |
| **`AT-BLC`** | **`8.1164`** | **`40.30%`** | **`26.67%`** | **`43.13%`** | **`56.89%`** | `16.135` (`11.460`) | **`8.00 / 0`** (`False`) | `1,357,167 / 1,363,819` | `61,940` | **`5,958,336`** | **`14,257,248`** | **`896,674.6`** |
| **`E-BLC`** | **`8.2208`** | **`39.54%`** | **`24.80%`** | **`42.72%`** | **`56.74%`** | `16.213` (`11.761`) | **`8.00 / 0`** (`False`) | `1,353,404 / 1,366,951` | `62,113` | **`5,978,683`** | **`14,099,479`** | **`876,953.5`** |

### 1.2 `SPEC CPU2026` (`26` Traces, `2 × 16`-Core Mixes Averaged, Same `PIM_Target` & `PIM_Only`)

| Policy | Host IPC | Slowdown | WinSlow (`j >= 1`) | Job0 WinSlow | IsoSlow | Host BW (Win) | PIM Jobs / Missed | SteadyMn / MaxJob | Mode PREAs | Stall Cycles | Total Cycles |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Baseline`** | `41.7103` | `0.00%` | `0.00%` | `0.00%` | `0.00%` | `34.909` (—) | — | — | `0` | `0` | `4,706,490` |
| **`FR-FCFS`** | `36.4385` | `12.69%` | `52.02%` | `11.41%` | `57.87%` | `21.892` (`14.968`) | `4.50 / 0` (`0/2`) | `1,164,132 / 1,355,254` | `31,518` | `2,593,376` | `7,910,887` |
| **`Batch`** | `36.4462` | `12.68%` | `47.88%` | `11.41%` | `57.87%` | `21.896` (`15.876`) | `4.50 / 0` (`0/2`) | `1,232,169 / 1,468,221` | `33,370` | `2,672,534` | `7,910,091` |
| **`ST-BLC`** | `36.8028` | `11.77%` | `N/A` | `8.66%` | `58.31%` | `20.204` (`19.066`) | `4.00 / 5` (`2/2`) | `2,120,532 / 2,503,047` | `32,071` | `3,107,948` | `8,730,492` |
| **`AT-BLC`** | `36.6201` | `12.24%` | `58.46%` | `8.98%` | `58.34%` | `17.495` (`11.531`) | `6.00 / 0` (`0/2`) | `1,309,464 / 1,365,823` | `44,881` | `4,445,154` | `10,262,025` |
| **`E-BLC`** | **`36.9727`** | **`11.41%`** | `59.69%` | **`8.28%`** | `58.21%` | `18.475` (`12.640`) | `5.00 / 0` (`0/2`) | `1,353,714 / 1,360,944` | `42,040` | `4,237,884` | `9,644,155` |

> **Core Paradox for `SPEC CPU2006`:** Even though `AT-BLC` and `E-BLC` are the **only** policies meeting PIM QoS on `SPEC2006` (`0/8` missed jobs vs. `6/6` misses on `FR-FCFS`/`Batch` and `4/4` on `ST-BLC`), they incur `~14.1M–14.3M` total cycles (`PerJob_Extra_Cyc = 877K–897K` per job > `PIM_Only = 698,405` ticks — i.e., worse than serial `Baseline + PIM_Only` on a per-job basis!) and `40%` host slowdown. On `SPEC2026`, `E-BLC` leads whole-run slowdown (`11.41%`, `Job0_WinSlow = 8.28%`, `0/2` misses), yet `AT-BLC`/`E-BLC` still lose `895K–926K` extra cycles/job (`> 698K` `PIM-Only`).

---

## 2. Exhaustive Catalog of Current Modeling Decisions

### Decision Group A — Clock Domain, Processor Pipeline & Termination
1. **CPU:DRAM Tick Ratio = `1:1` (`3.20 GHz` CPU vs. `3200 MHz` WCK / `800 MHz` CK):**  
   - [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg#L16-L17), [`Main.cpp`](../ramulator/src/Main.cpp#L123-L152).  
   - `tCK_sim = 0.3125 ns` (matches WCK half-rate period). At `cpu_tick:mem_tick = 1:1`, all 16 OOO cores execute at `3.20 GHz` instead of ComPASS's `2.4 GHz` CPU (`3:1` relative to `800 MHz` CK).  
   - *Implication:* Drives `SPEC2006` standalone host memory demand to `31.04 GB/s` (`60.6%` of `51.2 GB/s` peak), leaving much tighter headroom than a `2.4 GHz` host.
2. **`16`-Core OOO Model (`cache = no`, Filtered Pin Traces):**  
   - [`Processor.h`](../ramulator/src/Processor.h), [`Processor.cpp`](../ramulator/src/Processor.cpp), [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg#L20-L26).  
   - `ipc = 4`, `ROB depth = 128`, no L1/L2 cache simulation (`cache = no` because traces are L3-filtered), per-`Trace` writeback tracking (`has_write`, `write_addr`, `line_num`).  
   - Each `64 B` host line (`addr_map_fix = on`, `host_line_bursts = 2`) splits into two `32 B` bursts (`b0.is_line_first_half = true`, `b1 = false`), waking the ROB only when **both** bursts complete.
3. **Warmup Isolation & Termination Criteria:**  
   - `warmup_insts = 200,000` runs forced host-only `FR-FCFS` (`Controller.h:1594`) so all policies exit warmup identically (`548,117` ticks on `SPEC2006`; `127,482` / `167,245` on `SPEC2026`).  
   - `expected_limit_insts = 2,000,000` with `early_exit = on`: simulation runs until **every** core reaches `2M` instructions. Per-core `IPC` for `Host_IPC` and `Weighted_Speedup` uses frozen `record_insts_core_c / record_cycs_core_c` at each core's `2M` checkpoint ([`Main.cpp`](../ramulator/src/Main.cpp), [`evaluate_policies.py`](../ramulator/evaluate_policies.py)).  
   - *Implication:* Slow memory-bound cores (e.g., `mcf`, `lbm` in `SPEC2006`, or `1–2` remaining slow cores during `j >= 1` in `SPEC2026`) stretch `Total_Cycles` up to `10.9M–14.3M` ticks, exposing `6–8` PIM jobs on `Total_Cycles` even after faster cores retired.

### Decision Group B — LPDDR5 Geometry, AC Timings & `PREA` Physics
1. **Organization & Mapping:** `LPDDR5_8Gb_x16 @ LPDDR5_6400`, `4 Ch × 2 Ranks × 4 Bank Groups × 4 Banks/BG` (`1<<15 = 32,768` rows/bank, `2 KB` page / `64` BL16 cols, `8,589,934,592` B = `8.00 GiB`, `51.2 GB/s` peak), `RoBaRaCoCh` ([`LPDDR5.h`](../ramulator/src/LPDDR5.h#L140-L177), [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg#L6-L10)).
2. **Core Row/CAS & Refresh Timings (`0.3125 ns` ticks):**  
   - [`LPDDR5.cpp`](../ramulator/src/LPDDR5.cpp): `nBL=8`, `nCCD=4`, `nCL=58`, `nRCD=58`, `nRPpb=58`, **`nRPab=64`**, `nCWL=30`, **`nRAS=134`**, `nRC=192`, **`nRTP=24`**, `nWR=60` (`WR->PREA` = `98`), `nRRD=16`, `nFAW=64`, `nREFI=12,480`, `nRFCab=672` (`8Gb`), `nRFCpb=320`, `nPBR2PBR=288`, `nPBR2ACT=24`.  
   - **Critical physical cost of `Command::PREA`:** Issuing rank-wide `PREA` requires waiting for all active banks in the rank (`max(nRAS=134, nRTP=24, CWL+BL+WR=98)`), then blocking all 16 banks in the rank for `nRPab = 64` ticks, then `nRCD = 58` ticks to re-activate — **`146–256` ticks** of turnaround bubble PLUS closing **all 16 open host banks** (`rowtable->update(PREA)`).

### Decision Group C — PIM Execution Model & §4.1/§5.1 Serialization
1. **Sequential Single-Bank Micro-Request Stream with Channel DQ Occupancy:**  
   - [`PIMRequestGenerator`](../ramulator/src/Controller.h#L172-L270): `pim_work = 65,536` `PIM_READ` micro-requests/ch/job (`1,024` macro rows × `64` columns), round-robinning across banks (`2` ranks × `16` banks = `32` banks, wrapping row every `32` rows/macros).  
   - **DQ Bus Occupancy:** Every `PIM_READ` issues physical DRAM `RD` (`nBL = 8` ticks on the channel data bus). Thus `65,536 × 8 = 524,288` ticks of every `PIM-Only` job is pure DQ bus saturation (`~75%` of `698,405` ticks).
2. **Uniform §4.1/§5.1 Row-Boundary `PREA` + `+4`-tick `PIM-ACT` Decode Penalty:**  
   - [`Controller.h`](../ramulator/src/Controller.h#L1970-L1989): Enforced identically across **`PIM-Only`**, **`FR-FCFS`**, **`Batch`**, **`ST-BLC`**, **`AT-BLC`**, and **`E-BLC`**:
     - Every new 64-col PIM row requires rank-wide `Command::PREA` (`PIM_Row_PREAs` if same rank was already in PIM mode with another open PIM row, `rank_active_pim_row[r] != row`) followed by `PIM-ACT` (`pim_act_count`).
     - `PIM-ACT` adds `+4` ticks (`+1 CK = 1.25 ns`) onto `nRCD` (`58 + 4 = 62` ticks) via `bank_pim_cas_ready`.
   - **`PIM-Only` Reference Result:** **`698,405` ticks** (`0.2183 ms`, `38.44 GB/s` active BW out of `51.2 GB/s`), consisting of `4,096` `PIM-ACT`s, `3,668` `PIM_Row_PREAs`, `420` `Ref_PREAs`, `262,144` `RD`s, and **`321,524` `PREA_Stall_Cycles`**.
   - *Key Architectural Question:* Does ComPASS §5.1 intend `PIM-ACT` + `PREA` to serialize one bank/macro at a time *with* `64 × nBL` DQ bus traffic, or do real bank-parallel PIM MACs avoid saturating DQ? Combining both DQ bus saturation (`524K` ticks) *and* rank-wide row-boundary `PREA` (`~321K` stall ticks) leaves very high baseline PIM occupancy (`~46.5%` of `1.50M`-tick target in `PIM-Only` alone!).

### Decision Group D — Dynamic QoS Target & Periodic Release (`pim_duty_cycle = 0.83`)
1. **QoS Target:** [`evaluate_policies.py`](../ramulator/evaluate_policies.py) sets `pim_target_time = 2.15 × PIM_Only = 1,501,571` ticks (`0.4692 ms`).
2. **Periodic Job Release (`pim_duty_cycle = 0.83`):**  
   - [`Controller.h`](../ramulator/src/Controller.h#L1243-L1350), [`LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg#L34):
     `period = round(pim_target_time / pim_duty_cycle) = round(1,501,571 / 0.83) = 1,809,122` ticks.  
   - If a job finishes before `period`, PIM pauses (`pim_job_paused = true`, unconstrained host `FR-FCFS` until `next_pim_job_release_clk`).  
   - **Critical Subtlety:** When `FR-FCFS` / `Batch` / `ST-BLC` overrun `period` (`1.80M–2.66M > 1.81M`), they wrap **immediately** (`pim_job_start_clk = clk`) with zero idle gap, and because total run duration is shorter (`10.9M` vs `14.3M`), `FR-FCFS`/`Batch` execute **`6.0` jobs** (`1.58M` PIM reqs) while `AT-BLC`/`E-BLC` obey the SLA (`MaxJob = 1.36M < 1.81M`) and execute **`8.0` full jobs** (`2.10M` PIM reqs — **`+33%` more PIM work completed**!).

### Decision Group E — Scheduler Mechanics (`FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `E-BLC`)
1. **`FR-FCFS` & `Batch` (`PAR-BS`):**  
   - [`Controller.h:1594-1675`](../ramulator/src/Controller.h#L1594-L1675).  
   - Shared `64`-entry `readq` / `writeq` with a **`<= 50%` (`<= 32/64`) PIM occupancy cap** in `readq` so PIM cannot lock host reads out of `readq`.  
   - Pure row-hit-first (`age_cap = -1L`, `prefer_same_mode = false`); `write_mode` protects write ranks (`queue_rank_mask(&writeq)`) before issuing host/PIM fallback; `Batch` marks up to `batch_size = 64` arrival-ordered entries on `readq` and uses `find_safe_no_prea_req` on non-batch fallback.
2. **`ST-BLC`, `AT-BLC`, & `E-BLC` (`pim_q.max = 2`):**  
   - [`Controller.h:1676-1838`](../ramulator/src/Controller.h#L1676-L1838).  
   - Turn quotas: `N_limit` initialized to `64` (`[N_min=16, N_max=128]`), `P_limit = 64` (exactly 1 macro). Host quota counts **paired `64 B` cache lines** (`!req->is_line_first_half`, `Controller.h:2021`).  
   - Drain-only `only_started` mode engages once `(completed + in_flight) >= quota` (including `actq` and `(req.type, line)` tracking), never stranding half-issued `PRE`/`ACT` requests across turns.  
   - Early host turn allows `prefer_same_mode = false` (amortize rank flips); late turn (`rem_host <= 4`) sets `prefer_same_mode = true` and blocks rank switches if a host-mode rank already has pending host requests.  
   - `pim_idle` bypasses all turn/quota limits into pure unconstrained `FR-FCFS` during periodic idle gaps.
3. **`AT-BLC` & `E-BLC` Rate Adaptation (ComPASS §5.4 Eq. 1–2):**  
   - [`Controller.h:1447-1477`](../ramulator/src/Controller.h#L1447-L1477):  
     - Target time inside controller: `effective_target_T = 0.90 × pim_target_time = 1,351,414` ticks (fixed 10% safety margin, `blc_lambda = 0.01`, `blc_step = 8`, `ref_interval = 12,480`).  
     - Every `tREFI` (`12,480` ticks):  
       $$\text{current\_rate} = \frac{\text{pim\_job\_work\_completed}}{\max(1, \text{clk} - \text{pim\_job\_start\_clk})}, \quad \text{expected\_rate} = \frac{\text{total\_pim\_work}}{0.90\,T}, \quad \delta = \frac{\text{current\_rate} - \text{expected\_rate}}{\text{expected\_rate}}$$  
     - If $\delta > 0.01$ **and** `host_util > 0.50`: `N_limit = min(128, N_limit + 8)`.  
     - If $\delta < -0.01$: `N_limit = max(16, N_limit - 8)`.  
     - Cleanly resets per job (`pim_job_work_completed = 0`, `pim_job_start_clk = clk`, `last_ref_epoch = clk`, `epoch_host_* = 0`).
4. **`E-BLC` Current Extensions (Section 3 Baseline Scope — Section 4 Deferred):**  
   - [`Controller.h:1676-1767`](../ramulator/src/Controller.h#L1676-L1767): Cross-rank atomic CAS BLP bypasses (`require_hit = true`, rank mask against pending queue) + turn-boundary/end-of-turn elastic quota lending (`eblc_elastic_quota`, capped at `N_max`). Bank-group isolation (`4 BG`), `PREA` lookahead, and remaining-slack QoS control are intentionally deferred to Section 4.

---

## 3. Top Suspects & Open Audit Questions for the External Reviewer

If an independent reviewer inspects why `AT-BLC`/`E-BLC` take `14.1M–14.3M` cycles (`~40%` slowdown, `877K–897K` extra cycles/job) on `SPEC CPU2006`, these **6 suspects** merit direct code & sensitivity scrutiny:

1. **Suspect 1 — `P_limit = 64` + `N_limit -> 16` Multiplies Rank-Wide Mode-Switch `PREA`s (`61,940–62,113` `Mode_PREAs`):**  
   - Look at [`atblc_N_timeline_ch0.csv`](../ramulator/results/atblc_N_timeline_ch0.csv): on `SPEC2006`, `N` drops `64 -> 56 -> 48 -> 40 -> 32 -> 24 -> 16` in the first `6` `tREFI` epochs (`74,880` ticks) and stays oscillating in `[16, 32]`.  
   - At `P = 64` and `N = 16`, a channel switches Host <-> PIM every `~64` PIM reads + `16` host cache lines, wiping **all 16 open host banks** (`Command::PREA`) twice per round-trip: **`61,940` Mode PREAs** and **`5,958,336` `PREA_Stall_Cycles`** (`~1.49M` stall cycles per channel!) — **more than double** the stall cycles of `ST-BLC` (`3,532,153`) and `+60%` above `FR-FCFS` (`3,715,995`).  
   - *Question to check:* Should host vs. PIM turn switches scale `P` proportionally (`P > 64`, e.g., `2–4` macros = `128–256` per PIM turn when `N` is small), or is ComPASS's turn granularity fundamentally `> 1` macro when rank-wide `PREA` costs `146–256` ticks?
2. **Suspect 2 — `0.90 * T` Fixed Target + `pim_q` Underfill During Turn-Rate Computation:**  
   - Why does `current_rate` fall behind `0.90T = 1,351,414` immediately at `N = 64` (`epochs 1..6`)? Because `P = 64` PIM turn + `Mode PREA` + `64` host cache lines (`128` 32B bursts) + `Mode PREA` yields ~`45%` PIM progress rate on `SPEC2006` (`ST-BLC` finishes at `2.63M`, nearly `2×` `1.35M`). Once `N` clamps at `16`, PIM finishes at `1.35M–1.36M`, **leaving `Host` only `~11.5 GB/s` during active windows** (`WinSlow = 26.67%` `AT-BLC` vs `8.71%` `FR-FCFS`!).  
   - *Question to check:* Is the `2.15 × PIM_Only` target (`1.50M` ticks) + `0.90T` (`1.35M`) feasible on `SPEC2006` without sacrificing host BW when `PIM_Only` itself already includes `321K` of row-boundary `PREA` stalls + `524K` DQ ticks (`698K` total)? Or does ComPASS's `2.15x` factor assume DQ-free / bank-parallel `PIM-ACT`?
3. **Suspect 3 — Cumulative Rate vs. Windowed Rate (`Controller.h:1458`) + `epoch_host_budget` Denominator (`Controller.h:1463-1464`):**  
   - Wait: `current_rate` divides cumulative `pim_job_work_completed` by total `elapsed_in_job`, NOT windowed work over the last `tREFI`. Thus any early stall in a job creates long-lived integral lag forcing `N` down even after bandwidth improves.  
   - Also check `active_budget` at `Controller.h:1463`: when `tb_pim_turn == false` and a long host drain starts, or when no host turn finished inside one `12,480`-tick epoch, could `host_util` gate `N` growth unevenly?
4. **Suspect 4 — Channel-Wide `tb_pim_turn` Switching Both Ranks Simultaneously vs. ComPASS Hardware Assumptions:**  
   - Even though `rank_in_pim_mode` is tracked per rank, `Controller` holds a **single per-channel** `tb_pim_turn` boolean (`Controller.h:350`) and alternates Host and PIM phases across the channel, with `Host` spread across Rank `0` & Rank `1` by `RoBaRaCoCh`. Consequently, almost every turn flips both ranks via `PREA`.
5. **Suspect 5 — Why Does `FR-FCFS` Beat `AT-BLC` on `SPEC2006` `WinSlow` (`8.71%` vs `26.67%`) Yet Lose on `SPEC2026` (`11.41%` vs `8.98%` on `Job0`)?**  
   - Look closely at `SPEC2006` `WinSlow (j >= 1)` = **`8.71%`** vs `Job0_WinSlow` = **`24.62%`** on `FR-FCFS`! Why is `FR-FCFS`'s steady-state `j >= 1` `WinSlow` (`8.71%`) so much lower than `AT-BLC`'s (`26.67%`) while doing `20.16 GB/s` vs `11.46 GB/s` Host BW? Because under `FR-FCFS` shared-queue row-hit-first (`<= 32/64` PIM slots), **`FR-FCFS` naturally coalesces long bursts of open-row host reads/writes AND long bursts of PIM reads without forced `N=16 / P=64` turn switching** (`55.7K` PREAs across fewer total PIM reqs and longer intervals vs `61.9K` PREAs in `AT-BLC`, AND `FR-FCFS` drops PIM Active BW to `14.96 GB/s`, missing `6/6` PIM deadlines!).  
   - *Key question:* Is there a missing bug in `Controller.h`'s `BLC` path (e.g., idle cycles between host turn end and PIM turn start, `pim_q` under-filling to `0` mid-turn at `Controller.h:1687/1779`, `pim_row_conflict` check, or `actq` draining stalls) adding avoidable bubbles that inflate `AT-BLC`/`ST-BLC` stalls?
6. **Suspect 6 — `1:1` (`3.20 GHz` CPU) vs. `2.4 GHz` CPU Scaling:**  
   - Does re-testing at `cpu_tick:mem_tick = 3:4` (or `2.4 GHz` equivalent) bring `SPEC2006` standalone host demand from `60.6%` BW down into a regime where `AT-BLC`/`E-BLC` meet QoS at high `N` (`64–128`)?

---

## 4. Suggested Reading Order for External AI Audit

1. [`ramulator/configs/LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg) — active hardware, timing, queue, duty cycle, and turn parameters.
2. [`ramulator/src/Controller.h`](../ramulator/src/Controller.h):
   - Lines `172–360`: `PIMRequestGenerator`, mode-switch / row-boundary helpers, state variables.
   - Lines `1243–1478`: `record_pim_completion()`, periodic `pim_duty_cycle` release/wrap, `pim_gen` admission (`is_shared_q` vs `pim_q`), `AT-BLC`/`E-BLC` `tREFI` adaptation loop.
   - Lines `1594–1838`: `FR_FCFS`, `BATCH`, `E_BLC`, and `ST_BLC`/`AT_BLC` scheduling branches.
   - Lines `1841–2047`: `PREA_Stall_Cycles`, command accounting, `CAS` quota increments, and `issue_cmd()`.
3. [`ramulator/src/Memory.h`](../ramulator/src/Memory.h#L440-L490), [`ramulator/src/Processor.cpp`](../ramulator/src/Processor.cpp#L400-L460), [`ramulator/src/Main.cpp`](../ramulator/src/Main.cpp#L90-L255) — `64 B` split requests, trace filtering, and checkpoint/window capture.
4. [`ramulator/evaluate_policies.py`](../ramulator/evaluate_policies.py#L430-L750) — QoS, IPC, `WinSlow`, `Job0_WinSlow`, and `PerJob_Extra_Cyc` derivations.
5. [`ramulator/results/atblc_N_timeline_ch0.csv`](../ramulator/results/atblc_N_timeline_ch0.csv) & [`ramulator/results/eblc_N_timeline_ch0.csv`](../ramulator/results/eblc_N_timeline_ch0.csv) — actual `N(t)` trajectories on `SPEC2006`.
