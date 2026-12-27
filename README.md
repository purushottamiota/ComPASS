# ComPASS: Processor-PIM Collaboration Protocol Architecture and Scheduling Solution

> **Implementation Artifact for:**  
> *"ComPASS: A Compatible PIM Protocol Architecture and Scheduling Solution for Processor-PIM Collaboration"* (MICRO 2025).

This repository contains the end-to-end implementation, architectural extensions, experimental validation, and evaluation suite for the **ComPASS** architecture across two cycle-level simulators:
1. **Samsung PIMSimulator**: Cycle-level PIM architecture modeling multi-bank `PIM-ACT` simultaneous activation, 35-optype ISA encoding (Table 1), PREA-aware scheduling (§5.1), $352\text{ ns}$ mode-switch overhead elimination, and Architecture-Aware Optimization (AAO) timing sensitivity calibration (`aao_sensitivity.py`).
2. **Ramulator**: Cycle-accurate memory simulator configured with 16 out-of-order CPU cores running **SPEC CPU2006** and **SPEC CPU2026** workloads co-executing with periodic PIM micro-request streams (`pim_duty_cycle = 0.83`) over 4-channel / 2-rank **LPDDR5-6400** DRAM (`LPDDR5_8Gb_x16` default = `8 GiB` + Micron/Rayson `LPDDR5_12Gb_x16`), featuring `FR-FCFS` and `Batch (PAR-BS)` over a `64`-entry shared queue (`<= 50%` PIM cap), strict turn `ST-BLC` / `AT-BLC` (fixed `0.90T`, `d = 8`, `lambda = 0.01`), and **E-BLC (`warm_off_gb02`, `P <= 256`)**, with multi-seed (`--random-seed {0,1,2}`) 4 KB random page translation, corrected address mapping (`addr_map_fix`, `64 B` split bursts), uniform ComPASS §4.1/§5.1 `PIM-ACT` + `Command::PREA` accounting, auto `6M`-instruction loose-target (`>= 2.0x`) windows (`2M` on `1.25x–1.75x`) ensuring `>= 10` PIM jobs, and unified `0.3125 ns` WCK clock accounting (`PIM-Only = 709,928` ticks at `2.40 GHz` / `3:4`).
3. **Overleaf Paper Package (`overleaf_pkg/` & `eblc_overleaf_project.zip`)**: Compilable IEEEtran manuscript presenting E-BLC's 3 orthogonal mechanisms (`Rank-Scoped BLP` with `protect_actq_banks`, `PREA`-Lookahead, and fixed-point `Q0.16`/`Q4.12` slack-aware QoS with elastic `P ∈ {64,128,256}`) at **`278 bits/ch` (`139 B` across 4 channels)** incremental RTL state, evaluated across 3 random seeds in `ramulator/results/aggregated_3seed_gb02_nolend/`.


---

## Architecture Overview

```
                                      +--------------------------------------------+
                                      |            16 Out-of-Order CPU Cores       |
                                      |     (SPEC CPU2006 & SPEC CPU2026 Mixes)    |
                                      +---------------------+----------------------+
                                                            |
                                                 Host Read / Write Queues (max 64)
                                                            |
+------------------------------------+                      v
|       PIM Request Generator        |             +------------------+
| - 32-entry Macro Buffer            |             | Memory Scheduler |
| - 4 KB Channel Data Buffer         |             |  1. FR-FCFS      |
| - Dedicated 2-entry PIM Queue      +------------>|  2. Batch/PAR-BS |
|   (Shared for FR-FCFS / Batch)     |             |  3. ST-BLC/AT-BLC|
+------------------------------------+             |  4. E-BLC        |
                                                   +--------+---------+
                                                            |
                                   +------------------------v------------------------+
                                   |     4-Channel LPDDR5-6400 PHY (8Gb / 12Gb)      |
                                   | (tCK=0.3125ns, BL16, 2 Ranks, 16 Banks, 2KB Row)|
                                   +------------------------+------------------------+
                                                            |
                                    +-----------------------v-----------------------+
                                    |        PIM-Enabled DRAM Architecture          |
                                    |  - PIM-ACT Command with 6-bit Optype Field    |
                                    |  - 35 Optypes & Per-Optype AAO Bitline Bypass |
                                    |  - Overlapped PREA Conflict Latency Hiding    |
                                    |  - Bank-Level Parallelism (BLP) Interleaving  |
                                    +-----------------------------------------------+
```

---

## Key Features & Reproduction Achievements

### 1. Samsung PIMSimulator (`PIM-ACT`, AAO & HBM2-PIM Kernel Reproduction)
- **`PIM-ACT` Protocol & Full 35-Optype ISA Encoding (Table 1)**:
  - Extends standard DRAM command encoding to trigger simultaneous multi-bank activation paired with PIM arithmetic.
  - Implements all 35 optypes: `MUL` (0–7), `ADD` (8–15), `MAD` (16–23), `MAC` (24–25), `ReLU` (26–29), and `MOV` (32–36).
  - Explicit `NO_OPTYPE = 0xFF` sentinel prevents optype 0 (`OP_MUL_GRF_A_BANK`) from being misclassified as uninitialized.
- **DRAM Timing Constraints & Latency Modeling**:
  - Calibrated $t_{RAS}$ and $t_{RC}$ to standard DRAM bank cycle constraints, eliminating extraneous latency penalties.
  - Enforced $t_{RCDWR}$ for PIM write commands and $t_{RCDRD}$ for read commands in `PimActTiming.h`.
  - Routed active optype from `pimRank` during precharge to enable AAO $t_{RP}$ precharge halving.
  - Gated mode-switch tracing (`PIM_TRACE_MODE_SWITCH`) and parameterized AAO scaling factors (`AAO_TRCD`, `AAO_TRAS`, `AAO_TRC`, `AAO_TRP`).
- **PREA-Aware Scheduling Policy (§5.1)**:
  - Inspects cross-bank command queues before precharging to keep open rows across the rank for pending row-hit requests.
  - Slashes redundant `#PIM_ACT` activations by **80.5% (GEMV)**, **49.0% (ADD)**, **49.5% (MUL)**, and **49.6% (ReLU)** compared to naive per-bank precharging.
- **Mode-Switch Overhead Verified ($351\text{--}352\text{ ns}$)**:
  - Measured baseline transition across all six phases (`parkIn`, `SB->HAB`, `HAB->HAB_PIM`, compute, `HAB_PIM->HAB`, `HAB->SB`, `parkOut`) takes **$351\text{--}352\text{ ns}$**, perfectly matching the paper's reported *"about 350 ns"*.
  - PIM-ACT eliminates 100% of these mode-switch transactions.
- **Measurement Scope & Speedup Reproduction**:
  - **GEMV ($4096 \times 4096$)**: Evaluated over the PIM compute region ($13,483$ cycles / $13.5\,\mu\text{s}$), **GEMV ($AAO=0$) achieves $+3.25\%$ speedup (vs $+2.54\%$ paper target)**, matching within **0.71 percentage points** (theoretical gain from eliminating one 351-cycle switch predicts $+2.67\%$, within **0.13 pp**). Re-anchored to the PIM-ACT start cycle ($13,440 \rightarrow 13,059$ cycles), region gain is **$+2.92\%$** (within **0.38 pp** of the paper target). Whole-run speedup is $+0.62\%$ ($AAO=0$) / $+1.28\%$ ($AAO=1$) due to host preload timer dilution ($76.5\%$ of total runtime).
  - **ADD ($1\text{M}$)**: Region gain $+7.16\%$ (re-anchored $+5.96\%$; whole-run $+1.67\%$).
  - **MUL ($2\text{M}$)**: Region gain $+2.36\%$ (re-anchored $+1.82\%$; whole-run $+0.45\%$).
  - **ReLU ($4\text{M}$)**: Region slowdown $-2.75\%$ (re-anchored $-3.17\%$; whole-run $-2.63\%$). **$63\%$ of the whole-run slowdown ($428$ cycles)** is located in host readback, where empirical command tracing (`[PHASE-CMDS]`) shows $+896$ ACT and $+896$ PRE vs naive ($14$ extra row cycles per channel), consistent with extra row cycles of about $t_{RP} + t_{RCD}$ each ($428 / 14 \approx 30.6$ cycles), with the `#PMPRE` counter confirming exactly 1 mode-clearing precharge per channel.
- **Golden Reference & Baseline Invariance**:
  - 100% bitwise FP16 agreement (`[A3-OK]`, 0 mismatches across both `AAO=0` and `AAO=1`) across all paper kernels.
  - Baseline cycle counts strictly preserved (GEMV: 57,923, ADD: 9,626, MUL: 19,280, ReLU: 25,131).
- **AAO Calibration & Sensitivity**:
  - `PIMSimulator/aao_sensitivity.py` separates standard HBM2 timings, empirical mode-switch/region counts, and assumed AAO factors (`0.5 / 0.6 / 0.6 / 0.5`).
  - `[AAO-HIST]` shows `2,048` register-transfer (`optype=32`) triggers in GEMV and `0` in elementwise ADD/MUL/ReLU; uniform AAO scaling ($\alpha \in [1.0, 0.0]$) spans **`+3.19%` to `+11.75%`** on GEMV region speedup, bracketing the paper's `+9.65%` claim (see [docs/aao_calibration_and_sensitivity.md](docs/aao_calibration_and_sensitivity.md)).

---

### 2. Ramulator (`LPDDR5-6400`, Modeling Corrections, Queues, PREA & Policies)
- **JEDEC & Datasheet `LPDDR5-6400` Model**: 4 channels, 2 ranks, 16 banks/rank (4 bank groups $\times$ 4 banks), 2 KB row size (`64` BL16 bursts $\times$ `32 B`). Active default is `LPDDR5_8Gb_x16` (`1024 MB`/die, `32,768` rows = `8.00 GiB` total), with `LPDDR5_12Gb_x16` (`1536 MB`/die, `49,152` rows, `tRFCab=280 ns`, `tRFCpb=140 ns`, `tXSR=287.5 ns`) and `nPBR2PBR=288` (`90 ns`), `nPBR2ACT=24` (`7.5 ns`) calibrated from Micron Y4BM and Rayson datasheets (see [docs/lpddr5_and_simulation_specs.md](docs/lpddr5_and_simulation_specs.md)).
- **Unified Clock-Domain Model**: Enforces `tCK_sim = 0.3125 ns` (`WCK = 3200 MHz` / `CK = 800 MHz`, `3:4` CPU:DRAM $\rightarrow$ `2.40 GHz` primary; `1:1` $\rightarrow$ `3.20 GHz` secondary sensitivity), splits host read latency (`HostLat`) from PIM read latency (`PIMLat`), and computes whole-run `PIM BW` + `Active PIM BW` + `WinHostBW` strictly in DRAM time (`51.2 GB/s` peak).
- **Corrected Address Mapping**: Uses `RoBaRaCoCh` with `addr_map_fix = on` and `host_line_bursts = 2` (two `32 B` bursts per `64 B` cache line), verified balanced (`~25.0%` per channel across `Ch 0..3`).
- **PIM-RD/PIM-WR Types & Realistic Queueing**:
  - **FR-FCFS & Batch**: Host and PIM requests share `readq` (`64` entries, with `<= 50%` / `<= 32` PIM occupancy cap).
  - **ST-BLC, AT-BLC & E-BLC**: PIM requests route to dedicated 2-entry `pim_q`, with mode-switch `PREA` (`ModePRA`), PIM row-boundary `PREA` (`RowPRA`), and refresh `PREA` (`RefPRA`) tracked separately per channel.
- **ComPASS Baseline Protocol (§4.1/§5.1, §5.4)**: Enforces uniform channel-wide `PIM-ACT` (`+4`-tick `tRCD` decode penalty + row-boundary `Command::PREA`) across all baseline policies (`pim_scope = channel`), deterministic `translation = Random` (`--random-seed {0,1,2}`, `0` address overflows), `Core::receive` `coreid` isolation, ComPASS Table 2 symmetric `32 B` turn quotas (`N = 64 ∈ [16, 128]`, `P = 64`, `blc_step = 8`, `blc_lambda = 0.01`, fixed `0.90T`), periodic PIM release (`pim_duty_cycle = 0.83`), forced host-only `FR-FCFS` warmup isolation, and dynamic `pim_target_time = 2.15 × PIM-Only` (`1,526,345` ticks = `0.4770 ms` vs. `709,928`-tick `PIM-Only` at `2.40 GHz` / `3:4` under JESD209-5C timings).
- **E-BLC Architecture (`278 bits/ch`, `139 B` across 4 channels, zero FPUs)**: Integrates (1) rank-scoped non-`PREA` BLP with `protect_actq_banks` (`0 Useless_ACTs` across all evaluated sweeps), (2) `O(1)` `PREA`-Lookahead (`t_RAS` open-row host read drain + bounded Mode-`PREA` veto), and (3) fixed-point `Q0.16`/`Q4.12` slack-aware QoS (`gb02`: `0.02/0.05/0.06/0.08`, cold-start `warm=off`, elastic row-aligned `P ∈ {64,128,256}`) with `0` extra DRAM-die or pin state beyond ComPASS (see [docs/eblc_hardware_cost_and_overhead.md](docs/eblc_hardware_cost_and_overhead.md)).
- **Baseline Summary (see [docs/baseline_reproduction.md](docs/baseline_reproduction.md))**:
  - Deadlines are evaluated against the **fixed periodic arrival schedule** (`s0 + j * period`, counting expired unfinished tail jobs `*` as misses). Under **SPEC CPU2006 (`2.15x`, `2.40 GHz / 3:4`)**, `FR-FCFS (50%)` (`39.65%` slowdown, `1.355x` worst, `0.0%` QoS), `Batch (50%)` (`50.31%`, `1.250x`, `0.0%` QoS), and `ST-BLC` (`38.31%` lowest raw slowdown, `1.173x` worst, `0.0%` QoS) all miss every completed PIM job, whereas **`AT-BLC`** is the only baseline policy meeting **`100.0%` QoS** (`0.900x` steady, `0.910x` worst) at `40.93%` slowdown (`11,381.0` PREAs/job).
  - Under **SPEC CPU2026 (`2.15x`, `2.40 GHz / 3:4`, 2-mix avg)**, `FR-FCFS` (`16.08%` slowdown, `1.048x` worst, `75.0%` QoS, missing `mix0:sched[3,4]; mix1:sched[2]`), `Batch` (`19.93%`, `1.062x` worst, `83.3%` QoS, missing `mix0:sched[3,4]`), and `ST-BLC` (`13.58%` slowdown, `1.095x` worst, `30.0%` QoS, missing `mix0:sched[1,2,3,4,5]; mix1:sched[1,2]`) fail worst-job QoS; **`AT-BLC`** delivers the lowest slowdown (**`12.87%`** vs `13.58%` `ST-BLC`) with **`100.0%` QoS** (`0.906x` steady / `0.916x` worst, `0` misses). Tighter-target QoS sweeps (`1.75x`, `1.50x`, `1.25x`) are in `ramulator/results/spec2026/qos_target_sweep/`. (`E-BLC` hooks in `Controller.h` default all flags `off`, match `AT-BLC` bit-for-bit via `--eblc-parity-check`, and are gated behind `--include-eblc`.)

---

## Experimental Evaluation Results

### 1. Samsung PIMSimulator Phase & Speedup Matrix

Simulated on 64 PIM channels with 16 banks per rank (`system_hbm_64ch.ini`):

| Benchmark | Mode | Preload | PIM Region | Readback | Total Cycles | Region Gain | Whole-Run Gain |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **GEMV (4K×4K)** | Baseline | 44,283 | 13,483 | 157 | **57,923** | — | — |
| | PREA-Aware (AAO=0) | 44,326 | 13,059 | 182 | **57,567** | **+3.25%** | **+0.62%** |
| | PREA-Aware (AAO=1) | 44,326 | 12,681 | 182 | **57,189** | **+6.32%** | **+1.28%** |
| | Naive PREA (AAO=0) | 44,326 | 26,508 | 199 | **71,033** | −49.14% | −18.46% |
| **ADD (1M)** | Baseline | 4,242 | 3,308 | 2,076 | **9,626** | — | — |
| | PREA-Aware (AAO=0/1)| 4,279 | 3,087 | 2,102 | **9,468** | **+7.16%** | **+1.67%** |
| | Naive PREA (AAO=0/1)| 4,279 | 4,818 | 2,505 | **11,602** | −31.34% | −17.03% |
| **MUL (2M)** | Baseline | 8,482 | 6,286 | 4,512 | **19,280** | — | — |
| | PREA-Aware (AAO=0/1)| 8,515 | 6,141 | 4,538 | **19,194** | **+2.36%** | **+0.45%** |
| | Naive PREA (AAO=0/1)| 8,515 | 10,012 | 4,553 | **23,080** | −37.22% | −16.46% |
| **ReLU (4M)** | Baseline | 8,482 | 7,660 | 8,989 | **25,131** | — | — |
| | PREA-Aware (AAO=0/1)| 8,515 | 7,877 | 9,417 | **25,809** | **−2.75%** | **−2.63%** |
| | Naive PREA (AAO=0/1)| 8,515 | 13,357 | 9,031 | **30,903** | −42.65% | −18.68% |

#### Boundary Decomposition: Phase Overhead Breakdown

$$\text{Net Difference} = (\text{Switch Removed} - \text{Region Saved}) + \text{Preload Shift} + \text{Readback Shift}$$

| Kernel | Switch Removed | Region Saved | Region Overhead (Switch − Region Saved) | Preload Shift | Readback Shift | Total Net Difference | Net Whole-Run Saved |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **GEMV** | 351 | 424 | **−73** | +43 | +25 | **−5** | **+356** |
| **ADD**  | 352 | 221 | **131** | +37 | +26 | **194** | **+158** |
| **MUL**  | 351 | 145 | **206** | +33 | +26 | **265** | **+86** |
| **ReLU** | 351 | −217 (slowdown) | **568** | +33 | +428 | **1,029** | **−678** (slowdown) |

> **HBM2-PIM Kernel Reproduction Finding:**  
> Whole-run, Fig. 7 is not reproduced due to host preload timer dilution ($77\%$ of GEMV cycles). Measured over the PIM region, GEMV without AAO matches the paper within about 0.4–0.7 points ($+2.92\%\text{--}+3.25\%$ vs $+2.54\%$), consistent with one ~350 ns switch over a ~13.5 µs kernel. GEMV with AAO (+6.3% vs +9.65%), ADD, MUL and ReLU are not reproduced; their gaps are decomposed by phase above. Empirical phase-split command tracking locates the ReLU slowdown in the readback phase (+896 ACT / +896 PRE, about 14 per channel), consistent with extra row cycles of about tRP + tRCD each; the #PMPRE counter shows exactly 1 mode-clearing precharge per channel, ruling out repeated rank-wide precharges during readback. Remaining region gaps are quantified by the overhead decomposition.

---

### 2. Ramulator Policy Evaluation Results (`2.40 GHz / 3:4` Primary Baseline)

> Full breakdowns (`3.0x` target, `Low/Medium/High` intensity mixes, `50% vs 100%` shared queue, `d × λ` grid, and secondary `3.20 GHz / 1:1` sensitivity) are documented in [docs/baseline_reproduction.md](docs/baseline_reproduction.md).  
> **Timing & QoS Reference:** `LPDDR5_8Gb_x16 @ LPDDR5_6400` (JESD209-5C Table 339 WCK timings, `tCK_sim = 0.3125 ns`, primary `3:4` CPU:DRAM @ `2.40 GHz` CPU / `3200 MHz` WCK), `pim_work = 65,536/ch` (`262,144` total/job, `pim_duty_cycle = 0.83`), `PIM-Only = 709,928` ticks (`0.2219 ms`, `Active BW = 37.81 GB/s`), `Target = 1,526,345` ticks (`2.15 × PIM-Only`, `0.4770 ms`). `Stdy/Tgt` = steady-state (`j >= 1`) mean / Target; `ExecLat` = PIM execution latency excluding queue wait; `ACT/HLine` = Host ACTs per `64 B` line; `PREA/Job = (ModePRA + RowPRA)/Jobs`.

#### (A) SPEC CPU2006 Suite (`16` Traces in `ramulator/results/spec2006/target2.15/`)

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`QoS%`) | `PerJobXtra` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline (Host Standalone)** | `16.1233` | `0.00%` | `1.0000x` (`1.0000x`) | `30.40` (`—`) | `0.924` | `—` | `0` (`—`) | `—` | `—` | `0` |
| **FR-FCFS (`50%` SharedQ)** | `9.7309` | `39.65%` | `0.5351x` (`0.5215x`) | `14.91` (`14.29`) | `1.019` | `14.03` (`27.06ns`) | `113,974` (`14,839.1`) | `1,969,476` (`1.290x`) | `1.355x` (`0.0%`) | `978,368` |
| **Batch (`PAR-BS, 50%`)** | `8.0118` | `50.31%` | `0.4363x` (`0.4247x`) | `12.39` (`11.14`) | `1.002` | `15.71` (`25.92ns`) | `155,653` (`16,278.5`) | `1,755,105` (`1.150x`) | `1.250x` (`0.0%`) | `1,137,350` |
| **ST-BLC (`N=64, P=64`)** | **`9.9466`** | **`38.31%`** | **`0.5490x`** (**`0.5368x`**) | **`15.66`** (**`14.89`**) | `0.984` | `15.32` (`24.68ns`) | `93,983` (`11,752.8`) | `1,756,370` (`1.151x`) | `1.173x` (`0.0%`) | `930,593` |
| **AT-BLC (Adaptive)** | `9.5241` | `40.93%` | `0.5327x` (`0.5223x`) | `15.53` (`10.52`) | **`0.957`** | **`19.60`** (**`24.64ns`**) | **`89,745`** (**`11,381.0`**) | **`1,373,911`** (**`0.900x`**) | **`0.910x`** (**`100.0%`**) | **`923,895`** |

#### (B) SPEC CPU2026 Suite (`26` Rate Benchmarks, 2-Mix Avg in `ramulator/results/spec2026/target2.15/`)

Evaluated across **all 26 SPEC CPU2026 rate (`*_r`) benchmarks** (`intrate` + `fprate`, L3-filtered via Intel Pin 3.30) using 2 balanced 16-core mixes (`per_mix_summary.csv`, `per_benchmark_ipc.csv`):

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`QoS%`) | `PerJobXtra` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline (Host Standalone)** | `45.3503` | `0.00%` | `1.0000x` (`1.0000x`) | `37.34` (`—`) | `0.136` | `—` | `0` (`—`) | `—` | `—` | `0` |
| **FR-FCFS (`50%` SharedQ)** | `38.0702` | `16.08%` | `0.7803x` (`0.7333x`) | `16.34` (`10.18`) | `0.273` | `19.70` (`26.08ns`) | `87,728` (`15,420.8`) | `1,429,412` (`0.937x`) | `1.048x` (`75.0%`) | `1,068,213` |
| **Batch (`PAR-BS, 50%`)** | `36.3752` | `19.93%` | `0.7397x` (`0.6899x`) | `15.53` (`9.82`) | `0.259` | **`19.78`** (`25.45ns`) | `91,877` (`15,230.2`) | `1,426,820` (`0.935x`) | `1.062x` (`83.3%`) | `1,114,728` |
| **ST-BLC (`N=64, P=64`)** | `39.2032` | `13.58%` | `0.8136x` (`0.7792x`) | `18.73` (**`15.32`**) | `0.251` | `16.71` (`24.73ns`) | `58,902` (`11,669.2`) | `1,610,092` (`1.055x`) | `1.095x` (`30.0%`) | `990,334` |
| **AT-BLC (Adaptive)** | **`39.5019`** | **`12.87%`** | **`0.8197x`** (**`0.7847x`**) | **`18.82`** (`11.94`) | **`0.238`** | `19.44` (**`24.69ns`**) | **`56,650`** (**`11,397.6`**) | **`1,382,226`** (**`0.906x`**) | **`0.916x`** (**`100.0%`**) | **`986,333`** |

*(Note: Historical single-seed `2M` baseline tables above are preserved from [docs/baseline_reproduction.md](docs/baseline_reproduction.md). Below are the current 3-seed JESD209-5C 3-mechanism `E-BLC` headline results (`2M` on `1.25x–1.75x`, `6M` on `2.15x–3.00x` so every cell executes `>= 10` PIM jobs), aggregated across seeds `{0, 1, 2}` in [`ramulator/results/aggregated_3seed_gb02_nolend/headline_3seed_summary.md`](ramulator/results/aggregated_3seed_gb02_nolend/headline_3seed_summary.md). Legacy pre-JESD209-5C `700,102`-tick folders were archived under Git tag `archive-pre-jedec-studies`.)*

#### (D) 3-Seed Headline E-BLC Evaluation (`warm=off`, `gb02`, 3-mechanism no-lending, `P <= 256`, `mean ± std`)

| Suite | Target | Seeds (`n`) | AT-BLC IPC | E-BLC IPC | `ΔIPC%` | `WstCore (AT → EB)` | `Job QoS% (AT → EB)` | `Ch QoS% (EB)` | `Mode PREA` Cut |
|---|---:|:---:|---:|---:|---:|:---:|:---:|:---:|---:|
| **`SPEC2006`** | `1.25x` (`2M`) | `3` | `5.2973 ± 0.0432` | `5.2296 ± 0.0231` | `-1.28 ± 0.45%` | `80.5% → 74.2%` | `0.0% → 98.7 ± 2.2%` | `99.7 ± 0.6%` | `-76.2 ± 0.2%` |
| **`SPEC2006`** | `1.50x` (`2M`) | `3` | `6.9850 ± 0.0271` | `7.0110 ± 0.0536` | `+0.37 ± 0.63%` | `67.8% → 68.1%` | `100.0% → 100.0%` | `100.0%` | `-42.6 ± 0.1%` |
| **`SPEC2006`** | `1.75x` (`2M`) | `3` | `8.0331 ± 0.0575` | **`8.6828 ± 0.0114`** | **`+8.09 ± 0.74%`** | `61.6% → 58.2%` | `100.0% → 100.0%` | `100.0%` | `-38.7 ± 0.8%` |
| **`SPEC2006`** | `2.15x` (`6M`) | `3` | `11.0877 ± 0.0012` | **`12.3465 ± 0.0575`** | **`+11.35 ± 0.51%`** | `55.7% → 45.7%` | `100.0% → 100.0%` | `100.0%` | `-37.9 ± 0.5%` |
| **`SPEC2006`** | `3.00x` (`6M`) | `3` | `12.9878 ± 0.0342` | **`13.8453 ± 0.0246`** | **`+6.60 ± 0.16%`** | `45.3% → 35.3%` | `100.0% → 100.0%` | `100.0%` | `-41.6 ± 0.1%` |
| **`SPEC2026`** | `1.25x` (`2M`) | `3` | `34.9450 ± 0.0510` | `31.0864 ± 0.1029` | `-11.04 ± 0.31%` | `83.7% → 76.0%` | `0.0% → 98.0 ± 1.7%` | `99.5 ± 0.4%` | `-76.3 ± 0.2%` |
| **`SPEC2026`** | `1.50x` (`2M`) | `3` | `35.8601 ± 0.0427` | **`37.4035 ± 0.1457`** | **`+4.30 ± 0.53%`** | `69.9% → 69.5%` | `93.9 ± 2.6% → 100.0%` | `100.0%` | `-35.9 ± 0.3%` |
| **`SPEC2026`** | `1.75x` (`2M`) | `3` | `38.1657 ± 0.0427` | **`39.8819 ± 0.0287`** | **`+4.50 ± 0.07%`** | `63.4% → 60.5%` | `100.0% → 100.0%` | `100.0%` | `-37.9 ± 1.4%` |
| **`SPEC2026`** | `2.15x` (`6M`) | `3` | `40.1634 ± 0.0308` | **`41.0776 ± 0.0212`** | **`+2.28 ± 0.05%`** | `52.3% → 48.2%` | `100.0% → 100.0%` | `100.0%` | `-37.5 ± 0.5%` |
| **`SPEC2026`** | `3.00x` (`6M`) | `3` | `41.9093 ± 0.0226` | **`42.7592 ± 0.0042`** | **`+2.03 ± 0.06%`** | `39.0% → 34.7%` | `100.0% → 100.0%` | `100.0%` | `-39.1 ± 0.3%` |

*(Arithmetic-mean host IPC gain across the 8 moderate-to-loose regimes `1.50x–3.00x`: **`+4.94%`** over AT-BLC (`+4.07%` over AT-BLC at `0.98T`), with `100.0%` Job & Channel QoS on all `24/24` cells and `0 Useless_ACTs` across all evaluated sweeps; global worst-case `Wrst/T <= 0.9939x` across `1.50x–3.00x` and `<= 1.0042x` at `1.25x`.)*

#### (C) Target-Multiplier QoS Sweep (`SPEC CPU2006` & `SPEC CPU2026`, `2.40 GHz / 3:4`, `PIM-Only = 709,928` ticks)

| Suite / Target (`Multiplier`) | Target (`ticks`) | Eff. PIM Duty | `FR-FCFS` QoS / SD | `Batch` QoS / SD | `ST-BLC` QoS / SD | `AT-BLC` QoS / SD (`Wrst/Tgt`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`SPEC2006 3.00x`** | `2,129,784` | `27.7%` | `60.00%` / `33.78%` | `100.00%` / `41.52%` | **`100.00%`** / **`31.37%`** | **`100.00%`** / `32.10%` (`0.914x`) |
| **`SPEC2006 2.15x`** *(Nominal)* | `1,526,345` | `38.6%` | `0.00%` / `39.65%` | `0.00%` / `50.31%` | `0.00%` / `38.31%` | **`100.00%`** / **`40.93%`** (`0.910x`) |
| **`SPEC2006 1.75x`** | `1,242,374` | `47.4%` | `0.00%` (`1*`) / `40.66%` | `0.00%` (`1*`) / `53.10%` | `0.00%` (`2*`) / `40.12%` | **`100.00%`** / **`49.77%`** (`0.910x`) |
| **`SPEC2006 1.50x`** | `1,064,892` | `55.3%` | `0.00%` (`3*`) / `40.66%` | `0.00%` (`4*`) / `53.10%` | `0.00%` (`4*`) / `40.12%` | **`100.00%`** / **`56.68%`** (`0.994x`) |
| **`SPEC2006 1.25x`** *(Infeasible @ `P=64, N_min=16`)* | `887,410` | `66.4%` | `0.00%` (`6*`) / `40.66%` | `0.00%` (`7*`) / `53.10%` | `0.00%` (`6*`) / `40.12%` | `0.00%` (`1.198x`) / `67.35%` |
| **`SPEC2026 3.00x`** | `2,129,784` | `27.7%` | `100.00%` / `15.33%` | `100.00%` / `18.82%` | `100.00%` / `13.12%` | **`100.00%`** / **`12.43%`** (`0.910x`) |
| **`SPEC2026 2.15x`** *(Nominal)* | `1,526,345` | `38.6%` | `75.00%` / `16.08%` | `83.33%` / `19.93%` | `30.00%` / `13.58%` | **`100.00%`** / **`12.87%`** (`0.916x`) |
| **`SPEC2026 1.75x`** | `1,242,374` | `47.4%` | `15.79%` (`Ch=18.42%`) / `17.70%` | `15.00%` (`Ch=18.75%`) / `21.88%` | `6.67%` (`Ch=6.67%`, `1*`) / `14.68%` | **`100.00%`** (`Ch=100.00%`) / `15.95%` (`0.919x`) |
| **`SPEC2026 1.50x`** | `1,064,892` | `55.3%` | `0.00%` (`Ch=0.96%`, `1*`) / `18.57%` | `0.00%` (`Ch=0.00%`, `2*`) / `22.91%` | `0.00%` (`Ch=0.00%`, `3*`) / `15.65%` | `95.45%` (`Ch=96.59%`, `mix1:j5`) / `21.22%` (`1.013x`) |
| **`SPEC2026 1.25x`** *(Infeasible @ `P=64, N_min=16`)* | `887,410` | `66.4%` | `0.00%` (`6.74x`, `6*`) / `18.74%` | `0.00%` (`6.64x`, `7*`) / `23.29%` | `0.00%` (`6.12x`, `8*`) / `16.04%` | `0.00%` (`1*`) / `23.21%` (`1.268x`, `N_min=16`) |

- **Iso-QoS & Per-Core Fairness (`SPEC CPU2006`, `2.15x`):** Comparing strictly across policies achieving `100.0%` QoS, **`AT-BLC`** delivers `40.93%` host slowdown (`10.52 GB/s` active `WinHostBW`) versus `45.71%` for `FR-FCFS (100% Cap)` (`0.02 GB/s` active `WinHostBW`) and `50.64%` for `Batch (100% Cap)` (`0.02 GB/s`). Worst-core slowdown is `56.57%` (`AT-BLC`) vs. `56.89%` (`FR-FCFS`) and `65.50%` (`Batch`); on `SPEC CPU2026`, the top-3 worst-hit benchmarks under `AT-BLC` are `736.ocio_r` (`55.29%`), `782.lbm_r` (`51.81%`), and `722.palm_r` (`51.52%`).
- **Tighter-Target `AT-BLC` Provenance Scope:** `SPEC CPU2006` (`target3.0`, `target2.15`, `target1.75`, `target1.5`, `target1.25`) and `SPEC CPU2026` (`target3.0`, `target2.15`, `target1.75`, `target1.5`, `target1.25`) folders all contain freshly regenerated regime-matched `FR-FCFS`, `Batch`, `ST-BLC`, and `AT-BLC` runs (`per_benchmark_ipc.csv` and `per_core_time_to_limit.csv`).

### Parameter Sweeps (Figure 10–11, $N \times P$, $d \times \lambda$, & Target Tightness)
- **1D & 2D $N \times P$ Sweep (`2.40 GHz`):** Swept $N, P \in \{16, 32, 64, 96, 128\}$ across `ST-BLC` and `AT-BLC` (50 configurations against the `1,526,345`-tick target on both `SPEC CPU2006` and `SPEC CPU2026`; `parameter_sweep.py` uses `build_trace_mixes` and `create_config` from `evaluate_policies.py`), recording per-configuration `Mean_Host_Turn_Bursts` and `Mean_PIM_Turn_Reqs`.
- **$d \times \lambda$ Sensitivity Grid (`spec2006/grid_dl/`):** Swept $d \in \{4, 8, 16\} \times \lambda \in \{0.001, 0.01, 0.05\}$ on `AT-BLC`, confirming $d = 8, \lambda = 0.01$ (`9.5241` IPC, `Stdy/Tgt = 0.9001x`, `Max/Tgt = 0.9096x` in `spec2006/target2.15/`).
- **Results Layout:** Nested by random page-mapping seed under `ramulator/results/seed{0,1,2}/` (see [`ramulator/results/RESULTS_INDEX.md`](ramulator/results/RESULTS_INDEX.md) and `seed0/seed0_inventory.csv`), plus cross-seed aggregations in `ramulator/results/aggregated_3seed_gb02_nolend/` (headline `warm=off, gb02, 3-mechanism no-lending, P<=256` summary, guard-band matrix, Wilcoxon tests, and figures), `ramulator/results/aggregated_3seed_gb02/` (`4-mechanism lending-on` comparison), and `ramulator/results/aggregated_3seed/` (`warm_start` / guard-band sweeps). Legacy pre-JESD209-5C `700,102`-tick folders (`archive_pre_jedec_coupled_lending/`, `qos_study/`, `prea_lookahead_study/`) are archived under Git tag `archive-pre-jedec-studies`.

---

## How to Build and Run

### Prerequisites
- Linux or Windows WSL2 (Ubuntu 20.04/22.04+)
- GCC / G++ 11+ with `-std=c++11` support
- SCons (for PIMSimulator) and Make (for Ramulator)
- Python 3.8+ with `numpy` and `matplotlib`

### 1. Samsung PIMSimulator (HBM2-PIM Kernels)
```bash
cd PIMSimulator

# 1. Generate golden datasets (seed 1113)
python3 data/generate_all_data.py

# 2. Compile with SCons
scons NO_LIBRARY=1 -j$(nproc)

# 3. Run headline PREA-aware 12-configuration evaluation matrix & generate Fig. 7 data/plots
./run_step3_matrix.sh 2>&1 | tee results/step3_matrix/final.txt
python3 evaluate_fig7.py --log results/step3_matrix/final.txt

# 4. Run AAO sensitivity sweep across GEMV/elementwise timing factors
python3 aao_sensitivity.py --workers 8

# 5. (Optional) Run legacy naive precharge matrix
PIMACT_PREA_AWARE=0 ./run_step3_matrix.sh 2>&1 | tee results/step3_matrix/final_legacy_prea.txt

# 6. Run mode-switch timestamp tracing & analysis
PIM_TRACE_MODE_SWITCH=1 ./sim --gtest_filter="PIMKernelFixture.*" > results/mode_switch/raw_mode_switch.txt 2>&1
python3 scripts/analyze_mode_switch.py results/mode_switch/raw_mode_switch.txt
```

### 2. Ramulator Policy Evaluation & Parameter Sweeps

#### SPEC CPU2006 (Traces included in Git)
```bash
cd ramulator

# 1. Compile Ramulator
make -j$(nproc)

# 2. Run 5-policy baseline evaluation suite (outputs auto-route to results/seed0/spec2006/target2.15/)
python3 evaluate_policies.py

# Optional: run specific target multipliers, seeds {0,1,2}, host-intensity mixes, or parity check
python3 evaluate_policies.py --target-multiplier 3.0 --random-seed 1
python3 evaluate_policies.py --mix low --random-seed 0
python3 evaluate_policies.py --eblc-parity-check

# Headline E-BLC (3-mechanism Branch A: warm_off_gb02_nolend, P <= 256) using existing seed baseline
python3 evaluate_policies.py --target-multiplier 2.15 --random-seed 0 --include-eblc \
  --eblc-blp on --eblc-qos on --eblc-prea-look on --eblc-lending off --eblc-adaptive-lending off \
  --eblc-decouple-base-n off --eblc-qos-warm-start off --eblc-qos-max-p-mult 4 --eblc-qos-thresh-low 0.02 \
  --eblc-qos-thresh-recover 0.05 --eblc-qos-thresh-high-exit 0.06 --eblc-qos-thresh-high 0.08 \
  --pim-scope eblc_rank --baseline-dir results/seed0/spec2006/target2.15

# Aggregate all 3 seeds and generate paper figures/tables
python3 aggregate_3seed.py --warm off --gb gb02 --nolend --out-dir results/aggregated_3seed_gb02_nolend

# 3. Generate publication-quality comparison charts (PNG and PDF)
python3 plot_results.py results/seed0/spec2006/target2.15
python3 generate_separate_plots.py results/seed0/spec2006/target2.15

# 4. Run 1D & 2D N x P parameter sweeps and d x lambda grid
python3 parameter_sweep.py
python3 parameter_sweep.py --grid-dl
```

#### SPEC CPU2026
Because `ramulator/cputraces/spec2026_traces/*.trace` (~147 MB across 26 files) and `cpu2026-1.0.1.iso` are gitignored, you do **not** need to download the ISO or re-run Intel Pin:
1. Extract the shared `spec2026_traces/` archive so all 26 `*.trace` files sit in `ramulator/cputraces/spec2026_traces/`.
2. Compile Ramulator and run with `--suite spec2026` (outputs stay separated in `ramulator/results/spec2026/`):
```bash
cd ramulator
make -j$(nproc)

# Evaluates all 26 SPEC2026 traces across balanced 16-core mixes (2.15x nominal + tighter targets)
python3 evaluate_policies.py --suite spec2026
python3 evaluate_policies.py --suite spec2026 --target-multiplier 1.75
python3 evaluate_policies.py --suite spec2026 --target-multiplier 1.5
python3 evaluate_policies.py --suite spec2026 --target-multiplier 1.25

# Generate separated plots and tighter-target QoS sweep charts
python3 plot_results.py results/seed0/spec2026/target2.15
python3 generate_separate_plots.py results/seed0/spec2026/target2.15 --label SPEC2026-26Bench
python3 plot_qos_target_sweep.py --base-dir results/seed0/spec2026

# Optional: run 2D (N x P) parameter sweep on SPEC2026
python3 parameter_sweep.py --suite spec2026
```
*(To regenerate SPEC CPU2026 traces from scratch with Intel Pin 3.30 + GCC 13, see `ramulator/trace_generator/src/spec2026_tracegen.sh`.)*

---

## Repository Structure

```
ComPASS/
├── docs/                                   # Technical documentation, baselines & calibration reports
│   ├── baseline_reproduction.md            # Verified baselines, command & per-channel tables, mismatch causes
│   ├── eblc_hardware_cost_and_overhead.md  # Compact RTL (278 b/ch, 139 B) vs. literal C++ & 228,487-epoch replay
│   ├── eblc_lending_design_and_results.md  # E-BLC lending architecture, bug fixes, parity & sweep results
│   ├── eblc_qos_control_design_and_results.md # E-BLC QoS/slack control, calibration & 3-seed headline results
│   ├── eblc_prea_lookahead_design_and_results.md # E-BLC Config F PREA lookahead design, cost & ablations
│   ├── lpddr5_and_simulation_specs.md      # Unified LPDDR5-6400 (8Gb/12Gb), clock-domain & queue specifications
│   ├── aao_calibration_and_sensitivity.md  # Standard vs assumed AAO timings & sensitivity analysis
│   ├── deviations.md                       # HBM2-PIM & LPDDR5-PIM protocol deviations, PREA-aware & scope analysis
│   ├── modeling_design_decisions.md        # Consolidated Ramulator & ComPASS modeling design decisions
│   ├── modelling_bug_fixes_and_reasons.md  # Simulator & scheduler correction log
│   └── prior_work_eblc_comparison.md       # E-BLC vs prior-work scheduler comparison (incl. COSM, Dash, PIM-Cloud)
├── overleaf_pkg/                           # LaTeX source & publication figures for E-BLC paper (`main.tex`, `references.bib`)
├── eblc_overleaf_project.zip               # Upload-ready Overleaf ZIP bundle of `overleaf_pkg/`
├── experiment/                             # Single-command experiment & trace-classification harness
│   ├── README.md                           # Experiment harness usage guide
│   ├── run_experiment.py                   # Parameterized Ramulator runner, QoS & CSV logger
│   ├── classify_traces.py                  # Standalone trace intensity profiler (SPEC2006 / SPEC2026)
│   └── trace_classification_spec2006.csv/.md
├── README.md                               # Root project documentation
├── PIMSimulator/                           # Samsung PIMSimulator with PIM-ACT, AAO & PREA-Aware
│   ├── data/                               # Dataset generation scripts (GEMV, ADD, MUL, ReLU)
│   ├── src/                                # Multi-bank PIM-ACT engine, 35 optypes & AAO timing
│   │   ├── PimActTiming.h                  # Parameterized AAO & write delay calculation
│   │   ├── MemoryController.cpp            # Scheduling, PIM-REGION & diagnostic instrumentation
│   │   ├── CommandQueue.cpp                # PREA-aware cross-bank scheduling policy
│   │   └── Rank.cpp                        # Bank state tracking and timing verification
│   ├── scripts/                            # Analysis scripts (analyze_mode_switch.py)
│   ├── run_step3_matrix.sh                 # 12-configuration automated matrix runner
│   ├── evaluate_fig7.py                    # Fig. 7 speedup CSV/plot parser from final.txt
│   ├── aao_sensitivity.py                  # AAO parameter sensitivity & classification script
│   └── results/                            # Matrix logs, Fig. 7 CSV/plots, AAO sensitivity CSV/plots & mode switches
│       ├── step3_matrix/                   # Ground-truth matrix logs (final.txt, README.md)
│       └── mode_switch/                    # Raw 6-phase mode-switch logs & analysis tables
└── ramulator/                              # Ramulator with ComPASS LPDDR5-6400, Balancers & E-BLC
    ├── src/                                # LPDDR5 8Gb/12Gb presets, Controller QoS/pim_job_log stats, Memory mapping
    ├── configs/
    │   ├── LPDDR5-PIM.cfg                  # 16-core, 4-channel LPDDR5-6400 config (target computed dynamically as 2.15x PIM-Only)
    │   ├── exp_*.cfg / sweep_*.cfg         # Generated SPEC CPU2006 & sweep configurations
    │   └── spec2026_*.cfg                  # Generated SPEC CPU2026 experiment & sweep configurations
    ├── cputraces/
    │   ├── 16core_traces/                  # 16 SPEC CPU2006 benchmark traces (tracked in Git)
    │   └── spec2026_traces/                # 26 SPEC CPU2026 rate traces (gitignored; extract shared bundle here)
    ├── trace_generator/src/
    │   ├── gettrace.cpp                    # Pin 3.30 L3-filtered trace generator (-skip_insts / -max_lines)
    │   └── spec2026_tracegen.sh            # Parallel SPEC CPU2026 batch trace generator
    ├── aggregate_3seed.py                  # Cross-seed (0,1,2) aggregator, Wilcoxon/Holm tests & paper figure/table builder
    ├── evaluate_policies.py                # 5-policy + E-BLC evaluator (--random-seed, --include-eblc, --baseline-dir, --eblc-parity-check)
    ├── generate_separate_plots.py          # Separated baseline & contribution 4-panel plot generator
    ├── parameter_sweep.py                  # 1D & 2D (N x P) and d x lambda grid sweep script (--suite spec2006 | spec2026)
    ├── plot_qos_target_sweep.py            # Tighter-target QoS sweep chart generator (2.15x -> 1.25x)
    ├── plot_results.py                     # High-resolution chart plotting script (PDF & PNG)
    └── results/                            # Categorized outputs nested by random seed & cross-seed aggregations
        ├── RESULTS_INDEX.md                # Full directory inventory across seed0, seed1, seed2
        ├── aggregated_3seed_gb02/          # Final 3-seed warm=off, gb02 headline summary, Wilcoxon CSV & paper figures
        ├── aggregated_3seed/               # Guard-band (gb00/02/04) and warm-start Pareto aggregations
        ├── seed0/                          # Seed 0 baselines, E-BLC ablations, tight ceilings & intensity/3.2GHz controls
        │   ├── eblc/                       # decoupled_and_tight_qos, unified_gb04_qos, eblc_blp, tight_125x_baselines, sensitivity
        │   ├── spec2006/                   # target{1.25,1.5,1.75} (2M), target{2.15,3.0} (6M), sweeps, intensity_*, sensitivity_3.2ghz
        │   └── spec2026/                   # target{1.25,1.5,1.75} (2M), target{2.15,3.0} (6M), qos_target_sweep, parameter_sweep
        ├── seed1/                          # Seed 1 baselines & E-BLC evaluation sweeps
        └── seed2/                          # Seed 2 baselines & E-BLC evaluation sweeps
```
