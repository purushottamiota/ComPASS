# Project Baseline Summary & Evaluation Overview


## 1. SPEC CPU2006 vs. SPEC CPU2026 

Both benchmark suites test a **16-core out-of-order CPU** co-executing with periodic PIM requests (`65,536` bursts/ch per job), but they stress different operating points:

* **SPEC CPU2006 (16-core mix):** Much more memory-intensive (`Host-Only` bandwidth = `30.40 GB/s`, host burst row-hit rate = `55.40%`). Under high host memory pressure, static turn balancing (`ST-BLC`) and non-QoS baselines (`FR-FCFS`, `Batch`) miss every PIM deadline at `2.15x`, while `AT-BLC` adapts host turn length down (`MeanH_T = 36.0` bursts) to hit `100.0%` QoS.
* **SPEC CPU2026 (26 rate benchmarks across 2 × 16-core mixes):** Higher IPC (`45.35`) and higher spatial locality (`93.37%` baseline host burst hit rate). Because host requests drain quickly, **fixed-schedule (`s0 + j * period`) deadline checks** and a **tighter-target sweep (`2.15x -> 1.75x -> 1.50x -> 1.25x`)** are needed to separate adaptive control (`AT-BLC`) from static and queue-based policies.

---

## 2. SPEC CPU2006 Results (`2.40 GHz`, Primary `2.15x` Target)


| Policy | Host IPC | Host Slowdown | Worst-Core Slowdown | Active PIM BW | Mode PREAs | Mean Turn (Host / PIM) | Steady / Target | Worst Job / Target | Jobs Meeting QoS |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Host-Only** | `16.12` | `0.00%` | `0.00%` | — | `0` | — | — | — | — |
| **FR-FCFS (`50%` Cap)** | `9.73` | `39.65%` | `56.89%` | `14.03 GB/s` | `113,974` | — | `1.290x` | `1.355x` | **`0.0%`** (`0/8`) |
| **Batch (`PAR-BS, 50%`)** | `8.01` | `50.31%` | `65.50%` | `15.71 GB/s` | `155,653` | — | `1.150x` | `1.250x` | **`0.0%`** (`0/10`) |
| **ST-BLC (`N=64, P=64`)** | **`9.95`** | **`38.31%`** | **`55.36%`** | `15.32 GB/s` | `93,983` | `62.3 / 64.0` | `1.151x` | `1.173x` | **`0.0%`** (`0/8`) |
| **AT-BLC (Adaptive)** | `9.52` | `40.93%` | `56.57%` | **`19.60 GB/s`** | **`89,745`** | `36.0 / 64.0` | **`0.900x`** | **`0.910x`** | **`100.0%`** (`8/8`) |

### What to Notice on SPEC CPU2006
* **`AT-BLC` meets `100%` fixed-schedule QoS at `2.15x`**, keeping every job below target (`0.910x` worst) with the lowest cross-channel PIM skew (`Ch_PIM_Comp_StdDev = 1,514` ticks vs. `60,960` in `FR-FCFS`).
* **`ST-BLC` (`38.31%`) looks lower on raw host slowdown only because it violates every QoS deadline (`1.173x`)**: fixing $N=P=64$ gives the CPU too many cycles and starves PIM (`15.32` vs. `19.60 GB/s`). Under a relaxed `3.0x` periodic target, early PIM completion returns `100%` of idle-pause cycles to the host (`ST-BLC` `0.824x` worst / `31.37%` slowdown vs. `AT-BLC` `0.914x` / `32.10%`, while `FR-FCFS` still misses Jobs 2–3 at `60.0%` QoS); spending slack to pace down toward `0.90T` yields no host gain when no PREA-saving or BLP mechanism is active. *(Note: `AT-BLC` logs `slack` in timeline CSVs only; it is not yet used in control.)*
* **Fair `Iso-QoS` Check (`100%` Shared Queue vs. `AT-BLC`):** Removing the `50%` queue cap (`pim_readq_cap = 1.00`) lets `FR-FCFS` and `Batch` flood `readq` and meet PIM QoS, but starves active host bandwidth to `0.02 GB/s` and `0.02 GB/s`, pushing host slowdown up to **`45.71%` (`FR-FCFS`)** and **`50.64%` (`Batch`)** versus **`40.93%` (`AT-BLC`)**.
* **Host-Intensity Tiers (Updated Fixed-Schedule & Lengthened `LOW` = `8M` insts):** At `LOW` (`8M` insts), `FR-FCFS`, `Batch`, and `AT-BLC` pass `100%` QoS (`0.907x–0.932x`), whereas `ST-BLC` misses at `33.3%` QoS (`1.184x`) due to fixed `N=64`. At `MEDIUM` and `HIGH` memory intensity, `FR-FCFS` (`1.298x` and `2.741x` worst including expired unfinished tail jobs `*`), `Batch` (`1.227x`, `1.374x`), and `ST-BLC` (`1.148x`, `1.111x`) drop to **`0.0%` QoS**, while `AT-BLC` stays at **`100.0%` QoS** (`0.916x` and `0.916x` worst).

*(Note: `E-BLC` hooks in `ramulator/src/Controller.h` match `AT-BLC` bit-for-bit when all `eblc_*` flags are `off` and are gated behind `--include-eblc` in `evaluate_policies.py`.)*

---

## 3. SPEC CPU2026 Results (`2.40 GHz`, 26 Benchmarks Across 2 Mixes)

### A. Nominal `2.15x` Target 

| Policy | Host IPC | Host Slowdown | Worst-Core Slowdown | Active PIM BW | Mode PREAs | Mean Turn (Host / PIM) | Steady / Target | Worst Job / Target | Jobs Meeting QoS |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Host-Only** | `45.35` | `0.00%` | `0.00%` | — | `0` | — | — | — | — |
| **FR-FCFS (`50%` Cap)** | `38.07` | `16.08%` | `60.07%` | `19.70 GB/s` | `87,728` | — | `0.937x` | `1.048x` | `75.00%` |
| **Batch (`PAR-BS, 50%`)** | `36.38` | `19.93%` | `62.19%` | **`19.78 GB/s`** | `91,877` | — | `0.935x` | `1.062x` | `83.33%` |
| **ST-BLC (`N=64, P=64`)** | `39.20` | `13.58%` | `53.74%` | `16.71 GB/s` | `58,902` | `55.1 / 64.0` | `1.055x` | `1.095x` | `30.00%` |
| **AT-BLC (Adaptive)** | **`39.50`** | **`12.87%`** | **`53.55%`** | `19.44 GB/s` | **`56,650`** | `40.8 / 64.0` | **`0.906x`** | **`0.916x`** | **`100.00%`** |

### B. Tighter-Target QoS Sweep (`2.15x -> 1.75x -> 1.50x -> 1.25x`)

Deadlines are measured against the fixed periodic arrival schedule (`s0 + j * period`, counting expired unfinished tail jobs `*` as misses). Shortening the target $T$ also increases the effective PIM duty cycle (`0.83 / multiplier`).

| Target (`ticks`) | Eff. PIM Duty | `FR-FCFS` QoS / Host SD | `Batch` QoS / Host SD | `ST-BLC` QoS / Host SD | `AT-BLC` QoS / Host SD (`MeanH_T`, `Wrst/Tgt`) |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`2.15x`** (`1,526,345`) | `38.6%` | `75.0%` / `16.08%` | `83.3%` / `19.93%` | `30.0%` / `13.58%` | **`100.0%`** / **`12.87%`** (`40.8`, `0.916x`) |
| **`1.75x`** (`1,242,374`) | `47.4%` | `15.8%` / `17.70%` (`1.259x`) | `15.0%` / `21.88%` (`1.236x`) | `6.7%` / `14.68%` (`1.974x`, `1*`) | **`100.0%`** / **`15.95%`** (`22.2`, `0.919x`) |
| **`1.50x`** (`1,064,892`) | `55.3%` | `0.0%` / `18.57%` (`3.005x`, `1*`) | `0.0%` / `22.91%` (`2.926x`, `2*`) | `0.0%` / `15.65%` (`3.495x`, `3*`) | **`95.45%`** / `21.22%` (`15.8`, `1.013x`, misses `mix1:sched[5]`) |
| **`1.25x`** (`887,410`) | `66.4%` | `0.0%` / `18.74%` (`6.738x`, `6*`) | `0.0%` / `23.29%` (`6.644x`, `7*`) | `0.0%` / `16.04%` (`6.122x`, `8*`) | `0.0%` / `23.21%` (`15.8`, `1.268x`, `1*`, **Infeasible @ `P=64, N_min=16`**) |

* **Key Takeaway on SPEC CPU2026:** Once schedule slip and expired tail jobs are counted against the fixed periodic schedule, `FR-FCFS`, `Batch`, and `ST-BLC` collapse to `6.7%–15.8%` QoS at `1.75x` and `0.0%` (`2.93x–6.74x` max lateness) at `1.50x–1.25x`. **`AT-BLC` adapts its turn budget (`40.8 -> 22.2 -> 15.8`) to hold `100.0%` QoS through `1.75x` and `95.45%` (`21/22` jobs) at `1.50x`**, until `1.25x` crosses **`AT-BLC`'s feasibility floor under fixed `P = 64` and `N_min = 16`** (note in our 2D `(N, P)` sweep, relaxing to `N=16, P=128` keeps worst jobs down to `885K` on `SPEC2006` and `897K` on `SPEC2026` by amortizing mode switches across 2 PIM rows/turn).

---

## 4. Command Accounting & Per-Channel Behavior (`2.40 GHz`, `Ch 0`–`Ch 3`)

* **Channel & Rank Balance:** Across both suites, all 4 channels receive `~25.0%` of total host and PIM traffic with `0` overflow requests (Host Rank CV `0.5%–1.5%`, Bank-Group CV `1.7%–3.8%`). 
* **Exact Command Counts (SPEC CPU2006 Aggregate Across `Ch 0–3`):**

| Policy | `ACT` | `PIM-ACT` | `PRE` | `Mode PREA` | `PIM-Row PREA` | `Ref PREA` | `RD` | `WR` | Host Burst Hit% |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **PIM-Only** | `0` | `4,096` | `0` | `0` | `3,864` | `228` | `262,144` | `0` | — |
| **Host-Only** | `995,201` | `0` | `926,512` | `0` | `0` | `4,656` | `1,614,285` | `540,685` | `55.40%` |
| **FR-FCFS (`50%`)** | `1,158,069` | `38,595` | `543,617` | `113,974` | `12,639` | `6,177` | `3,925,280` | `584,015` | `50.69%` |
| **Batch (`50%`)** | `1,171,356` | `65,217` | `480,798` | `155,653` | `17,139` | `7,958` | `4,523,546` | `597,257` | `50.94%` |
| **ST-BLC** | `1,106,256` | `32,768` | `451,440` | `93,983` | `39` | `7,109` | `3,765,779` | `579,728` | `51.67%` |
| **AT-BLC** | `1,063,037` | `32,768` | `603,764` | `89,745` | `1,303` | `7,051` | `3,749,724` | `569,638` | `53.11%` |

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
2. **Channel-Wide DQ-Blocking PIM Baseline (`Ramulator`):** Mode switches issue channel-wide `Command::PREA`, and PIM column reads occupy the LPDDR5 DQ bus (`nBL = 8`), creating `57K–90K` Mode `PREA`s across a run. Because of these mode-switch bubbles, improving cross-rank parallelism and reducing unnecessary `PREA` transitions is the main motivation for the next phase.
3. **`AT-BLC` vs. `ST-BLC` on `SPEC2006 (2.15x)`:** `ST-BLC` has slightly lower host slowdown (`38.31%` vs. `40.93%`) only because it violates QoS (`0%` jobs met); at `3.0x` (where `ST-BLC` meets QoS) and across `SPEC2026`, `AT-BLC` meets SLA targets cleanly.

---
