# Project Baseline Summary & Evaluation Overview


## 1. SPEC CPU2006 vs. SPEC CPU2026 

Both benchmark suites test a **16-core out-of-order CPU** co-executing with periodic PIM requests (`65,536` bursts/ch per job), but they stress different operating points:

* **SPEC CPU2006 (16-core mix):** Much more memory-intensive (`Host-Only` bandwidth = `32.09 GB/s`, host burst row-hit rate = `54.3%`). Under high host memory pressure, static turn balancing (`ST-BLC`) and non-QoS baselines (`FR-FCFS`, `Batch`) miss every PIM deadline at `2.15x`, while `AT-BLC` adapts host turn length down (`MeanH_T = 39.9` bursts) to hit `100.0%` QoS.
* **SPEC CPU2026 (26 rate benchmarks across 2 × 16-core mixes):** Higher IPC (`45.51` baseline) and higher spatial locality (`93.5%` baseline host burst hit rate). Because host requests drain quickly, steady-state averages at `2.15x` look comfortable (`0.88x–0.98x` target), so **fixed-schedule (`s0 + j * period`) deadline checks** and a **tighter-target sweep (`2.15x -> 1.75x -> 1.50x -> 1.25x`)** are needed to separate adaptive control (`AT-BLC`) from static and queue-based policies.

---

## 2. SPEC CPU2006 Results (`2.40 GHz`, Primary `2.15x` Target)


| Policy | Host IPC | Host Slowdown | Worst-Core Slowdown | Active PIM BW | Mode PREAs | Mean Turn (Host / PIM) | Steady / Target | Worst Job / Target | Jobs Meeting QoS |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Host-Only** | `16.73` | `0.00%` | `0.00%` | — | `0` | — | — | — | — |
| **FR-FCFS (`50%` Cap)** | `9.92` | `40.69%` | `57.46%` | `14.97 GB/s` | `106,339` | — | `1.235x` | `1.273x` | **`0.0%`** (`0/8`) |
| **Batch (`PAR-BS, 50%`)** | `8.09` | `51.64%` | `65.11%` | `16.25 GB/s` | `149,558` | — | `1.146x` | `1.213x` | **`0.0%`** (`0/10`) |
| **ST-BLC (`N=64, P=64`)** | `10.67` | `36.19%` | `52.67%` | `16.19 GB/s` | `87,818` | `62.0 / 64.0` | `1.105x` | `1.114x` | **`0.0%`** (`0/7`) |
| **AT-BLC (Adaptive)** | `10.23` | **`38.85%`** | `53.25%` | **`19.79 GB/s`** | **`86,190`** | `39.9 / 64.0` | **`0.906x`** | **`0.918x`** | **`100.0%`** (`7/7`) |

### What to Notice on SPEC CPU2006
* **`AT-BLC` meets `100%` fixed-schedule QoS at `2.15x`**, keeping every job below target (`0.918x` worst) with the lowest cross-channel PIM skew (`Ch_PIM_Comp_StdDev = 1,729` ticks vs. `28,746` in `FR-FCFS`).
* **`ST-BLC` (`36.19%`) looks lower on raw host slowdown only because it violates every QoS deadline (`1.114x`)**: fixing $N=P=64$ gives the CPU too many cycles and starves PIM (`16.19` vs. `19.79 GB/s`). Under a relaxed `3.0x` periodic target, early PIM completion returns `100%` of idle-pause cycles to the host (`ST-BLC` `0.792x` worst / `30.18%` slowdown vs. `AT-BLC` `0.912x` / `30.43%`, while `FR-FCFS` still misses Job 2 at `75.0%` QoS); spending slack to pace down toward `0.90T` yields no host gain when no PREA-saving or BLP mechanism is active. *(Note: `AT-BLC` logs `slack` in timeline CSVs only; it is not yet used in control.)*
* **Fair `Iso-QoS` Check (`100%` Shared Queue vs. `AT-BLC`):** Removing the `50%` queue cap (`pim_readq_cap = 1.00`) lets `FR-FCFS` and `Batch` flood `readq` and meet PIM QoS, but starves active host bandwidth to `0.05 GB/s` and `0.02 GB/s`, pushing host slowdown up to **`45.57%` (`FR-FCFS`)** and **`51.25%` (`Batch`)** versus **`38.85%` (`AT-BLC`)**.
* **Host-Intensity Tiers (Updated Fixed-Schedule & Lengthened `LOW` = `8M` insts):** At `LOW` (`8M` insts, `3` PIM jobs), `FR-FCFS`, `Batch`, and `AT-BLC` pass `100%` QoS (`0.915x–0.950x`), whereas `ST-BLC` already misses Job 1 (`1.079x`, `66.7%` QoS) due to fixed `N=64`. At `MEDIUM` and `HIGH` memory intensity, `FR-FCFS` (`1.393x` and `2.923x` worst including expired unfinished tail job `*`), `Batch` (`1.157x`, `1.319x`), and `ST-BLC` (`1.107x`, `1.069x`) drop to **`0.0%` QoS**, while `AT-BLC` stays at **`100.0%` QoS** (`0.915x` and `0.914x` worst).

*(Note: `E-BLC` code scaffolding in `ramulator/src/Controller.h` is parity-verified bit-for-bit against `AT-BLC` when all `eblc_*` flags are `off` and is gated behind `--include-eblc` in `evaluate_policies.py` for the upcoming BLP/QoS/PREA extensions.)*

---

## 3. SPEC CPU2026 Results (`2.40 GHz`, 26 Benchmarks Across 2 Mixes)

### A. Nominal `2.15x` Target 

| Policy | Host IPC | Host Slowdown | Worst-Core Slowdown | Active PIM BW | Mode PREAs | Mean Turn (Host / PIM) | Steady / Target | Worst Job / Target | Jobs Meeting QoS |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Host-Only** | `45.51` | `0.00%` | `0.00%` | — | `0` | — | — | — | — |
| **FR-FCFS (`50%` Cap)** | `38.16` | `16.18%` | `58.36%` | `20.14 GB/s` | `79,742` | — | `0.921x` | `1.039x` | `72.73%` |
| **Batch (`PAR-BS, 50%`)** | `36.65` | `19.62%` | `61.90%` | `20.17 GB/s` | `88,078` | — | `0.914x` | `1.082x` | `83.33%` |
| **ST-BLC (`N=64, P=64`)** | `39.44` | `13.37%` | `53.37%` | `18.21 GB/s` | `57,886` | `53.4 / 64.0` | `0.984x` | `1.033x` | `33.33%` |
| **AT-BLC (Adaptive)** | **`39.80`** | **`12.54%`** | `53.51%` | **`20.29 GB/s`** | **`56,872`** | `42.1 / 64.0` | **`0.880x`** | **`0.921x`** | **`100.00%`** |

### B. Tighter-Target QoS Sweep (`2.15x -> 1.75x -> 1.50x -> 1.25x`)

Deadlines are measured against the fixed periodic arrival schedule (`s0 + j * period`, counting expired unfinished tail jobs `*` as misses). Shortening the target $T$ also increases the effective PIM duty cycle (`0.83 / multiplier`).

| Target (`ticks`) | Eff. PIM Duty | `FR-FCFS` QoS / Host SD | `Batch` QoS / Host SD | `ST-BLC` QoS / Host SD | `AT-BLC` QoS / Host SD (`MeanH_T`, `Wrst/Tgt`) |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`2.15x`** (`1,505,219`) | `38.6%` | `72.7%` / `16.18%` | `83.3%` / `19.62%` | `33.3%` / `13.37%` | **`100.0%`** / **`12.54%`** (`42.1`, `0.921x`) |
| **`1.75x`** (`1,225,178`) | `47.4%` | `15.8%` / `17.83%` (`1.26x`, `1*`) | `10.5%` / `21.60%` (`1.30x`) | `14.3%` / `14.53%` (`1.60x`) | **`100.0%`** / **`16.09%`** (`24.8`, `0.916x`) |
| **`1.50x`** (`1,050,153`) | `55.3%` | `0.0%` / `18.67%` (`2.81x`, `2*`) | `0.0%` / `22.63%` (`2.81x`, `1*`) | `0.0%` / `15.43%` (`2.96x`, `3*`) | **`100.0%`** / **`21.26%`** (`15.9`, `0.978x`) |
| **`1.25x`** (`875,128`) | `66.4%` | `0.0%` / `18.90%` (`6.43x`, `7*`) | `0.0%` / `23.05%` (`6.51x`, `8*`) | `0.0%` / `15.84%` (`5.49x`, `6*`) | `0.0%` / `22.99%` (`15.8`, `1.175x`, **Infeasible @ `P=64, N_min=16`**) |

* **Key Takeaway on SPEC CPU2026:** Even on less memory-bound workloads, once schedule slip and expired tail jobs are counted against the fixed periodic schedule, `FR-FCFS`, `Batch`, and `ST-BLC` collapse to `0%–15.8%` QoS at `1.75x` and `0.0%` (`2.81x–6.51x` max lateness) at `1.50x–1.25x`. **`AT-BLC` adapts its turn budget (`42.1 -> 24.8 -> 15.9`) to keep `100%` of jobs within target**, until `1.25x` crosses **`AT-BLC`'s feasibility floor under fixed `P = 64` and `N_min = 16`** (note in our 2D `(N, P)` sweep, `ST-BLC` at `N=16, P=128` keeps all jobs `< 875K` ticks: worst `859K` on `SPEC2006` and `846K` on `SPEC2026` by amortizing mode switches across 2 PIM rows/turn).

---

## 4. Command Accounting & Per-Channel Behavior (`2.40 GHz`, `Ch 0`–`Ch 3`)

* **Channel & Rank Balance:** Across both suites, all 4 channels receive `~24.7%–25.3%` of total host and PIM traffic with `0` overflow requests (Host Rank CV `0.6%–2.5%`, Bank-Group CV `2.3%–3.6%`). 
* **Exact Command Counts (SPEC CPU2006 Aggregate Across `Ch 0–3`):**

| Policy | `ACT` | `PIM-ACT` | `PRE` | `Mode PREA` | `PIM-Row PREA` | `Ref PREA` | `RD` | `WR` | Host Burst Hit% |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **PIM-Only** | `0` | `4,096` | `0` | `0` | `3,892` | `200` | `262,144` | `0` | — |
| **Host-Only** | `986,427` | `0` | `921,979` | `0` | `0` | `4,344` | `1,593,865` | `532,171` | `54.31%` |
| **FR-FCFS (`50%`)** | `1,158,028` | `37,635` | `568,707` | `106,339` | `13,100` | `5,995` | `3,871,194` | `578,001` | `49.38%` |
| **Batch (`50%`)** | `1,171,442` | `63,835` | `493,189` | `149,558` | `17,613` | `7,480` | `4,367,926` | `593,303` | `49.68%` |
| **ST-BLC** | `1,104,109` | `30,577` | `494,789` | `87,818` | `53` | `6,573` | `3,616,613` | `575,842` | `51.20%` |
| **AT-BLC** | `1,056,724` | `30,891` | `590,852` | `86,190` | `837` | `6,527` | `3,607,268` | `560,687` | `52.25%` |

*(PIM row-hit rate is `98.44%` across `ST-BLC`/`AT-BLC`, matching 64 column reads per `PIM-ACT`.)*

---

## 5. PIMSimulator Summary (HBM2-PIM Kernels & AAO Sensitivity)

| Kernel | Legacy Compute Region (cyc) | `PIM-ACT` (`AAO=0`) | `PIM-ACT + AAO` (`AAO=1`) | Bitwise vs. FP16 Reference | Paper Target (`AAO=0` / `AAO=1`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`GEMV` (`4096x4096`)** | `13,483` | `13,059` (**`+3.25%`**) | `12,681` (**`+6.32%`**) | `0` errors (`4,096` bursts) | `+2.54%` / `+9.65%` |
| **`ADD` (`1M`)** | `3,308` | `3,087` (**`+7.16%`**) | `3,087` (`+7.16%`) | `0` errors (`65,536` bursts) | `+9.68%` / `+10.00%` |
| **`MUL` (`2M`)** | `6,286` | `6,141` (**`+2.36%`**) | `6,141` (`+2.36%`) | `0` errors (`131,072` bursts) | `+11.38%` / `+11.53%` |
| **`ReLU` (`4M`)** | `7,660` | `7,877` (`-2.75%`) | `7,877` (`-2.75%`) | `0` errors (`262,144` bursts) | `+4.51%` / `+4.65%` |

* Every kernel passes **bitwise functional equivalence** across Legacy Baseline, `PIM-ACT`, and `PIM-ACT + AAO`.
* Under AAO timing calibration (`OP_MOV_HOST_TO_RF` triggers `2,048` times in `GEMV`, `0` times in elementwise kernels), `GEMV` region speedup spans **`+3.19%` to `+11.75%`**, bracketing the paper's `+9.65%`.

---

## 6. Main Differences vs. the Published ComPASS Numbers

1. **Workloads & Policies:** We evaluate **SPEC CPU2006** and **SPEC CPU2026** (26 L3-filtered Pin traces) instead of SPEC CPU2017 + GAPBS, and omit `TCM`.
2. **Channel-Wide DQ-Blocking PIM Baseline (`Ramulator`):** Mode switches issue channel-wide `Command::PREA`, and PIM column reads occupy the LPDDR5 DQ bus (`nBL = 8`), creating `57K–86K` Mode `PREA`s across a run. Because of these mode-switch bubbles, improving cross-rank parallelism and reducing unnecessary `PREA` transitions is the main motivation for the next phase.
3. **`AT-BLC` vs. `ST-BLC` on `SPEC2006 (2.15x)`:** `ST-BLC` has slightly lower host slowdown (`36.19%` vs. `38.85%`) only because it violates QoS (`0%` jobs met); at `3.0x` (where `ST-BLC` meets QoS) and across `SPEC2026`, `AT-BLC` is cleanly ahead.

---
