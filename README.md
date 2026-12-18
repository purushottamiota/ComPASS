# ComPASS: Processor-PIM Collaboration Protocol Architecture and Scheduling Solution

> **Implementation Artifact for:**  
> *"ComPASS: A Compatible PIM Protocol Architecture and Scheduling Solution for Processor-PIM Collaboration"* (MICRO 2025).

This repository contains the end-to-end implementation, architectural extensions, experimental validation, and evaluation suite for the **ComPASS** architecture across two cycle-level simulators:
1. **Samsung PIMSimulator**: Cycle-level PIM architecture modeling multi-bank `PIM-ACT` simultaneous activation, 35-optype ISA encoding (Table 1), PREA-aware scheduling (§5.1), $352\text{ ns}$ mode-switch overhead elimination, and Architecture-Aware Optimization (AAO) timing sensitivity calibration (`aao_sensitivity.py`).
2. **Ramulator**: Cycle-accurate memory simulator configured with 16 out-of-order CPU cores running **SPEC CPU2006** and **SPEC CPU2026** workloads co-executing with periodic PIM micro-request streams (`pim_duty_cycle = 0.83`) over 4-channel / 2-rank **LPDDR5-6400** DRAM (`LPDDR5_8Gb_x16` default = `8 GiB` + Micron/Rayson `LPDDR5_12Gb_x16`), featuring `FR-FCFS` and `Batch (PAR-BS)` over a `64`-entry shared queue (`<= 50%` PIM cap), strict turn `ST-BLC` / `AT-BLC` (fixed `0.90T`, `d = 8`, `lambda = 0.01`), and `E-BLC`, with corrected address mapping (`addr_map_fix`, `64 B` split bursts), deterministic 4 KB random page translation (`srand(0)`), uniform ComPASS §4.1/§5.1 `PIM-ACT` + channel-wide `Command::PREA` enforcement (mode-switch `PREA` isolated from row-boundary and refresh `PREA`), system-level and per-channel per-job QoS tracking (`Jobs_Meeting_QoS_Pct`, `Ch_Jobs_Meeting_QoS_Pct`, `pim_job_log`, `pim_only = 700,102` ticks vs. dynamic `2.15× PIM-Only = 1,505,219`-tick SLA at `2.40 GHz` / `3:4`), tighter-target QoS sweeps (`1.75×`, `1.50×`, `1.25×`), archived raw `.stats`, and unified `0.3125 ns` clock accounting.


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
- **ComPASS Baseline Protocol (§4.1/§5.1, §5.4)**: Enforces uniform channel-wide `PIM-ACT` (`+4`-tick `tRCD` decode penalty + row-boundary `Command::PREA`) across all policies (`pim_scope = channel`), deterministic `translation = Random` (`srand(0)`, `0` address overflows), `Core::receive` `coreid` isolation, ComPASS Table 2 symmetric `32 B` turn quotas (`N = 64 ∈ [16, 128]`, `P = 64`, `blc_step = 8`, `blc_lambda = 0.01`, fixed `0.90T`), periodic PIM release (`pim_duty_cycle = 0.83`), forced host-only `FR-FCFS` warmup isolation (`PIM_Start = 540,201` SPEC2006 / `164,495` SPEC2026), and dynamic `pim_target_time = 2.15 × PIM-Only` (`1,505,219` ticks = `0.4704 ms` vs. `700,102`-tick `PIM-Only` at `2.40 GHz` / `3:4`).
- **Baseline Summary (see [docs/baseline_reproduction.md](docs/baseline_reproduction.md))**:
  - Deadlines are evaluated against the **fixed periodic arrival schedule** (`s0 + j * period`, counting expired unfinished tail jobs `*` as misses). Under **SPEC CPU2006 (`2.15x`, `2.40 GHz / 3:4`)**, `FR-FCFS (50%)` (`40.69%` slowdown, `1.273x` worst, `0.0%` QoS), `Batch (50%)` (`51.64%`, `1.213x`, `0.0%` QoS), and `ST-BLC` (`36.19%` lowest raw slowdown, `1.114x` worst, `0.0%` QoS) all miss every completed PIM job, whereas **`AT-BLC`** is the only baseline policy meeting **`100.0%` QoS** (`0.906x` steady, `0.918x` worst) at `38.85%` slowdown (`11,539.8` PREAs/job).
  - Under **SPEC CPU2026 (`2.15x`, `2.40 GHz / 3:4`, 2-mix avg)**, all policies satisfy steady-state mean (`0.914x–0.984x`), while `FR-FCFS` (`16.18%` slowdown, `1.039x` worst, `72.7%` QoS, missing `mix0:sched[2,3,4]`), `Batch` (`19.62%`, `1.082x` worst, `83.3%` QoS, missing `mix0:sched[2,4]`), and `ST-BLC` (`13.37%`, `1.033x` worst, `33.3%` QoS, missing `mix0:sched[1,2,3,4]; mix1:sched[1,2]`) exceed `1.0x` on worst-job QoS; **`AT-BLC`** delivers the lowest slowdown (**`12.54%`** vs `13.37%` `ST-BLC`) with **`100.0%` QoS** (`0.880x` steady / `0.921x` worst, `0` misses). Tighter-target QoS sweeps (`1.75x`, `1.50x`, `1.25x`) are in `ramulator/results/spec2026/qos_target_sweep/`. (`E-BLC` hooks in `Controller.h` default all flags `off`, match `AT-BLC` bit-for-bit via `--eblc-parity-check`, and are gated behind `--include-eblc`.)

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
> **Timing & QoS Reference:** `LPDDR5_8Gb_x16 @ LPDDR5_6400` (`tCK_sim = 0.3125 ns`, primary `3:4` CPU:DRAM @ `2.40 GHz` CPU / `3200 MHz` WCK), `pim_work = 65,536/ch` (`262,144` total/job, `pim_duty_cycle = 0.83`), `PIM-Only = 700,102` ticks (`0.2188 ms`), `Target = 1,505,219` ticks (`2.15 × PIM-Only`, `0.4704 ms`). `Stdy/Tgt` = steady-state (`j >= 1`) mean / Target; `ExecLat` = PIM execution latency excluding queue wait; `ACT/HLine` = Host ACTs per `64 B` line; `PREA/Job = (ModePRA + RowPRA)/Jobs`.

#### (A) SPEC CPU2006 Suite (`16` Traces in `ramulator/results/spec2006/target2.15/`)

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`QoS%`) | `PerJobXtra` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline (Host Standalone)** | `16.7262` | `0.00%` | `1.0000x` (`1.0000x`) | `32.09` (`—`) | `0.928` | `—` | `0` (`—`) | `—` | `—` | `0` |
| **FR-FCFS (`50%` SharedQ)** | `9.9199` | `40.69%` | `0.5256x` (`0.5118x`) | `15.34` (`14.83`) | `1.026` | `14.97` (`23.82ns`) | `106,339` (`14,283.9`) | `1,859,033` (`1.235x`) | `1.273x` (`0.0%`) | `990,907` |
| **Batch (`PAR-BS, 50%`)** | `8.0893` | `51.64%` | `0.4275x` (`0.4169x`) | `13.02` (`11.88`) | `1.010` | `16.25` (`22.76ns`) | `149,558` (`16,592.5`) | `1,724,350` (`1.146x`) | `1.213x` (`0.0%`) | `1,138,360` |
| **ST-BLC (`N=64, P=64`)** | **`10.6735`** | **`36.19%`** | **`0.5674x`** (**`0.5544x`**) | **`16.99`** (**`15.64`**) | `0.988` | `16.19` (`21.41ns`) | `87,818` (`11,771.7`) | `1,663,256` (`1.105x`) | `1.114x` (`0.0%`) | `896,561` |
| **AT-BLC (Adaptive)** | `10.2275` | `38.85%` | `0.5519x` (`0.5416x`) | `16.70` (`11.91`) | **`0.965`** | **`19.79`** (**`21.40ns`**) | **`86,190`** (**`11,539.8`**) | **`1,363,386`** (**`0.906x`**) | **`0.918x`** (**`100.0%`**) | **`882,138`** |

#### (B) SPEC CPU2026 Suite (`26` Rate Benchmarks, 2-Mix Avg in `ramulator/results/spec2026/target2.15/`)

Evaluated across **all 26 SPEC CPU2026 rate (`*_r`) benchmarks** (`intrate` + `fprate`, L3-filtered via Intel Pin 3.30) using 2 balanced 16-core mixes (`per_mix_summary.csv`, `per_benchmark_ipc.csv`), with `[PARITY-PASS]` verified for `E-BLC (all flags off) == AT-BLC` on both suites:

| Scheduling Policy | Host IPC | Slowdown | Wt Spd (`Hrm Spd`) | Host BW (`WinHostBW`) | `ACT/HLine` | ActPIM BW (`ExecLat`) | Mode PREAs (`PREA/Job`) | `SteadyMn` (`Stdy/Tgt`) | `Wrst/Tgt` (`QoS%`) | `PerJobXtra` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline (Host Standalone)** | `45.5088` | `0.00%` | `1.0000x` (`1.0000x`) | `39.35` (`—`) | `0.133` | `—` | `0` (`—`) | `—` | `—` | `0` |
| **FR-FCFS (`50%` SharedQ)** | `38.1648` | `16.18%` | `0.7808x` (`0.7354x`) | `17.80` (`10.62`) | `0.258` | `20.14` (`22.84ns`) | `79,742` (`15,277.3`) | `1,385,883` (`0.921x`) | `1.039x` (`72.7%`) | `1,058,574` |
| **Batch (`PAR-BS, 50%`)** | `36.6451` | `19.62%` | `0.7432x` (`0.6924x`) | `16.42` (`10.23`) | `0.253` | `20.17` (`22.24ns`) | `88,078` (`15,474.3`) | `1,375,756` (`0.914x`) | `1.082x` (`83.3%`) | `1,089,928` |
| **ST-BLC (`N=64, P=64`)** | `39.4412` | `13.37%` | `0.8169x` (`0.7833x`) | **`19.92`** (**`15.90`**) | `0.246` | `18.21` (`21.43ns`) | `57,886` (`11,654.5`) | `1,481,124` (`0.984x`) | `1.033x` (`33.3%`) | `936,458` |
| **AT-BLC (Adaptive)** | **`39.7954`** | **`12.54%`** | **`0.8241x`** (**`0.7892x`**) | `19.84` (`12.93`) | **`0.237`** | **`20.29`** (**`21.42ns`**) | **`56,872`** (**`11,407.0`**) | **`1,324,528`** (**`0.880x`**) | **`0.921x`** (**`100.0%`**) | **`934,094`** |

*(Note: Unified `E-BLC` hooks in `Controller.h` keep all `eblc_*` flags `off` by default, matching `AT-BLC` bit-for-bit across all mixes via `--eblc-parity-check`, and can be included in `evaluate_policies.py` via `--include-eblc` or evaluated separately without re-running baselines via `--baseline-dir`. See [docs/eblc_lending_design_and_results.md](docs/eblc_lending_design_and_results.md) for the `E-BLC` row-hit lending sweep (`99.99%–100.00%` lent-burst utilization, `-0.93 pp` mean worst-core slowdown change, closed-loop `base_N` equilibrium with `AT-BLC`), [docs/eblc_qos_control_design_and_results.md](docs/eblc_qos_control_design_and_results.md) + [ramulator/results/section4_eblc/qos_study/README.md](ramulator/results/section4_eblc/qos_study/README.md) for `eblc_qos` slack-aware control (`+9.12%` IPC on `SPEC2006 2.15x` / `+15.42%` IPC on `High`, `100.00%` QoS on `SPEC2006 1.50x`, and `10.03%–16.62%` slowdown across `SPEC2026 2.15x–1.50x`), and [docs/eblc_prea_lookahead_design_and_results.md](docs/eblc_prea_lookahead_design_and_results.md) + [prea_lookahead_comparison_summary.csv](ramulator/results/section4_eblc/prea_lookahead_study/prea_lookahead_comparison_summary.csv) for `Config F (eblc_prea_look)` (`+3.19%` IPC with `100.00%` QoS on `SPEC2006 1.50x`, `+24.78%` IPC on `SPEC2006 1.25x`, and `96.30%` QoS with `+9.97%` IPC on `SPEC2026 1.25x`).)*

#### (C) SPEC CPU2026 Tighter-Target QoS Sweep & Iso-QoS Summary (`2.40 GHz / 3:4`, `PIM-Only = 700,102` ticks)

| Target (`Multiplier`) | Target (`ticks`) | Eff. PIM Duty | `FR-FCFS` QoS / SD | `Batch` QoS / SD | `ST-BLC` QoS / SD | `AT-BLC` QoS / SD (`Wrst/Tgt`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`2.15x` (Nominal)** | `1,505,219` | `38.6%` | `72.73%` / `16.18%` | `83.33%` / `19.62%` | `33.33%` / `13.37%` | **`100.00%`** / **`12.54%`** (`0.921x`) |
| **`1.75x`** | `1,225,178` | `47.4%` | `15.79%` (`Ch=23.68%`) / `17.83%` | `10.53%` (`Ch=17.11%`) / `21.60%` | `14.29%` (`Ch=14.29%`) / `14.53%` | **`100.00%`** (`Ch=100.00%`) / `16.09%` (`0.916x`) |
| **`1.50x`** | `1,050,153` | `55.3%` | `0.00%` (`Ch=0.00%`, `2*`) / `18.67%` | `0.00%` (`Ch=0.00%`, `1*`) / `22.63%` | `0.00%` (`Ch=0.00%`, `3*`) / `15.43%` | **`100.00%`** (`Ch=100.00%`) / `21.26%` (`0.978x`) |
| **`1.25x` (Infeasible @ `P=64, N_min=16`)** | `875,128` | `66.4%` | `0.00%` (`6.43x`, `7*`) / `18.90%` | `0.00%` (`6.51x`, `8*`) / `23.05%` | `0.00%` (`5.49x`, `6*`) / `15.84%` | `0.00%` / `22.99%` (`1.175x`, `N_min=16`) |

- **Iso-QoS & Per-Core Fairness (`SPEC CPU2006`, `2.15x`):** Comparing strictly across policies achieving `100.0%` QoS, **`AT-BLC`** delivers `38.85%` host slowdown versus `45.57%` for `FR-FCFS (100% Cap)` (`0.05 GB/s` active `WinHostBW`) and `51.25%` for `Batch (100% Cap)` (`0.02 GB/s`). Worst-core slowdown is `53.25%` (`AT-BLC`) vs. `57.46%` (`FR-FCFS`) and `65.11%` (`Batch`); on `SPEC CPU2026`, the top-3 worst-hit benchmarks under `AT-BLC` are `736.ocio_r` (`54.89%`), `782.lbm_r` (`52.12%`), and `722.palm_r` (`51.99%`).
- **Tighter-Target `AT-BLC` Provenance Scope:** `SPEC CPU2026` tighter-target folders (`target1.75`, `target1.5`, `target1.25`) contain regime-matched `AT-BLC` simulations (`per_benchmark_ipc.csv` and `per_core_time_to_limit.csv`) for paired Wilcoxon comparisons. On `SPEC CPU2006`, `target2.15` and `target3.0` hold the full 5-policy baselines, and `prea_lookahead_study/runs/spec2006_{1.50,1.25}_prea_look/` contain regime-matched `AT-BLC (channel)` runs (`1.50x`: `7.5177` IPC / `55.05%` SD / `100.00%` QoS / `0.9706x`; `1.25x`: `5.8414` IPC / `65.08%` SD / `0.00%` QoS / `1.1653x`), while the earlier `SPEC2006 1.50x`/`1.25x` `qos_study/` folders reused `2.15x` `AT-BLC`.

### Parameter Sweeps (Figure 10–11, $N \times P$, $d \times \lambda$, & Target Tightness)
- **1D & 2D $N \times P$ Sweep (`2.40 GHz`):** Swept $N, P \in \{16, 32, 64, 96, 128\}$ across `ST-BLC` and `AT-BLC` (50 configurations against the `1,505,219`-tick target; `parameter_sweep.py` supports `--n-limit`, `--p-limit`, and `--grid-dl` using CLI flags on `./ramulator`), recording per-configuration `Mean_Host_Turn_Bursts` and `Mean_PIM_Turn_Reqs`.
- **$d \times \lambda$ Sensitivity Grid (`spec2006/grid_dl/`):** Swept $d \in \{4, 8, 16\} \times \lambda \in \{0.001, 0.01, 0.05\}$ on `AT-BLC`, confirming $d = 8, \lambda = 0.01$ (`10.2275` IPC, `Stdy/Tgt = 0.906x`, `Max/Tgt = 0.9180x` in `spec2006/target2.15/`).
- **Results Layout:** `ramulator/results/spec2006/{target2.15,target3.0,parameter_sweep,sensitivity_3.2ghz,sharedq_100pct,grid_dl,intensity_low,intensity_medium,intensity_high}/`, `ramulator/results/spec2026/{target2.15,target1.75,target1.5,target1.25,qos_target_sweep,parameter_sweep}/`, `ramulator/results/eblc_lending/`, `ramulator/results/eblc_blp/`, `ramulator/results/section4_eblc/qos_study/` (Steps 1–6 `eblc_qos` study & verification), `ramulator/results/section4_eblc/prea_lookahead_study/` (documented in [`docs/eblc_prea_lookahead_design_and_results.md`](./docs/eblc_prea_lookahead_design_and_results.md)), and `ramulator/results/_raw_stats/`.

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

# 2. Run 5-policy baseline evaluation suite (+ optional --include-eblc) and generate CSVs (outputs to results/spec2006/target2.15/)
python3 evaluate_policies.py

# Optional: relaxed QoS target (3.0x), host-intensity mixes, parity check, E-BLC run, or stats reparse
python3 evaluate_policies.py --target-multiplier 3.0
python3 evaluate_policies.py --mix low   # or medium | high
python3 evaluate_policies.py --eblc-parity-check
python3 evaluate_policies.py --include-eblc --baseline-dir results/spec2006/target2.15 --out-dir results/eblc_lending/spec2006_target2.15
python3 evaluate_policies.py --include-eblc --eblc-qos on --eblc-blp on --eblc-lending on --pim-scope eblc_rank --baseline-dir results/spec2006/target2.15 --out-dir results/section4_eblc/qos_study/eval_full_215
python3 evaluate_policies.py --reparse --out-dir results/spec2006/target2.15

# 3. Generate publication-quality comparison charts (PNG and PDF)
python3 plot_results.py
python3 generate_separate_plots.py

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
python3 plot_results.py results/spec2026/target2.15
python3 generate_separate_plots.py results/spec2026/target2.15 --label SPEC2026-26Bench
python3 plot_qos_target_sweep.py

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
│   ├── eblc_lending_design_and_results.md  # E-BLC lending architecture, bug fixes, parity & sweep results
│   ├── eblc_qos_control_design_and_results.md # E-BLC QoS/slack control, calibration & cross-regime results
│   ├── eblc_prea_lookahead_design_and_results.md # E-BLC Config F PREA lookahead design, cost & ablations
│   ├── lpddr5_and_simulation_specs.md      # Unified LPDDR5-6400 (8Gb/12Gb), clock-domain & queue specifications
│   ├── aao_calibration_and_sensitivity.md  # Standard vs assumed AAO timings & sensitivity analysis
│   ├── deviations.md                       # HBM2-PIM & LPDDR5-PIM protocol deviations, PREA-aware & scope analysis
│   ├── modeling_design_decisions.md        # Consolidated Ramulator & ComPASS modeling design decisions
│   ├── modelling_bug_fixes_and_reasons.md  # Simulator & scheduler correction log
│   └── prior_work_eblc_comparison.md       # E-BLC vs prior-work scheduler comparison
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
    ├── evaluate_policies.py                # 5-policy baseline evaluator (--include-eblc, --baseline-dir, --eblc-parity-check, --reparse)
    ├── generate_separate_plots.py          # Separated baseline & contribution 4-panel plot generator
    ├── parameter_sweep.py                  # 1D & 2D (N x P) and d x lambda grid sweep script (--suite spec2006 | spec2026)
    ├── plot_qos_target_sweep.py            # Tighter-target QoS sweep chart generator (2.15x -> 1.25x)
    ├── plot_results.py                     # High-resolution chart plotting script (PDF & PNG)
    └── results/                            # Categorized outputs by benchmark suite & QoS target
        ├── _raw_stats/                     # Archived raw .stats bundle
        ├── eblc_blp/                       # E-BLC rank-level BLP & BLP+lending verification results & hypothesis report
        ├── eblc_lending/                   # E-BLC (Lending Only) comparisons & turn/epoch-cap sweeps (reusing baseline results via --baseline-dir)
        └── section4_eblc/
            ├── qos_study/                  # eblc_qos Steps 1-6 CSVs, plots & verification report
            └── prea_lookahead_study/       # eblc_prea_look lookahead study CSVs & summary (docs/eblc_prea_lookahead_design_and_results.md)
        ├── spec2006/
        │   ├── target2.15/                 # Primary 2.4 GHz (3:4) SPEC2006 (2.15x) summary, CSVs, stats & plots
        │   ├── target3.0/                  # Primary 2.4 GHz (3:4) SPEC2006 (3.0x) summary, CSVs, stats & plots
        │   ├── parameter_sweep/            # Primary 2.4 GHz (3:4) 1D & 2D (N x P) sweep stats, CSVs & heatmaps
        │   ├── sensitivity_3.2ghz/         # Secondary 3.2 GHz (1:1) sensitivity & 1:1 regression + 50% vs 100%
        │   ├── sharedq_100pct/             # 50% vs 100% shared readq occupancy comparison @ 2.4 GHz
        │   ├── grid_dl/                    # AT-BLC d x lambda sensitivity grid CSV @ 2.4 GHz
        │   └── intensity_{low,medium,high}/# Host-intensity tier mixes @ 2.4 GHz
        └── spec2026/
            ├── target2.15/                 # Primary 2.4 GHz (3:4) SPEC2026 (2.15x) summary, multi-mix CSVs, stats & plots
            ├── target1.75/                 # Tighter-target 1.75x (47.4% eff. duty) CSVs, pim_jobs_ch*.csv & stats
            ├── target1.5/                  # Tighter-target 1.50x (55.3% eff. duty) CSVs, pim_jobs_ch*.csv & stats
            ├── target1.25/                 # Tighter-target 1.25x (66.4% eff. duty, N_min floor) CSVs & stats
            ├── qos_target_sweep/           # Cross-target QoS & iso-QoS summary CSV and PDF/PNG plots
            └── parameter_sweep/            # SPEC2026 1D & 2D (N x P) sweep stats, CSVs & heatmaps
```
