# ComPASS: Processor-PIM Collaboration Protocol Architecture and Scheduling Solution

> **Implementation Artifact for:**  
> *"ComPASS: A Compatible PIM Protocol Architecture and Scheduling Solution for Processor-PIM Collaboration"* (MICRO 2025).

This repository contains the complete end-to-end implementation, architectural enhancements, experimental validation, and novel contributions for the **ComPASS** architecture across two production-grade cycle-level simulators:
1. **Samsung PIMSimulator (Part A)**: Cycle-level PIM architecture modeling multi-bank `PIM-ACT` simultaneous activation, 35-optype ISA encoding (Table 1), PREA-aware scheduling (§5.1), $352\text{ ns}$ mode-switch overhead elimination, and Architecture-Aware Optimization (AAO) with `#5` parameter sensitivity calibration (`aao_sensitivity.py`).
2. **Ramulator (Part B)**: Cycle-accurate memory simulator configured with 16 out-of-order CPU cores running **SPEC CPU2006** and **SPEC CPU2026** workloads co-executing with periodic PIM micro-request streams (`pim_duty_cycle = 0.83`) over 4-channel / 2-rank **LPDDR5-6400** DRAM (`LPDDR5_8Gb_x16` default = `8 GiB` + Micron/Rayson `LPDDR5_12Gb_x16`), featuring `FR-FCFS` and `Batch (PAR-BS)` over a `64`-entry shared queue (`<= 50%` PIM cap), strict turn `ST-BLC` / `AT-BLC` (fixed `0.90T`, `d=8`), and `E-BLC`, with corrected address mapping (`addr_map_fix`, `64 B` split bursts), uniform ComPASS §4.1/§5.1 `PIM-ACT` + channel-wide `Command::PREA` enforcement (mode-switch `PREA` isolated from row-boundary and refresh `PREA`), `#3` multi-job QoS tracking (`pim_only = 699,394` ticks vs. dynamic `2.15× PIM-Only = 1,503,697`-tick SLA), and `#4` unified `0.3125 ns` clock accounting.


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
+------------------------------------+             |  4. E-BLC (Novel)|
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

### 1. Samsung PIMSimulator (`PIM-ACT`, AAO & Part A Reproduction)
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
- **AAO Calibration & Sensitivity (`#5`)**:
  - `PIMSimulator/aao_sensitivity.py` separates standard HBM2 timings, empirical mode-switch/region counts, and assumed AAO factors (`0.5 / 0.6 / 0.6 / 0.5`).
  - `[AAO-HIST]` shows `2,048` register-transfer (`optype=32`) triggers in GEMV and `0` in elementwise ADD/MUL/ReLU; uniform AAO scaling ($\alpha \in [1.0, 0.0]$) spans **`+3.19%` to `+11.75%`** on GEMV region speedup, bracketing the paper's `+9.65%` claim (see [docs/aao_calibration_and_sensitivity.md](docs/aao_calibration_and_sensitivity.md)).

---

### 2. Ramulator (`LPDDR5-6400`, `#1`–`#4` Fixes, Queues, PREA & Policies)
- **JEDEC & Datasheet `LPDDR5-6400` Model**: 4 channels, 2 ranks, 16 banks/rank (4 bank groups $\times$ 4 banks), 2 KB row size (`64` BL16 bursts $\times$ `32 B`). Active default is `LPDDR5_8Gb_x16` (`1024 MB`/die, `32,768` rows = `8.00 GiB` total), with `LPDDR5_12Gb_x16` (`1536 MB`/die, `49,152` rows, `tRFCab=280 ns`, `tRFCpb=140 ns`, `tXSR=287.5 ns`) and `nPBR2PBR=288` (`90 ns`), `nPBR2ACT=24` (`7.5 ns`) calibrated from Micron Y4BM and Rayson datasheets (see [docs/lpddr5_and_simulation_specs.md](docs/lpddr5_and_simulation_specs.md)).
- **Unified Clock-Domain Model (`#4`)**: Enforces `tCK_sim = 0.3125 ns` (`WCK = 3200 MHz` / `CK = 800 MHz`, `1:1` CPU:DRAM $\rightarrow$ `3.20 GHz`), splits host read latency (`HostLat`) from PIM read latency (`PIMLat`), and computes whole-run `PIM BW` + `Active PIM BW` + `WinHostBW` strictly in DRAM time (`51.2 GB/s` peak).
- **Corrected Address Mapping (`#1`/`#2`)**: Uses `RoBaRaCoCh` with `addr_map_fix = on` and `host_line_bursts = 2` (two `32 B` bursts per `64 B` cache line), verified balanced (`~25.0%` per channel across `Ch 0..3`).
- **PIM-RD/PIM-WR Types & Realistic Queueing**:
  - **FR-FCFS & Batch**: Host and PIM requests share `readq` (`64` entries, with `<= 50%` / `<= 32` PIM occupancy cap).
  - **ST-BLC, AT-BLC & E-BLC**: PIM requests route to dedicated 2-entry `pim_q`, with mode-switch `PREA` (`ModePRA`), PIM row-boundary `PREA` (`RowPRA`), and refresh `PREA` (`RefPRA`) tracked separately per channel.
- **Section 3 Frozen Baseline Protocol (`#3`, §4.1/§5.1, §5.4)**: Enforces uniform channel-wide `PIM-ACT` (`+4`-tick `tRCD` decode penalty + row-boundary `Command::PREA`) across all policies (`pim_scope = channel`), ComPASS Table 2 symmetric `32 B` turn quotas (`N = 64 ∈ [16, 128]`, `P = 64`, `blc_step = 8`, `blc_lambda = 0.01`, fixed `0.90T`), periodic PIM release (`pim_duty_cycle = 0.83`), forced host-only `FR-FCFS` warmup isolation (`PIM_Start = 548,117` SPEC2006 / `127,482`–`167,245` SPEC2026), and dynamic `pim_target_time = 2.15 × PIM-Only` (`1,503,697` ticks = `0.4699 ms` vs. `699,394`-tick `PIM-Only`).
- **Frozen Section 3 Baseline Summary (see [docs/baseline_reproduction.md](docs/baseline_reproduction.md))**:
  - Under **SPEC CPU2006 (`2.15x`)**, `FR-FCFS` (`41.31%` slowdown, `Max/Tgt = 1.283x`), `Batch` (`54.12%`, `1.234x`), and `ST-BLC` (`37.65%`, `1.133x`) all miss PIM deadlines (`Miss = True`), whereas **`AT-BLC`** meets QoS (`MaxJob = 1,370,058` = `0.911x`, `0` misses) with `41.10%` slowdown (`0.5301x` Wt Spd, `11,436.1` PREAs/job) and **`E-BLC`** reaches **`39.86%`** slowdown (`0.5430x` Wt Spd, `1,368,970` = `0.910x`, `0` misses).
  - Under **SPEC CPU2026 (`2.15x`, 2-mix avg)**, `FR-FCFS` (`17.34%`, `1.088x`, `1/2` miss), `Batch` (`20.72%`, `1.023x`, `1/2` miss), and `ST-BLC` (`14.02%`, `1.178x`, `2/2` miss) fail QoS, while **`AT-BLC`** (`13.46%` slowdown, `0.916x`, `0/2` miss) and **`E-BLC`** (**`13.26%`**, `0.914x`, `0/2` miss) both meet QoS with lower slowdown and fewer PREAs/job.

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

> **Part A Reproduction Finding:**  
> Whole-run, Fig. 7 is not reproduced due to host preload timer dilution ($77\%$ of GEMV cycles). Measured over the PIM region, GEMV without AAO matches the paper within about 0.4–0.7 points ($+2.92\%\text{--}+3.25\%$ vs $+2.54\%$), consistent with one ~350 ns switch over a ~13.5 µs kernel. GEMV with AAO (+6.3% vs +9.65%), ADD, MUL and ReLU are not reproduced; their gaps are decomposed by phase above. Empirical phase-split command tracking locates the ReLU slowdown in the readback phase (+896 ACT / +896 PRE, about 14 per channel), consistent with extra row cycles of about tRP + tRCD each; the #PMPRE counter shows exactly 1 mode-clearing precharge per channel, ruling out repeated rank-wide precharges during readback. Remaining region gaps are quantified by the overhead decomposition.

---

### 2. Ramulator Policy Evaluation Results (Frozen Section 3 Baseline)

> Full per-channel (`Ch 0..3`), command-accounting, and paper-mismatch explanations are documented in [docs/baseline_reproduction.md](docs/baseline_reproduction.md).  
> **Timing & QoS Reference (`#3`/`#4`):** `LPDDR5_8Gb_x16 @ LPDDR5_6400` (`tCK_sim = 0.3125 ns`, `1:1` CPU:DRAM @ `3.20 GHz`), `pim_work = 65,536/ch` (`262,144` total/job, `pim_duty_cycle = 0.83`), `PIM-Only = 699,394` ticks (`0.2186 ms`), `Target = 1,503,697` ticks (`2.15 × PIM-Only`, `0.4699 ms`). `HLineHit% = 1 - ACT/(HostCAS/2)` (`64 B` line); `PIMHit% = 1 - PIM_ACT/PIM_CAS` (`32 B` req); `PREA/Job = (ModePRA + RowPRA)/Jobs`.

#### (A) SPEC CPU2006 Suite (`16` Traces in `ramulator/results/spec2006/target2.15/`)

| Scheduling Policy | Host IPC | Slowdown | Wt Spd | Host BW (`WinHostBW`) | `HLineHit%` | ActPIM BW | Mode PREAs (`PREA/Job`) | Max Job (ticks) | Max / Tgt (`Miss`) | PIM Slow |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline (Host Standalone)** | `13.5963` | `0.00%` | `1.0000x` | `31.04` (`—`) | `11.25%` | `—` | `0` (`—`) | `—` | `—` | `—` |
| **FR-FCFS (Shared Queue)** | `7.9803` | `41.31%` | `0.5171x` | `15.19` (`14.48`) | `-0.10%` | `15.06 GB/s` | `113,290` (`15,066.0`) | `1,928,704` | `1.283x` (`True`) | `2.549x` |
| **Batch (PAR-BS, size 64)** | `6.2385` | `54.12%` | `0.4051x` | `12.13` (`11.32`) | `0.48%` | `16.06 GB/s` | `164,165` (`16,519.3`) | `1,855,394` | `1.234x` (`True`) | `2.390x` |
| **ST-BLC (`N=64, P=64`)** | `8.4767` | `37.65%` | `0.5547x` | `16.42` (`15.39`) | `3.43%` | `15.87 GB/s` | `94,193` (`11,779.8`) | `1,704,206` | `1.133x` (`True`) | `2.418x` |
| **AT-BLC (Frozen Baseline)** | `8.0086` | `41.10%` | `0.5301x` | `15.96` (`11.16`) | `6.31%` | `19.79 GB/s` | `90,373` (**`11,436.1`**) | **`1,370,058`** | **`0.911x` (`False`)** | `1.939x` |
| **E-BLC (Section 3 Ref.)** | **`8.1762`** | **`39.86%`** | **`0.5430x`** | `16.15` (`11.50`) | **`6.58%`** | `19.80 GB/s` | `92,024` (`11,587.2`) | **`1,368,970`** | **`0.910x` (`False`)** | `1.938x` |

#### (B) SPEC CPU2026 Suite (`26` Rate Benchmarks, 2-Mix Avg in `ramulator/results/spec2026/target2.15/`)

Evaluated across **all 26 SPEC CPU2026 rate (`*_r`) benchmarks** (`intrate` + `fprate`, L3-filtered via Intel Pin 3.30) using 2 balanced 16-core mixes (`per_mix_summary.csv`, `per_benchmark_ipc.csv`), with all SPEC CPU2026 outputs isolated in `ramulator/results/spec2026/target2.15/`:

| Scheduling Policy | Host IPC | Slowdown | Wt Spd | Host BW (`WinHostBW`) | `HLineHit%` | ActPIM BW | Mode PREAs (`PREA/Job`) | Max Job (ticks) | Max / Tgt (`Miss`) | PIM Slow |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline (Host Standalone)** | `41.7103` | `0.00%` | `1.0000x` | `34.91` (`—`) | `85.79%` | `—` | `0` (`—`) | `—` | `—` | `—` |
| **FR-FCFS (Shared Queue)** | `34.5301` | `17.34%` | `0.7566x` | `16.06` (`10.42`) | `72.50%` | `20.10 GB/s` | `95,576` (`15,593.9`) | `1,636,313` | `1.088x` (`1/2`) | `1.921x` |
| **Batch (PAR-BS, size 64)** | `33.1573` | `20.72%` | `0.7210x` | `15.61` (`10.43`) | `74.41%` | `19.76 GB/s` | `97,181` (`15,798.2`) | `1,538,175` | `1.023x` (`1/2`) | `1.948x` |
| **ST-BLC (`N=64, P=64`)** | `35.9055` | `14.02%` | `0.7975x` | `17.37` (`14.93`) | `73.29%` | `16.70 GB/s` | `68,904` (`11,668.4`) | `1,771,690` | `1.178x` (`2/2`) | `2.300x` |
| **AT-BLC (Frozen Baseline)** | `36.1293` | `13.46%` | `0.8023x` | `17.24` (`11.03`) | `74.33%` | `20.38 GB/s` | `67,366` (**`11,306.8`**) | **`1,377,776`** | **`0.916x` (`0/2`)** | `1.885x` |
| **E-BLC (Section 3 Ref.)** | **`36.2050`** | **`13.26%`** | **`0.8037x`** | `17.35` (`11.35`) | **`74.52%`** | `20.44 GB/s` | `68,427` (`11,427.2`) | **`1,373,996`** | **`0.914x` (`0/2`)** | `1.880x` |

### Parameter Sweeps (Figure 10–11 & 2D $N \times P$ Sweep)
- **1D & 2D $N \times P$ Sweep**: Swept $N, P \in \{16, 32, 64, 96, 128\}$ across `ST-BLC` and `AT-BLC` (50 configurations per suite against the frozen `1,503,697`-tick target; `parameter_sweep.py` supports `--suite spec2006` and `--suite spec2026` using `pim_only = 699,394` ticks and `0.3125 ns` DRAM timings).
- **Results Saved** (in `ramulator/results/spec2006/target2.15/` + `parameter_sweep/` for SPEC CPU2006, and `ramulator/results/spec2026/target2.15/` + `parameter_sweep/` for SPEC CPU2026):
  - `baseline_results.png` & `.pdf` (Separated Baseline 4-panel evaluation)
  - `contribution_results.png` & `.pdf` (Separated Contribution 4-panel evaluation)
  - `latency_and_bandwidth_comparison.png` & `.pdf` (Split Host/PIM latency & bandwidth)
  - `parameter_sweep_np_ratio.csv` & `parameter_sweep_2d_np.csv`
  - `fig10_parameter_sweep.png` & `.pdf`, `parameter_sweep_2d_heatmap.png` & `.pdf`
  - `compass_evaluation_metrics.png` & `.pdf`, `prea_and_qos_comparison.png` & `.pdf`, `atblc_N_adaptation.png` & `.pdf`
  - `per_mix_summary.csv` & `per_benchmark_ipc.csv` (SPEC CPU2026 multi-mix & per-benchmark breakdown)

---

## How to Build and Run

### Prerequisites
- Linux or Windows WSL2 (Ubuntu 20.04/22.04+)
- GCC / G++ 11+ with `-std=c++11` support
- SCons (for PIMSimulator) and Make (for Ramulator)
- Python 3.8+ with `numpy` and `matplotlib`

### 1. Samsung PIMSimulator (Part A)
```bash
cd PIMSimulator

# 1. Generate golden datasets (seed 1113)
python3 data/generate_all_data.py

# 2. Compile with SCons
scons NO_LIBRARY=1 -j$(nproc)

# 3. Run headline PREA-aware 12-configuration evaluation matrix & generate Fig. 7 data/plots
./run_step3_matrix.sh 2>&1 | tee results/step3_matrix/final.txt
python3 evaluate_fig7.py --log results/step3_matrix/final.txt

# 4. Run AAO sensitivity sweep (#5) across GEMV/elementwise timing factors
python3 aao_sensitivity.py --workers 8

# 5. (Optional) Run legacy naive precharge matrix
PIMACT_PREA_AWARE=0 ./run_step3_matrix.sh 2>&1 | tee results/step3_matrix/final_legacy_prea.txt

# 6. Run mode-switch timestamp tracing & analysis
PIM_TRACE_MODE_SWITCH=1 ./sim --gtest_filter="PIMKernelFixture.*" > results/mode_switch/raw_mode_switch.txt 2>&1
python3 scripts/analyze_mode_switch.py results/mode_switch/raw_mode_switch.txt
```

### 2. Ramulator Policy Evaluation & Parameter Sweeps (Part B)

#### SPEC CPU2006 (Traces included in Git)
```bash
cd ramulator

# 1. Compile Ramulator
make -j$(nproc)

# 2. Run full 6-policy evaluation suite and generate CSVs (outputs to results/spec2006/target2.15/)
python3 evaluate_policies.py

# 3. Generate publication-quality comparison charts (PNG and PDF)
python3 plot_results.py
python3 generate_separate_plots.py

# 4. Run 1D & 2D N x P parameter sweeps (outputs to results/spec2006/parameter_sweep/)
python3 parameter_sweep.py
```

#### SPEC CPU2026
Because `ramulator/cputraces/spec2026_traces/*.trace` (~147 MB across 26 files) and `cpu2026-1.0.1.iso` are gitignored, you do **not** need to download the ISO or re-run Intel Pin:
1. Extract the shared `spec2026_traces/` archive so all 26 `*.trace` files sit in `ramulator/cputraces/spec2026_traces/`.
2. Compile Ramulator and run with `--suite spec2026` (outputs stay separated in `ramulator/results/spec2026/target2.15/`):
```bash
cd ramulator
make -j$(nproc)

# Evaluates all 26 SPEC2026 traces across balanced 16-core mixes
python3 evaluate_policies.py --suite spec2026

# Generate separated plots in results/spec2026/target2.15/
python3 plot_results.py results/spec2026/target2.15
python3 generate_separate_plots.py results/spec2026/target2.15 --label SPEC2026-26Bench

# Optional: run 2D (N x P) parameter sweep on SPEC2026
python3 parameter_sweep.py --suite spec2026
```
*(To regenerate SPEC CPU2026 traces from scratch with Intel Pin 3.30 + GCC 13, see `ramulator/trace_generator/src/spec2026_tracegen.sh`.)*

---

## Repository Structure

```
ComPASS/
├── docs/                                   # Technical documentation, baselines & calibration reports
│   ├── baseline_reproduction.md            # Section 3 frozen baselines, command & per-channel tables, mismatch causes
│   ├── lpddr5_and_simulation_specs.md      # Unified LPDDR5-6400 (8Gb/12Gb), clock-domain & queue specifications
│   ├── aao_calibration_and_sensitivity.md  # Work plan #5: standard vs assumed AAO timings & sensitivity analysis
│   ├── deviations.md                       # Part A protocol deviations, PREA-aware & phase scope analysis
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
│   ├── aao_sensitivity.py                  # Assumed AAO parameter sweep & classification script (#5)
│   └── results/                            # Matrix logs, Fig. 7 CSV/plots, AAO sensitivity CSV/plots & mode switches
│       ├── step3_matrix/                   # Ground-truth matrix logs (final.txt, README.md)
│       └── mode_switch/                    # Raw 6-phase mode-switch logs & analysis tables
└── ramulator/                              # Ramulator with ComPASS LPDDR5-6400, Balancers & E-BLC
    ├── src/                                # LPDDR5 8Gb/12Gb presets, Controller QoS/lat stats, Memory mapping
    ├── configs/
    │   ├── LPDDR5-PIM.cfg                  # 16-core, 4-channel LPDDR5-6400 configuration (pim_target_time=1501700)
    │   ├── exp_*.cfg / sweep_*.cfg         # Generated SPEC CPU2006 & sweep configurations
    │   └── spec2026_*.cfg                  # Generated SPEC CPU2026 experiment & sweep configurations
    ├── cputraces/
    │   ├── 16core_traces/                  # 16 SPEC CPU2006 benchmark traces (tracked in Git)
    │   └── spec2026_traces/                # 26 SPEC CPU2026 rate traces (gitignored; extract shared bundle here)
    ├── trace_generator/src/
    │   ├── gettrace.cpp                    # Pin 3.30 L3-filtered trace generator (-skip_insts / -max_lines)
    │   └── spec2026_tracegen.sh            # Parallel SPEC CPU2026 batch trace generator
    ├── evaluate_policies.py                # 6-policy evaluator + pim_only reference (--suite spec2006 | spec2026)
    ├── generate_separate_plots.py          # Separated baseline & contribution 4-panel plot generator
    ├── parameter_sweep.py                  # 1D & 2D (N x P) parameter sweep script (--suite spec2006 | spec2026)
    ├── plot_results.py                     # High-resolution chart plotting script (PDF & PNG)
    └── results/                            # Categorized outputs by benchmark suite & QoS target
        ├── spec2006/
        │   ├── target2.15/                 # SPEC2006 (2.15x target) summary, CSVs, stats & plots
        │   ├── target3.0/                  # SPEC2006 (3.0x target) summary, CSVs & stats
        │   └── parameter_sweep/            # SPEC2006 1D & 2D (N x P) sweep stats, CSVs & heatmaps
        └── spec2026/
            ├── target2.15/                 # SPEC2026 (2.15x target) summary, multi-mix CSVs, stats & plots
            └── parameter_sweep/            # SPEC2026 1D & 2D (N x P) sweep stats, CSVs & heatmaps
```
