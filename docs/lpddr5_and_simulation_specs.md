# ComPASS Ramulator & LPDDR5 Simulation Specifications

This document serves as the single source of truth for the processor, memory organization, clock domain, LPDDR5-6400 AC timing, PIM request stream, scheduling policy, and evaluation metric specifications used in the `ramulator/` evaluation suite.

All values below reflect the verified configuration in [`configs/LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg), [`src/LPDDR5.h`](../ramulator/src/LPDDR5.h), [`src/LPDDR5.cpp`](../ramulator/src/LPDDR5.cpp), [`src/Controller.h`](../ramulator/src/Controller.h), [`src/Processor.h`](../ramulator/src/Processor.h), and [`evaluate_policies.py`](../ramulator/evaluate_policies.py).

---

## 1. Datasheet & Reference Provenance

| Source | Scope in Document | Applied to Model |
| :--- | :--- | :--- |
| **Intel Alder Lake Datasheet Vol. 1** (`Doc ID: 655258`, `lpddr5-dc-specification`) | DC electrical specifications ($V_{IL}$, $V_{IH}$, etc.) | Referenced for platform DC context; contains no DRAM AC timings. |
| **Micron Y4BM LPDDR5/LPDDR5X Addendum** (`Rev. D 08/2022`) | 12Gb die geometry (Table 3) and 12Gb refresh AC parameters (Table 4); defers row/CAS AC tables to *General LPDDR5 Specs 1/2/3* (p. 2) | Used for `LPDDR5_12Gb_x16` geometry and `tRFCab`, `tRFCpb`, `tPBR2PBR`, `tPBR2ACT`. |
| **Rayson LPDDR5 Datasheet** (`RS768M32LG5D2FDB-31BT` / `RS1536M32LG5D4FDB-31BT`, `Rev. 1.1 2024-07-18`) | `6400 Mb/s/pin`, `800 MHz CK / 3200 MHz WCK` (`4:1`), `12.8 GB/s` per x16 channel, 12Gb addressing (Sec. 3.3), 12Gb refresh AC parameters (Table 2) | Used for clock/bandwidth mapping (`6400` rate, `12.8 GB/s/ch`), `LPDDR5_12Gb_x16` geometry, and refresh parameters. |
| **Existing Ramulator `LPDDR5-6400` (`8Gb`) Preset + JEDEC 8Gb `tRFCab`/`tREFI`** | Core row/CAS timings (`nCL` through `nFAW`) and 8Gb baseline config | Preserved for active default `LPDDR5_8Gb_x16` |

---

## 2. Host Processor, Trace Limits & Address Mapping

Configured via `Core` / `Window` ([`src/Processor.h`](../ramulator/src/Processor.h)), `Memory` ([`src/Memory.h`](../ramulator/src/Memory.h)), and [`configs/LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg):

| Parameter | Value | Notes |
| :--- | :--- | :--- |
| **CPU Cores** | `16` OOO cores | Multi-core trace mixes (`Core` + `Window`) |
| **Core Pipeline** | Issue/Retire width (`ipc`) = `4`, ROB (`depth`) = `128` | Defined in `Window` (`Processor.h`) |
| **On-Chip Caches (`cache`)** | `no` (filtered memory traces) | L1 (`32 KB`, `8`-way, `16` MSHRs) / L2 (`256 KB`, `8`-way, `16` MSHRs) bypassed; per-`Trace` writeback state (`has_write`, `write_addr`, `line_num`) |
| **Virtual-to-Physical (`translation`)** | `Random` (`srand(0)`) | Deterministic `4 KB` random page mapping seeded with `srand(0)` in `Memory` constructor (`addr_overflow_requests == 0` across all 16 cores) |
| **Warmup Limit (`warmup_insts`)** | `200,000` instructions | Runs forced host-only `FR-FCFS`; stats & QoS timers start after warmup completes (`Stats::reset_stats()`, `last_ref_epoch = clk`) |
| **Simulation Limit (`expected_limit_insts`)** | `2,000,000` instructions | `early_exit = on`; in `Core::tick()`, `cpu_inst++` counts one instruction per L3-filtered trace line / writeback request, and per-core `IPC` freezes at `record_insts_core_c / record_cycs_core_c` at the 2M limit |
| **Address Mapping (`Memory::Type`)** | `RoBaRaCoCh` | Row-Bank-Rank-Column-Channel |
| **Fixed Line Burst Mapping (`addr_map_fix`)** | `on` (`host_line_bursts = 2`) | Splits each `64 B` host cache line into `(b0, b1)` (`b0.is_line_first_half = true`); ROB wakes only after BOTH `32 B` bursts complete (`Core::receive` filters by `req.coreid == id`), and turn quotas count symmetric `32 B` bursts (matching `P = 64` `32 B` PIM bursts) while keeping `64 B` `(type, line)` pairs together |

---

## 3. Unified Clock Domain Model

Defined in `run_cputrace()` ([`src/Main.cpp`](../ramulator/src/Main.cpp)), `LPDDR5::init_speed()` ([`src/LPDDR5.h`](../ramulator/src/LPDDR5.h)), and `read_cfg_clock()` ([`evaluate_policies.py`](../ramulator/evaluate_policies.py)):

| Parameter | Value | Derivation / Notes |
| :--- | :--- | :--- |
| **Speed Grade (`speed`)** | `LPDDR5_6400` | `6400 Mb/s` per pin |
| **Physical Clocks (Rayson Datasheet)** | `CK = 800 MHz` (`1.25 ns`), `WCK = 3200 MHz` (`0.3125 ns`) | `WCK:CK = 4:1` dual-clock DDR data transfer (`16n` prefetch / BL16) |
| **Simulator DRAM Tick (`tCK_sim`)** | **`0.3125 ns`** (`3200.0 MHz` effective) | Matches WCK half-rate tick (`1 dram_cycle = 0.3125 ns`); `BL16 = 8 ticks = 2.5 ns` |
| **CPU / DRAM Tick Ratio (`cpu_tick : mem_tick`)** | **`3 : 4` (Primary)** / `1 : 1` (Sensitivity) | `Main.cpp`: CPU steps `cpu_tick` times per `mem_tick` DRAM steps (`--cpu-tick` / `--mem-tick` overridable) |
| **Effective CPU Clock (`cpu_freq_ghz`)** | **`2.40 GHz`** (Primary) / `3.20 GHz` (`1:1`) | `(1.0 / tCK_sim) * (cpu_tick / mem_tick)` (`3.20 × 3/4 = 2.40 GHz`, matching ComPASS CPU frequency) |
| **Metric Time-Domain Rule** | IPC uses `cpu_cycles`; BW, latency (ns), QoS, and `PerJob_Extra_Cyc` use `dram_cycles` & `tCK_sim` | Request latencies (`req.depart - req.arrive`) and extra per-job cycles are strictly in `Controller::clk` (`0.3125 ns` DRAM ticks) to avoid `3:4` CPU/DRAM unit mixing |

---

## 4. LPDDR5-6400 Memory Organization & Peak Bandwidth

Defined in `LPDDR5::init_org()` ([`src/LPDDR5.h`](../ramulator/src/LPDDR5.h)) and [`configs/LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg):

| Parameter | Default (`LPDDR5_8Gb_x16`) | Added Datasheet Org (`LPDDR5_12Gb_x16`) |
| :--- | :--- | :--- |
| **Channels (`channels`)** | `4` | Configurable (tested with `4`) |
| **Ranks per Channel (`ranks`)** | `2` | Configurable (tested with `2`) |
| **Banks per Rank** | `16` (`4` Bank Groups $\times$ `4` Banks in BG mode) | `16` (`4` BG $\times$ `4` Banks / `16B` mode) |
| **Rows per Bank** | **`32,768`** (`1 << 15`, 8Gb die) | **`49,152`** (`3 << 14`, Micron Table 3 & Rayson Sec. 3.3) |
| **Raw Columns per Row** | `1,024` (`1 << 10`, `64` BL16 bursts) | `1,024` (`1 << 10`, `64` BL16 bursts) |
| **Row / Page Size** | `2,048 B` (`2 KB`: `64` bursts $\times$ `32 B`) | `2,048 B` (`2 KB`: `64` bursts $\times$ `32 B`) |
| **Channel Width (`channel_width`)** | `16 bits` (`x16`, `2 B`) | `16 bits` (`x16`, `2 B`) |
| **Prefetch / Burst Length (`prefetch_size`)** | `16` (`16n` BL16 -> `32 B` access granularity) | `16` (`16n` BL16 -> `32 B` access granularity) |
| **Per-Die `OrgEntry.size`** | `1024` (`8 Gb`) | `1536` (`12 Gb`) |
| **Simulated `dram_capacity` (4 Ch x 2 Ranks)** | **`8,589,934,592 B`** (`8.00 GiB` / 8 dies of `8Gb`) | `12,884,901,888 B` (`12.00 GiB` / 8 dies of `12Gb`) |
| **Peak Bandwidth / Channel** | **`12.8 GB/s`** (`6400e6 * 16 / 8`) | **`12.8 GB/s`** |
| **Peak System Bandwidth (`maximum_bandwidth`)** | **`51.2 GB/s`** (`4` channels $\times$ `12.8 GB/s`) | **`51.2 GB/s`** |

> **Active Default:** `LPDDR5-PIM.cfg` sets `org = LPDDR5_8Gb_x16`. Switching `org = LPDDR5_12Gb_x16` selects the Micron/Rayson 12Gb die geometry and refresh parameters automatically.

---

## 5. LPDDR5-6400 AC Timing Constraints (`src/LPDDR5.h` & `src/LPDDR5.cpp`)

All tick counts below are expressed in **`0.3125 ns`** simulator DRAM ticks (`1 ns = 3.2` ticks).

### 5.1 Core Command & Array Timings (`speed_table[LPDDR5_6400]`)

| Field | Ticks (`0.3125 ns`) | Time (`ns`) | Description / Derivation | Source Status |
| :--- | :---: | :---: | :--- | :--- |
| `nBL` | `8` | `2.500 ns` | BL16 burst duration on 16-bit bus (`6400 Mb/s`) | Rayson / JEDEC `16n` BL16 |
| `nCCD` | `4` | `1.250 ns` | Same-rank CAS-to-CAS command spacing (bounded by channel `nBL = 8`) | Preserved existing preset |
| `nRTRS` | `2` | `0.625 ns` | Rank-to-rank switching penalty | Preserved existing preset |
| `nDQSCK` | `2` | `0.625 ns` | DQS-to-CK timing offset | Preserved existing preset |
| `nCL` | `58` | `18.125 ns` | CAS Read Latency (`read_latency = nCL + nBL = 66` ticks = `20.625 ns`) | Preserved 8Gb preset (Core Spec 2/3) |
| `nRCD` | `58` | `18.125 ns` | Row-to-Column delay (`ceil(18 ns / 0.3125 ns)`) | Preserved 8Gb preset (~`18 ns`) |
| `nRPpb` | `58` | `18.125 ns` | Per-bank row precharge (`ceil(18 ns / 0.3125 ns)`) | Preserved 8Gb preset (~`18 ns`) |
| `nRPab` | `64` | `20.000 ns` | All-bank row precharge (`PREA -> ACT`, `PREA -> REF`) | Preserved existing 8Gb preset |
| `nCWL` | `30` | `9.375 ns` | CAS Write Latency | Preserved 8Gb preset (Core Spec 2/3) |
| `nRAS` | `134` | `41.875 ns` | Row active time (`ACT -> PRE/PREA`, ~`42 ns`) | Preserved 8Gb preset |
| `nRC` | `192` | `60.000 ns` | Row cycle time (`ACT -> ACT` same bank = `134 + 58`) | Preserved 8Gb preset (`60 ns`) |
| `nRTP` | `24` | `7.500 ns` | Read-to-Precharge (`RD -> PRE/PREA`) | Preserved 8Gb preset (`7.5 ns`) |
| `nWTR` | `24` | `7.500 ns` | Write-to-Read turnaround | Preserved 8Gb preset |
| `nWR` | `60` | `18.750 ns` | Write recovery (`WR -> PRE/PREA` uses `nCWL + nBL + nWR = 98` ticks = `30.625 ns`) | Preserved 8Gb preset |
| `nPPD` | `4` | `1.250 ns` | `PRE -> PRE` command spacing | Preserved existing preset |
| `nRRD` | `16` | `5.000 ns` | `ACT -> ACT` different banks (`5 ns`) | Preserved 8Gb preset |
| `nFAW` | `64` | `20.000 ns` | Four-Activate Window (`4 * 5 ns`) | Preserved 8Gb preset |
| `nCKE` | `15` | `4.688 ns` | Minimum CKE pulse width | Preserved existing preset |
| `nXP` | `24` | `7.500 ns` | Exit power-down to valid command | Preserved existing preset |
| `nSR` | `32` | `10.000 ns` | Minimum self-refresh time | Preserved existing preset |

### 5.2 Refresh & Per-Bank Refresh Timings (`LPDDR5::init_speed()` & `init_timing()`)

| Parameter | `LPDDR5_8Gb_x16` | `LPDDR5_12Gb_x16` | Description & Datasheet Reference |
| :--- | :--- | :--- | :--- |
| `nRFCab` | `672` (`210.0 ns`) | **`896` (`280.0 ns`)** | All-bank refresh cycle (`REF -> ACT/REF/REFPB`). `210 ns` matches 8Gb; **`280 ns` matches Micron Table 4 & Rayson Table 2**. |
| `nRFCpb` | `320` (`100.0 ns`, kept) | **`448` (`140.0 ns`)** | Per-bank refresh cycle same bank (`REFPB -> REFPB/ACT/REF`). **`140 ns` matches Micron Table 4 & Rayson Table 2**. |
| `nXSR` | `696` (`217.5 ns`) | **`920` (`287.5 ns`)** | Self-refresh exit (`tRFCab + 7.5 ns`). |
| `nPBR2PBR` | **`288` (`90.0 ns`)** | **`288` (`90.0 ns`)** | Rank-level `REFPB -> REFPB` across banks. Added from **Micron Table 4 & Rayson Table 2**. |
| `nPBR2ACT` | **`24` (`7.5 ns`)** | **`24` (`7.5 ns`)** | Different-bank `REFPB -> ACT` (`sibling = true`, BG/16B mode). Replaced `nRRD` (`16` = `5.0 ns`) per **Micron Table 4 & Rayson Table 2**. |
| `nREFI` (`1X`) | `12,480` (`3.900 us`) | `12,480` (`3.900 us`) | Refresh interval (`2X = 6240`, `4X = 3120` supported in `REFI_TABLE`). |

> **Deferred `LPDDR5.cpp` Cross-Rank DQ Timing Note (Held for Coordinated Rebuild):** Audit of `src/LPDDR5.cpp` (`speed_table[LPDDR5_6400]`: `nBL=8, nRTRS=2, nDQSCK=2, nCL=58, nCWL=30`) noted two missing `sibling = true` entries at `Level::Rank`: cross-rank `RD -> WR` (`nBL + nRTRS = 10` ticks vs. physical `nCL + nBL + nDQSCK + nRTRS - nCWL = 40` ticks) and cross-rank `WR -> WR` (`nBL + nRTRS = 10` ticks), while cross-rank `WR -> RD` (`30 + 8 + 2 - 58 = -18`) does not collide. `src/LPDDR5.cpp` is intentionally kept frozen here so all baseline, lending, BLP, QoS, and PREA-lookahead comparisons remain on identical AC timing; any fix should be bundled into a future coordinated rebuild (e.g., alongside DQ-free PIM MAC sensitivity).

---

## 6. Controller Queues, PIM Stream & Scheduling Parameters

Defined in `Controller` / `PIMRequestGenerator` ([`src/Controller.h`](../ramulator/src/Controller.h)):

| Component | Parameter | Value | Description |
| :--- | :--- | :--- | :--- |
| **Host Queues** | `readq.max` / `writeq.max` | `64` / `64` | Pure standard `FR-FCFS` (`age_cap = -1L`, `prefer_same_mode = false`, `writeq` rank protection in write mode) with configurable `pim_readq_cap = 0.50` (`<= 32/64` default, vs. `1.0` `100%` starvation sensitivity) |
| **Dedicated PIM Queue** | `pim_q.max` | `2` | Dedicated PIM request queue used by `ST_BLC`, `AT_BLC`, and `E_BLC` |
| **PIM Protocol (`ComPASS §4.1, §5.1`)** | Row-boundary `PREA` + `PIM-ACT` decode | Uniform across ALL policies | Requires rank-wide `Command::PREA` (`pim_row_prea_count`) before activating each new 64-col PIM row and charges `+4` ticks (`+1 CK = 1.25 ns`) extra `tRCD` on `PIM-ACT`; `4 BG x 4 banks/rank` mode tracking wired |
| **PIM Macro Buffer** | `MACRO_BUFFER_SIZE` / `DATA_BUFFER_SIZE` | `32` entries / `4096 B` (`4 KB`) | Sequential row stream, `cols_per_row = 64` |
| **PIM Workload** | `pim_work` / `pim_streaming` / `pim_duty_cycle` / `pim_scope` | `65,536` reqs/ch, `on`, `0.83`, `channel` | `2,097,152 B/ch` (`8 MiB` total/job) across `4` channels with periodic token release (`period = target_time_T / 0.83`), channel-wide §5.1 mode (`channel_in_pim_mode`, atomic `channel_switch_in_progress`), and unconstrained host execution when `pim_idle` |
| **Batch (`PAR-BS`)** | `batch_size` | `64` | True arrival-order `64`-entry FIFO batching over `readq` (`current_batch_id > 0` guarded) + non-batch `find_safe_no_prea_req` fallback protecting active batch ranks |
| **Static Balancer (`ST_BLC`)** | `N_limit` / `P_limit` | `64` / `64` | Symmetric `32 B` burst quotas (`1:1` vs `P = 64`), `64 B` `(type, line)` pairing in `turn_started_host_lines`, `actq`-aware drain-only `only_started`, `altq` fallback on `write_mode`, and per-channel turn-length counters + 6-bin histograms (`host_turn_len_hist`, `pim_turn_len_hist`) |
| **Adaptive Balancer (`AT_BLC`)** | `N_limit` (`N_min..N_max`) | `64` (init), `16..128`, `P_limit = 64` | ComPASS §5.4 Eq. (1)-(2): `current_rate = pim_job_work_issued / elapsed_in_job` (`W_cur` issued requests), `expected_rate = total_pim_work / (0.90*T)`, fixed `blc_step = 8`, `blc_lambda = 0.01` (`d × λ` validated), `ref_interval = 12,480`, `host_util > 0.50` gate, `last_epoch_delta = 0.0` reset at every job release, isolated from `eblc_*` lending |
| **Elastic Balancer (`E-BLC`)** | `eblc_lending`, `eblc_blp`, `eblc_qos`, `eblc_prea_look` | All default `off` (gated by `--include-eblc`) | Unified BLC core with single `compute_host_turn_quota()` entry point (`compute_pim_turn_quota()` for `eblc_qos`); verified **bit-for-bit identical to `AT-BLC`** when all flags are `off` (`[PARITY-PASS]`). `eblc_lending`, `eblc_blp`, `eblc_qos` ([`eblc_qos_control_design_and_results.md`](./eblc_qos_control_design_and_results.md)), and `eblc_prea_look` ([`eblc_prea_lookahead_design_and_results.md`](./eblc_prea_lookahead_design_and_results.md)) are implemented and evaluated. |
| **QoS SLA Target** | `pim_target_time` | **`2.15 × PIM-Only` = `1,505,219` ticks** (`0.4704 ms`) at `3:4` (`1,503,697` at `1:1`) | Dynamically scaled from **`PIM-Only` reference (`700,102` ticks at `3:4`; `699,394` at `1:1` sensitivity)**; `2.15×` (`GPT-3 6.7B`-like tight regime where `ST-BLC` fails) vs. `3.0×` (`GPT-3 XL`-like lighter regime where `ST-BLC` passes) |

> *(All 5 ComPASS baseline configurations — `Baseline`, `FR-FCFS`, `Batch`, `ST-BLC`, and `AT-BLC` — run by default in `evaluate_policies.py`, while optional `E-BLC` runs are enabled via `--include-eblc`. For the correction log see [`docs/modelling_bug_fixes_and_reasons.md`](./modelling_bug_fixes_and_reasons.md); for consolidated modeling design decisions see [`docs/modeling_design_decisions.md`](./modeling_design_decisions.md).)*

---

## 7. Evaluation Metrics & Formulas

Implemented identically in [`evaluate_policies.py`](../ramulator/evaluate_policies.py), [`parameter_sweep.py`](../ramulator/parameter_sweep.py), and [`experiment/run_experiment.py`](../experiment/run_experiment.py):

- **Host Performance, Fairness & Row-Activity Accounting:**
  - `Host_IPC`: sum of checkpointed per-core IPCs ($\sum_c \text{record\_insts\_core}_c / \text{record\_cycs\_core}_c$) at each core's `2M`-instruction checkpoint (`per_core_time_to_limit.csv` exports per-core cycles `Time_To_Limit_CPU_Cycles`)
  - `Host_Slowdown_Pct`: $(1 - \text{IPC}_{\text{coexec}} / \text{IPC}_{\text{baseline}}) \times 100$ (whole-run)
  - `Weighted_Speedup` / `Harmonic_Speedup` / `Worst_Core_Slowdown_Pct`: arithmetic mean, harmonic mean ($\frac{N}{\sum_c \text{IPC}_{\text{base},c}/\text{IPC}_c}$), and max slowdown across all 16 cores
  - `ACTs_Per_Host_Line` (`ACT / HostLines_64B`), `Wasted_ACTs_Per_Switch` (`max(0, ACT - ACT_per_line_base * HostLines) / Mode_PREAs`), & `Host_Burst_Hit_Rate_Pct` (`(read_row_hits + write_row_hits) / total_host_accesses`, guaranteed non-negative; negative-prone `Host_Line_Hit_Rate_Pct` removed)
- **QoS, Turn-Length & Command Accounting:**
  - `QoS_At_Risk_Epochs` / `QoS_Blocked_Lends` / `QoS_Blocked_BLP_Cycles` / `QoS_PIM_Boosted_Turns`: Section 4.2 (`eblc_qos`) telemetry exported alongside `_N_timeline_ch*.csv` (`qos_rate,qos_slack_ratio,qos_tier,qos_at_risk`) in [`eblc_qos_control_design_and_results.md`](./eblc_qos_control_design_and_results.md).
  - `PIM_Start_Ticks`: $\min_{ch} (\text{pim\_start\_ticks}_{ch})$ (identical across policies via warmup `FR-FCFS` isolation)
  - `PIM_Steady_Ticks` (`SteadyMn`) & `Steady_Over_Target` (`Stdy/Tgt`, `j >= 1` mean): primary QoS latency metric for steady-state streamed jobs (`MaxJob` / `Max/Tgt` also tracked), plus `Ch_PIM_Comp_StdDev_Ticks` (Fig. 9-style cross-channel steady completion std dev)
  - `Mean_Host_Turn_Bursts` (`MeanH_T`), `Mean_PIM_Turn_Reqs` (`MeanP_T`), and 6-bin histograms (`host_turn_len_hist`, `pim_turn_len_hist`)
  - `PerJob_Extra_Cyc`: $(\text{dram\_cycles}_{\text{coexec}} - \text{dram\_cycles}_{\text{baseline}}) / \text{Jobs}$, kept strictly in DRAM ticks (`0.3125 ns`) to compare directly against `PIM_Only_Ticks`
  - `PIM_Exec_Lat_ns`: $(\sum_{ch} \text{pim\_exec\_latency\_sum}_{ch} / \sum_{ch} \text{pim\_read\_lat\_count}_{ch}) \times t_{CK,\text{sim}}$ (DRAM execution latency excluding shared/dedicated queue wait; used in headline tables instead of queue-inflated `PIM_Lat_ns`)
- **Clock-Consistent Bandwidth & Latency:** (`freq_ghz = 1.0 / tCK_sim = 3.20 GHz`)
  - `PIM_BW_GBps` (whole-run): $(\sum_{ch} \text{pim\_transaction\_bytes}_{ch} / \text{dram\_cycles}) \times \text{freq\_ghz}$
  - `Active_PIM_BW_GBps`: $(\min(\sum_{ch}\text{pim\_transaction\_bytes}_{ch}, \text{pim\_work}\times 32\times N_{ch}) / \text{PIM\_Steady\_Ticks}) \times \text{freq\_ghz}$ (falls back to `PIM_Completion` if single-job)
  - `Host_BW_GBps` / `Win_Host_BW_GBps`: whole-run host BW and active steady-state (`j >= 1`) host BW over `pim_steady_win_dram_cycles`
  - `Host_Lat_ns`: $(\sum_{ch} \text{read\_latency\_sum}_{ch} / \sum_{ch} \text{host\_read\_lat\_count}_{ch}) \times t_{CK,\text{sim}}$
  - `PIM_Lat_ns`: $(\sum_{ch} \text{pim\_latency\_sum}_{ch} / \sum_{ch} \text{pim\_read\_lat\_count}_{ch}) \times t_{CK,\text{sim}}$

---

## 8. Benchmark Workloads

- **SPEC CPU2006 (`--suite spec2006`):** `16` single-mix traces in `ramulator/cputraces/16core_traces/` (`core0_mcf` through `core15_xalancbmk`).
- **SPEC CPU2026 (`--suite spec2026`):** `26` traces in `ramulator/cputraces/spec2026_traces/` (`706.stockfish_r` through `782.lbm_r`), automatically partitioned into `2` balanced `16`-core mixes (`Mix 0` and `Mix 1`) and averaged across mixes.
