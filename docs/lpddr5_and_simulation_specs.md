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
| **Existing Ramulator `LPDDR5-6400` (`8Gb`) Preset + JEDEC 8Gb `tRFCab`/`tREFI`** | Core row/CAS timings (`nCL` through `nFAW`) and 8Gb baseline config | Preserved for active default `LPDDR5_8Gb_x16` (starting with `8Gb` per TA guidance). |

---

## 2. Host Processor, Trace Limits & Address Mapping

Configured via [`src/Processor.h`](../ramulator/src/Processor.h#L38-L98), [`src/Memory.h`](../ramulator/src/Memory.h#L158-L178), and [`configs/LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg):

| Parameter | Value | Notes |
| :--- | :--- | :--- |
| **CPU Cores** | `16` OOO cores | Multi-core trace mixes (`Core` + `Window`) |
| **Core Pipeline** | Issue/Retire width (`ipc`) = `4`, ROB (`depth`) = `128` | Defined in `Window` (`Processor.h`) |
| **On-Chip Caches (`cache`)** | `no` (filtered memory traces) | L1 (`32 KB`, `8`-way, `16` MSHRs) / L2 (`256 KB`, `8`-way, `16` MSHRs) bypassed |
| **Virtual-to-Physical (`translation`)** | `None` | Trace physical/mapped addresses used directly |
| **Warmup Limit (`warmup_insts`)** | `200,000` instructions | Stats & QoS timers start after warmup completes (`Stats::reset_stats()`) |
| **Simulation Limit (`expected_limit_insts`)** | `2,000,000` instructions | `early_exit = on` (`1,000,000` in [`parameter_sweep.py`](../ramulator/parameter_sweep.py#L64-L66)) |
| **Address Mapping (`Memory::Type`)** | `RoBaRaCoCh` | Row-Bank-Rank-Column-Channel |
| **Fixed Line Burst Mapping (`addr_map_fix`)** | `on` (`host_line_bursts = 2`) | Splits each `64 B` host cache line into two `32 B` BL16 bursts mapped to the same channel/row (`Memory.h`) |

---

## 3. Unified Clock Domain Model (`#4`)

Defined in [`src/Main.cpp`](../ramulator/src/Main.cpp#L123-L152), [`src/LPDDR5.h`](../ramulator/src/LPDDR5.h#L180-L196), and [`evaluate_policies.py`](../ramulator/evaluate_policies.py#L32-L90):

| Parameter | Value | Derivation / Notes |
| :--- | :--- | :--- |
| **Speed Grade (`speed`)** | `LPDDR5_6400` | `6400 Mb/s` per pin |
| **Physical Clocks (Rayson Datasheet)** | `CK = 800 MHz` (`1.25 ns`), `WCK = 3200 MHz` (`0.3125 ns`) | `WCK:CK = 4:1` dual-clock DDR data transfer (`16n` prefetch / BL16) |
| **Simulator DRAM Tick (`tCK_sim`)** | **`0.3125 ns`** (`3200.0 MHz` effective) | Matches WCK half-rate tick (`1 dram_cycle = 0.3125 ns`); `BL16 = 8 ticks = 2.5 ns` |
| **CPU / DRAM Tick Ratio (`cpu_tick : mem_tick`)** | **`1 : 1`** | `Main.cpp`: CPU steps `cpu_tick` times per `mem_tick` DRAM steps |
| **Effective CPU Clock (`cpu_freq_ghz`)** | **`3.20 GHz`** | `(1.0 / tCK_sim) * (cpu_tick / mem_tick)` when `1:1` (future `3:1` or `4:1` supported cleanly) |
| **Metric Time-Domain Rule** | IPC uses `cpu_cycles`; BW, latency (ns), and QoS ticks use `dram_cycles` and `tCK_sim` | Read/PIM request latencies in `Controller.h` (`req.depart - req.arrive`) are stamped in `Controller::clk` (DRAM ticks). |

---

## 4. LPDDR5-6400 Memory Organization & Peak Bandwidth

Defined in [`src/LPDDR5.h`](../ramulator/src/LPDDR5.h#L140-L177) and [`configs/LPDDR5-PIM.cfg`](../ramulator/configs/LPDDR5-PIM.cfg#L6-L10):

| Parameter | Default (`LPDDR5_8Gb_x16`) | Added Datasheet Org (`LPDDR5_12Gb_x16`) |
| :--- | :--- | :--- |
| **Channels (`channels`)** | `4` | Configurable (tested with `4`) |
| **Ranks per Channel (`ranks`)** | `2` | Configurable (tested with `2`) |
| **Banks per Rank** | `16` (`4` Bank Groups $\times$ `4` Banks in BG mode) | `16` (`4` BG $\times$ `4` Banks / `16B` mode) |
| **Rows per Bank** | `65,536` (`1 << 16`, legacy entry) | **`49,152`** (`3 << 14`, Micron Table 3 & Rayson Sec. 3.3) |
| **Raw Columns per Row** | `1,024` (`1 << 10`, `64` BL16 bursts) | `1,024` (`1 << 10`, `64` BL16 bursts) |
| **Row / Page Size** | `2,048 B` (`2 KB`: `64` bursts $\times$ `32 B`) | `2,048 B` (`2 KB`: `64` bursts $\times$ `32 B`) |
| **Channel Width (`channel_width`)** | `16 bits` (`x16`, `2 B`) | `16 bits` (`x16`, `2 B`) |
| **Prefetch / Burst Length (`prefetch_size`)** | `16` (`16n` BL16 -> `32 B` access granularity) | `16` (`16n` BL16 -> `32 B` access granularity) |
| **Per-Die `OrgEntry.size`** | `1024` (`8 Gb`) | `1536` (`12 Gb`) |
| **Simulated `dram_capacity` (4 Ch x 2 Ranks)** | `17,179,869,184 B` (with `1<<16` rows) | `12,884,901,888 B` (`12 GiB` / 8 dies of `12Gb`) |
| **Peak Bandwidth / Channel** | **`12.8 GB/s`** (`6400e6 * 16 / 8`) | **`12.8 GB/s`** |
| **Peak System Bandwidth (`maximum_bandwidth`)** | **`51.2 GB/s`** (`4` channels $\times$ `12.8 GB/s`) | **`51.2 GB/s`** |

> **Active Default:** `LPDDR5-PIM.cfg` sets `org = LPDDR5_8Gb_x16` as the active default per TA instructions (*"start with the 8Gb first"*). Switching `org = LPDDR5_12Gb_x16` selects the Micron/Rayson 12Gb die geometry and refresh parameters automatically.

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

---

## 6. Controller Queues, PIM Stream & Scheduling Parameters

Defined in [`src/Controller.h`](../ramulator/src/Controller.h#L123-L274) and [`src/Controller.h`](../ramulator/src/Controller.h#L575-L632):

| Component | Parameter | Value | Description |
| :--- | :--- | :--- | :--- |
| **Host Queues** | `readq.max` / `writeq.max` | `64` / `64` | Shared queue for host reads/writes (and PIM under `FR-FCFS` / `BATCH`) |
| **Dedicated PIM Queue** | `pim_q.max` | `2` | Dedicated PIM request queue used by `ST_BLC`, `AT_BLC`, `E_BLC` |
| **PIM Macro Buffer** | `MACRO_BUFFER_SIZE` / `DATA_BUFFER_SIZE` | `32` entries / `4096 B` (`4 KB`) | Sequential row stream, `cols_per_row = 64` |
| **PIM Workload** | `pim_work` | `65,536` reqs/channel | `65,536 * 32 B = 2,097,152 B/ch` (`8,388,608 B` = `8 MiB` across `4` channels); BG-interleaved across `4` bank groups $\times$ `4` banks |
| **Batch (`PAR-BS`)** | `batch_size` | `64` | Shared-queue batching |
| **Static Balancer (`ST_BLC`)** | `N_limit` / `P_limit` | `64` / `64` | Fixed host/PIM turn quotas (`aborts PIM turn` on conflict, empty, or `P_limit`) |
| **Adaptive / Elastic (`AT_BLC`, `E_BLC`)** | `N_limit` (`N_min..N_max`) | `64` (`16..128`), `P_limit = 64` | `ref_interval = 12,480`, `blc_lambda = 0.01`, dynamic step clamped to `[4, 32]`, 50% host-slot rule, `effective_target_T = 0.90..0.95 * T` |
| **`E_BLC` Additions** | BLP Interleaving + Quota Lending | Per-cycle during `tb_pim_turn` | Schedules ready `host_hit` on `pim_bg != host_bg && !pim_hit` without breaking PIM turn; lends slot + increments `eblc_elastic_quota` on `!pim_hit && host_hit` |
| **QoS SLA Target (`#3`)** | `pim_target_time` | **`900,000` ticks** (`0.2812 ms`) | ~`1.69x` of **`PIM-Only` reference (`533,123` ticks = `0.1666 ms`)** |

---

## 7. Evaluation Metrics & Formulas (`#3` & `#4`)

Implemented identically in [`evaluate_policies.py`](../ramulator/evaluate_policies.py), [`parameter_sweep.py`](../ramulator/parameter_sweep.py), and [`experiment/run_experiment.py`](../experiment/run_experiment.py):

- **Host Performance & Fairness:**
  - `Host_IPC`: $\sum_c \text{cpu\_instructions\_core}_c / \text{cpu\_cycles}$
  - `Host_Slowdown_Pct`: $(1 - \text{IPC}_{\text{coexec}} / \text{IPC}_{\text{baseline}}) \times 100$
  - `Weighted_Speedup`: $\frac{1}{N_{\text{cores}}} \sum_c (\text{IPC}_c / \text{IPC}_{c,\text{baseline}})$
- **QoS Metrics (`#3`):**
  - `PIM_Start_Ticks`: $\min_{ch > 0} (\text{pim\_start\_ticks}_{ch})$ (DRAM clock tick of first post-warmup PIM request)
  - `PIM_Completion`: $\max_{ch} (\text{pim\_done\_ticks}_{ch})$ (elapsed DRAM ticks from `pim_t0` to channel completion)
  - `PIM_Target_Ticks`: configured `pim_target_time` (`900,000` ticks default)
  - `Completion_Over_Target`: $\text{PIM\_Completion} / \text{PIM\_Target\_Ticks}$ ($\le 1.0$ meets deadline)
  - `Deadline_Miss`: `True` if any channel fails to complete (`pim_completed != 1`) or `PIM_Completion > pim_target_time`
  - `PIM_Slowdown`: $\text{PIM\_Completion} / \text{PIM\_Only\_Ticks}$ (measured against `pim_only = on` run)
- **Clock-Consistent Bandwidth & Latency (`#4`):** (`freq_ghz = 1.0 / tCK_sim = 3.20 GHz`)
  - `PIM_BW_GBps` (whole-run): $(\sum_{ch} \text{pim\_transaction\_bytes}_{ch} / \text{dram\_cycles}) \times \text{freq\_ghz}$
  - `Active_PIM_BW_GBps` (active PIM window): $(\sum_{ch} \text{pim\_transaction\_bytes}_{ch} / \text{PIM\_Completion}) \times \text{freq\_ghz}$
  - `Host_BW_GBps`: $(\sum_{ch} (\text{read\_transaction\_bytes}_{ch} + \text{write\_transaction\_bytes}_{ch}) / \text{dram\_cycles}) \times \text{freq\_ghz}$
  - `Host_Lat_ns`: $(\sum_{ch} \text{read\_latency\_sum}_{ch} / \sum_{ch} \text{host\_read\_lat\_count}_{ch}) \times t_{CK,\text{sim}}$
  - `PIM_Lat_ns`: $(\sum_{ch} \text{pim\_latency\_sum}_{ch} / \sum_{ch} \text{pim\_read\_lat\_count}_{ch}) \times t_{CK,\text{sim}}$

---

## 8. Benchmark Workloads

- **SPEC CPU2006 (`--suite spec2006`):** `16` single-mix traces in `ramulator/cputraces/16core_traces/` (`core0_mcf` through `core15_xalancbmk`).
- **SPEC CPU2026 (`--suite spec2026`):** `26` traces in `ramulator/cputraces/spec2026_traces/` (`706.stockfish_r` through `782.lbm_r`), automatically partitioned into `2` balanced `16`-core mixes (`Mix 0` and `Mix 1`) and averaged across mixes.
