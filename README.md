# ComPASS: Processor-PIM Collaboration Protocol Architecture and Scheduling Solution

> **Implementation Artifact for:**  
> *"ComPASS: A Compatible PIM Protocol Architecture and Scheduling Solution for Processor-PIM Collaboration"* (MICRO 2025).

This repository contains the complete end-to-end implementation, architectural enhancements, experimental validation, and novel contributions for the **ComPASS** architecture across two production-grade cycle-level simulators:
1. **Samsung PIMSimulator (Part A)**: Cycle-level PIM architecture modeling multi-bank `PIM-ACT` simultaneous activation, 35-optype ISA encoding (Table 1), PREA-aware scheduling (§5.1), $352\text{ ns}$ mode-switch overhead elimination, and Architecture-Aware Optimization (AAO) with `#5` parameter sensitivity calibration (`aao_sensitivity.py`).
2. **Ramulator (Part B)**: Cycle-accurate memory simulator configured with 16 out-of-order CPU cores running **SPEC CPU2006** and **SPEC CPU2026** workloads co-executing with PIM micro-request streams over 4-channel / 2-rank **LPDDR5-6400** DRAM (`LPDDR5_8Gb_x16` default + Micron/Rayson `LPDDR5_12Gb_x16`), featuring `FR-FCFS`, `Batch (PAR-BS)` over a `32`-entry shared queue, strict turn `ST-BLC` / `AT-BLC` (fixed `0.90T`, `d=8`), and novel `E-BLC`, with corrected address mapping (`addr_map_fix`), physical per-rank `Command::PREA` enforcement (mode-switch `PREA` isolated from refresh `PREA`), `#3` QoS completion tracking (`pim_only` `533,059` ticks vs. dynamic `2.15× PIM-Only` = `1,146,077`-tick SLA), and `#4` unified `0.3125 ns` clock accounting.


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
- **JEDEC & Datasheet `LPDDR5-6400` Model**: 4 channels, 2 ranks, 16 banks/rank (4 bank groups $\times$ 4 banks), 2 KB row size (`64` BL16 bursts $\times$ `32 B`). Active default is `LPDDR5_8Gb_x16` (`1024 MB`, `65,536` rows), with `LPDDR5_12Gb_x16` (`1536 MB`, `49,152` rows, `tRFCab=280 ns`, `tRFCpb=140 ns`, `tXSR=287.5 ns`) and `nPBR2PBR=288` (`90 ns`), `nPBR2ACT=24` (`7.5 ns`) calibrated from Micron Y4BM and Rayson datasheets (see [docs/lpddr5_and_simulation_specs.md](docs/lpddr5_and_simulation_specs.md)).
- **Unified Clock-Domain Model (`#4`)**: Enforces `tCK_sim = 0.3125 ns` (`WCK = 3200 MHz` / `CK = 800 MHz`, `1:1` CPU:DRAM $\rightarrow$ `3.20 GHz`), splits host read latency (`HostLat`) from PIM read latency (`PIMLat`), and computes whole-run `PIM BW` + `Active PIM BW` strictly in DRAM time (`51.2 GB/s` peak).
- **Corrected Address Mapping (`#1`/`#2`)**: Uses `RoBaRaCoCh` with `addr_map_fix = on`, verified balanced (`~25.0%` per channel, `~3.1%` per bank group across all `32` bank groups).
- **PIM-RD/PIM-WR Types & Realistic Queueing**:
  - **FR-FCFS & Batch**: Host and PIM requests share `readq` (`64` entries).
  - **ST-BLC, AT-BLC & E-BLC**: PIM requests route to dedicated 2-entry `pim_q`, with rank-wide `prea_count` tracked across mode switches and rank-closing commands.
- **Completion-Based QoS Measurement (`#3`), Physical Per-Rank `PREA`, & Dynamic Target (`M1`–`M8`, `N1`–`N6`)**: Replaces passive mode counters with real rank-wide `Command::PREA` row closing (`nRAS`/`nRPab` turnaround, blocking `PREA` while `actq` is non-empty on that rank, and separating mode-switch `prea_count` from `refresh_prea_count`). Enforces ComPASS §5.4 `AT-BLC` fidelity (fixed `0.90T`, `blc_step=8`), `32`-entry shared `readq`/`writeq`, work-conserving `PAR-BS` (`Batch`), `pim_exec_latency_avg` execution-only tracking including mode-switch `PREA` (`20.97–21.24 ns`), post-warmup state reset, and dynamic `pim_target_time = 2.15 × PIM-Only` (`1,146,077` ticks = `0.3581 ms` vs `533,059`-tick `PIM-Only`).
- **Baseline & `E-BLC` Differentiation (Post-Audit Verified)**:
  - Under **SPEC CPU2006**, `ST-BLC` (`N=64, P=64`) misses the `1,146,077`-tick deadline (`1,680,936` ticks, `1.467x`), **`AT-BLC`** meets QoS (`1,051,727` ticks = `0.918x`, `0` misses, `13.5809` IPC / `7.80%` slowdown), `FR-FCFS`/`Batch` achieve `5.80%` / `5.79%` slowdown (`~532K` PIM ticks), and **`E-BLC`** lowers `BLC` slowdown to **`6.98%`** (`13.7007` IPC, `0.9202x` Wt Spd, `128.3 ns` HostLat, `1,086,024` PIM ticks = `0.948x`).
  - Under **SPEC CPU2026** (26-trace 2-mix average), `ST-BLC` misses on Mix 0 (`1,193,327` avg, `1.041x`, `1/2` miss), **`AT-BLC`** meets QoS (`1,036,300` ticks = `0.904x`, `0/2` misses, `41.9284` IPC / `3.81%` slowdown), and **`E-BLC`** improves Host IPC to **`42.1917`** (**`3.21%`** slowdown vs. `8.83%` `FR-FCFS` / `8.45%` `Batch`), with `0.9540x` Wt Spd and `1,036,894` PIM ticks (`0.905x`, `0/2` misses) — see [docs/baseline_reproduction.md](docs/baseline_reproduction.md).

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

> Full per-channel (`Ch 0..3`), `32`-bank-group, command-accounting, and paper-mismatch explanations are documented in [docs/baseline_reproduction.md](docs/baseline_reproduction.md).  
> **Timing & QoS Reference (`#3`/`#4`):** `LPDDR5_8Gb_x16 @ LPDDR5_6400` (`tCK_sim = 0.3125 ns`, `1:1` CPU:DRAM @ `3.20 GHz`), `pim_work = 65,536/ch` (`262,144` total), `PIM-Only = 533,059` ticks (`0.1666 ms`), `Target = 1,146,077` ticks (`2.15 × PIM-Only`, `0.3581 ms`). `Mode PREAs` excludes auto-refresh `PREA`s.

#### (A) SPEC CPU2006 Suite (`16` Traces in `ramulator/results/`)

| Scheduling Policy | Host IPC | Slowdown | Wt Spd | HostLat / PIMLat (ns) | Active PIM BW | Mode PREAs | PIM Comp (ticks) | Comp / Tgt | Miss | PIM Slowdown |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline (Host Standalone)** | `14.7292` | `0.00%` | `1.0000x` | `119.2` / — | — | `0` | — | — | — | — |
| **FR-FCFS (Shared Queue)** | `13.8756` | `5.80%` | `0.9415x` | `119.2` / `101.8` | `50.43 GB/s` | `5` | `532,290` | `0.464x` | `False` | `0.999x` |
| **Batch (PAR-BS, size 64)** | `13.8758` | `5.79%` | `0.9395x` | `119.3` / `101.9` | `50.40 GB/s` | `13` | `532,655` | `0.465x` | `False` | `0.999x` |
| **ST-BLC (`N=64, P=64`)** | `13.6357` | `7.42%` | `0.9103x` | `130.2` / `36.5` | `15.97 GB/s` | `7,831` | `1,680,936` | `1.467x` | **`True`** | `3.153x` |
| **AT-BLC (Frozen Baseline)** | **`13.5809`** | **`7.80%`** | **`0.9122x`** | **`129.2` / `30.6`** | **`25.52 GB/s`** | **`7,740`** | **`1,051,727`** | **`0.918x`** | **`False`** | **`1.973x`** |
| **E-BLC (Current Ref.)** | **`13.7007`** | **`6.98%`** | **`0.9202x`** | **`128.3` / `30.9`** | **`24.72 GB/s`** | **`7,864`** | **`1,086,024`** | **`0.948x`** | **`False`** | **`2.037x`** |

#### (B) SPEC CPU2026 Suite (`26` Rate Benchmarks, 2-Mix Avg in `ramulator/results/spec2026/`)

Evaluated across **all 26 SPEC CPU2026 rate (`*_r`) benchmarks** (`intrate` + `fprate`, L3-filtered via Intel Pin 3.30) using 2 balanced 16-core mixes (`per_mix_summary.csv`, `per_benchmark_ipc.csv`), with all SPEC CPU2026 outputs isolated in `ramulator/results/spec2026/`:

| Scheduling Policy | Host IPC | Slowdown | Wt Spd | HostLat / PIMLat (ns) | Active PIM BW | Mode PREAs | PIM Comp (ticks) | Comp / Tgt | Miss | PIM Slowdown |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline (Host Standalone)** | `43.5969` | `0.00%` | `1.0000x` | `84.3` / — | — | `0` | — | — | — | — |
| **FR-FCFS (Shared Queue)** | `39.6777` | `8.83%` | `0.9087x` | `84.6` / `101.7` | `50.52 GB/s` | `8` | `531,352` | `0.464x` | `0/2` | `0.997x` |
| **Batch (PAR-BS, size 64)** | `39.8552` | `8.45%` | `0.9122x` | `84.8` / `101.6` | `50.60 GB/s` | `10` | `530,460` | `0.463x` | `0/2` | `0.995x` |
| **ST-BLC (`N=64, P=64`)** | `42.4128` | `2.72%` | `0.9594x` | `95.4` / `31.9` | `22.59 GB/s` | `7,598` | `1,193,327` | `1.041x` | **`1/2`** | `2.239x` |
| **AT-BLC (Frozen Baseline)** | **`41.9284`** | **`3.81%`** | **`0.9484x`** | **`95.0` / `30.4`** | **`25.90 GB/s`** | **`7,400`** | **`1,036,300`** | **`0.904x`** | **`0/2`** | **`1.944x`** |
| **E-BLC (Current Ref.)** | **`42.1917`** | **`3.21%`** | **`0.9540x`** | **`94.6` / `30.4`** | **`25.89 GB/s`** | **`7,494`** | **`1,036,894`** | **`0.905x`** | **`0/2`** | **`1.945x`** |

### Parameter Sweeps (Figure 10–11 & 2D $N \times P$ Sweep)
- **1D & 2D $N \times P$ Sweep**: Swept $N, P \in \{16, 32, 64, 96, 128\}$ across `ST-BLC`, `AT-BLC`, and `E-BLC` (`parameter_sweep.py` supports `--suite spec2006` and `--suite spec2026` using `pim_only` completion reference and `0.3125 ns` DRAM timings).
- **Results Saved** (in `ramulator/results/` for SPEC CPU2006 and `ramulator/results/spec2026/` for SPEC CPU2026):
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

# 2. Run full 6-policy evaluation suite and generate CSVs (outputs to results/)
python3 evaluate_policies.py

# 3. Generate publication-quality comparison charts (PNG and PDF)
python3 plot_results.py
python3 generate_separate_plots.py

# 4. Run 1D & 2D N x P parameter sweeps
python3 parameter_sweep.py
```

#### SPEC CPU2026
Because `ramulator/cputraces/spec2026_traces/*.trace` (~147 MB across 26 files) and `cpu2026-1.0.1.iso` are gitignored, you do **not** need to download the ISO or re-run Intel Pin:
1. Extract the shared `spec2026_traces/` archive so all 26 `*.trace` files sit in `ramulator/cputraces/spec2026_traces/`.
2. Compile Ramulator and run with `--suite spec2026` (all configs, CSVs, stats, and plots stay separated in `ramulator/results/spec2026/`):
```bash
cd ramulator
make -j$(nproc)

# Evaluates all 26 SPEC2026 traces across balanced 16-core mixes
python3 evaluate_policies.py --suite spec2026

# Generate separated plots in results/spec2026/
python3 plot_results.py results/spec2026
python3 generate_separate_plots.py results/spec2026 --label SPEC2026-26Bench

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
    │   ├── LPDDR5-PIM.cfg                  # 16-core, 4-channel LPDDR5-6400 configuration (pim_target_time=900000)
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
    └── results/                            # SPEC CPU2006 outputs (SPEC2026 outputs isolated in results/spec2026/)
        ├── spec2026/                       # Separated SPEC CPU2026 tables, CSVs, multi-mix logs & plots
        ├── summary_table.txt               # Plaintext summary table
        ├── compass_evaluation_metrics.csv  # Raw summary metrics CSV
        ├── per_channel_breakdown.csv       # Per-channel raw breakdown CSV
        ├── parameter_sweep_np_ratio.csv    # Parameter sweep raw CSV
        ├── parameter_sweep_2d_np.csv       # 2D (N x P) sweep raw CSV
        ├── atblc_N_timeline_ch0.csv        # Dynamic N(t) timeline log
        ├── compass_evaluation_metrics.png/.pdf # 4-panel evaluation chart
        ├── latency_and_bandwidth_comparison.png/.pdf # Split Host/PIM latency & BW chart
        ├── prea_and_qos_comparison.png/.pdf   # PREA overhead & QoS chart
        ├── fig10_parameter_sweep.png/.pdf     # Fig 10-11 parameter sweep chart
        └── atblc_N_adaptation.png/.pdf        # Dynamic N(t) timeline chart
```
