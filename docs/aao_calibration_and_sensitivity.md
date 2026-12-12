# Task #5: AAO Assumption Calibration & Sensitivity Analysis

This document fulfills **Work Plan Item #5 (Calibrate AAO assumptions)** by separating standard/measured hardware timings from assumed AAO timing overrides in [`PIMSimulator/`](../PIMSimulator/), testing the hypothesis behind the GEMV-with-AAO reproduction gap (`+6.32%` vs. `+9.65%`), and reporting a full parameter sensitivity study.

---

## 1. Hypothesis Test Result (`+6.32%` vs. `+9.65%`)

- **Hypothesis:** The GEMV-with-AAO region speedup shortfall (`+6.32%` measured vs. `+9.65%` paper target) comes from the assumed AAO timing factors (`0.5 / 0.6 / 0.6 / 0.5`) in [`src/PimActTiming.h`](../PIMSimulator/src/PimActTiming.h) and [`src/PrintMacros.cpp`](../PIMSimulator/src/PrintMacros.cpp).
- **Verdict:** **CONFIRMED (True for GEMV; False for ADD/MUL/ReLU).**
  - Varying the assumed AAO factors from `1.0` (`+3.19%`) to the minimum clamp floor `0.0` (`+11.75%`, `12,065` region cycles, FP16 bitwise `PASSED`) spans `+3.19%` to `+11.75%` and brackets the `+9.65%` paper target cleanly inside the assumed AAO range.
  - Even holding other parameters fixed, shrinking either **`AAO_TRCD_FACTOR`** (`0.50 -> 0.25`) or **`AAO_TRP_FACTOR`** (`0.50 -> 0.25`) alone lifts GEMV region speedup from `+6.32%` to **`+10.75%`** and **`+10.92%`**, whereas **`AAO_TRAS_FACTOR`** (`0.00` span) and **`AAO_TRC_FACTOR`** (`<= 0.60`) have zero sensitivity past default.
  - Conversely, running `ADD`, `MUL`, and `ReLU` at the extreme `0/0/0/0` clamp produces **`0` cycle change** (`3,087`, `6,141`, and `7,877` region cycles; `[AAO-HIST] total=0`), proving their gaps stem from memory-bank operation types and Phase/PREA structure rather than assumed AAO factors.

---

## 2. Explicit Separation: Standard vs. Measured vs. Assumed Parameters

Generated in [`PIMSimulator/results/aao_parameter_classification.csv`](../PIMSimulator/results/aao_parameter_classification.csv):

### 2.1 Standard HBM2 Device Parameters ([`ini/HBM2_samsung_2M_16B_x64.ini`](../PIMSimulator/ini/HBM2_samsung_2M_16B_x64.ini))
| Parameter | Standard Value | Role |
| :--- | :--- | :--- |
| `tRCDRD` / `tRCDWR` | `14` / `10` cycles (`ns` @ `1 GHz`) | Bank activation to RD / WR delay (`+1` under `PIM_ACT` w/o AAO) |
| `tRAS` / `tRC` / `tRP` | `33` / `47` / `14` cycles | Row active, row cycle, and precharge timings |
| `tRRDS` / `tRRDL` | `4` / `6` cycles | Different-BG / same-BG activate-to-activate |
| `tRFC` / `tREFI` | `350` / `3900` cycles | All-bank refresh cycle & refresh interval (`64`-ch HBM2 model) |
| `tCK` / `AL` | `1 ns` / `0` | Simulator HBM clock period (`1 GHz`) & additive latency |

### 2.2 Measured / Empirical Simulator Values (Direct Trace & Counter Evidence)
| Quantity | Measured Value | Evidence Source |
| :--- | :--- | :--- |
| **Mode-Switch Overhead (GEMV Baseline)** | **`351` cycles** (`351 ns`) | `parkIn` + `SB->HAB` + `HAB_PIM` + exit + `parkOut` ([`deviations.md` Sec. 7.3](./deviations.md)) |
| **GEMV Baseline Compute Region** | **`13,483` cycles** (`57,923` total) | `PIMKernelFixture.gemv_paper_4kx4k` (`first=44283, last=57765`) |
| **GEMV PIM-ACT (`AAO=0`) Region** | **`13,059` cycles** (`+3.25%`) | `PIMKernelFixture.gemv_pim_act` w/ `AAO=0` (`57,567` total; `+2.92%` re-anchored) |
| **GEMV AAO-Eligible Activations** | **`2,048` / `6,464` `PIM_ACT`s** (`optype=32`) | `[AAO-HIST]` runtime histogram (`OP_MOV_HOST_TO_RF`, default factors) |
| **Elementwise AAO Activations** | **`0`** across `ADD`, `MUL`, `ReLU` | `[AAO-HIST] total=0`; all ops read/write DRAM bank arrays |

### 2.3 Assumed AAO Model Parameters ([`src/PimActTiming.h`](../PIMSimulator/src/PimActTiming.h#L31-L50) & [`src/PrintMacros.cpp`](../PIMSimulator/src/PrintMacros.cpp#L31-L35))
Because the ComPASS MICRO 2025 paper (Sec. 4.5 & 4.7) states that register-level PIM ops (`isAAORegisterOp`) bypass bitline sensing/restoration without publishing exact cycle counts, the current simulator assumes four multiplicative factors and four minimum cycle clamps:

| Assumed Parameter | Default Factor | Resulting `GEMV` Cycles | Assumed Clamp Floor |
| :--- | :---: | :---: | :---: |
| `AAO_TRCD_FACTOR` (`tRCDRD`, `tRCDWR`) | `0.5` | `7` / `5` cycles | `max(2, ...)` |
| `AAO_TRAS_FACTOR` (`tRAS`) | `0.6` | `19` cycles | `max(4, ...)` |
| `AAO_TRC_FACTOR` (`tRC`) | `0.6` | `28` cycles | `max(6, ...)` |
| `AAO_TRP_FACTOR` (`tRP`) | `0.5` | `7` cycles | `max(2, ...)` |

---

## 3. Sensitivity Analysis Results (`GEMV 4K x 4K`)

Executed live via [`PIMSimulator/aao_sensitivity.py`](../PIMSimulator/aao_sensitivity.py) (and follow-up `0.45` boundary runs) on the rebuilt `./sim` binary. Full tabular output is saved in [`PIMSimulator/results/aao_sensitivity_matrix.csv`](../PIMSimulator/results/aao_sensitivity_matrix.csv) and plotted in [`PIMSimulator/results/aao_sensitivity_analysis.png`](../PIMSimulator/results/aao_sensitivity_analysis.png).

### 3.1 Uniform Scaling Sweep ($\alpha$ Applied Equally to `tRCD`, `tRAS`, `tRC`, `tRP`)

| Case | Effective `(tRCD, tRCDW, tRAS, tRC, tRP)` | `PIM_ACT` / `Op32` | Region Cycles | Region Speedup | Whole-Run Total (Gain) | Gap vs. `+9.65%` | FP16 Pass |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Baseline (`gemv_paper_4kx4k`) | `(14, 10, 33, 47, 14)` | `0` / `0` | `13,483` | — | `57,923` (`0.00%`) | — | `True` |
| PIM-ACT (`AAO=0`) | `(15, 11, 33, 47, 14)` | `6,400` / `0` | `13,059` | `+3.25%` | `57,567` (`+0.62%`) | `-6.40 pp` | `True` |
| Uniform $\alpha = 1.00$ | `(14, 10, 33, 47, 14)` | `6,464` / `2,112` | `13,066` | `+3.19%` | `57,574` (`+0.61%`) | `-6.46 pp` | `True` |
| Uniform $\alpha = 0.80$ | `(11, 8, 26, 37, 11)` | `6,464` / `2,048` | `12,887` | `+4.62%` | `57,395` (`+0.92%`) | `-5.03 pp` | `True` |
| Uniform $\alpha = 0.60$ | `(8, 6, 19, 28, 8)` | `6,400` / `2,048` | `12,717` | `+6.02%` | `57,225` (`+1.22%`) | `-3.63 pp` | `True` |
| **Default `(0.5, 0.6, 0.6, 0.5)`** | **`(7, 5, 19, 28, 7)`** | `6,464` / `2,048` | **`12,681`** | **`+6.32%`** | `57,189` (`+1.28%`) | **`-3.33 pp`** | `True` |
| Uniform $\alpha = 0.50$ | `(7, 5, 16, 23, 7)` | `6,464` / `2,048` | `12,681` | `+6.32%` | `57,189` (`+1.28%`) | `-3.33 pp` | `True` |
| Targeted `0.45 / 0.6 / 0.6 / 0.45` | `(6, 4, 19, 28, 6)` | — / `2,048` | `12,615` | `+6.88%` | `57,140` (`+1.37%`) | `-2.77 pp` | `True` |
| Uniform $\alpha = 0.40$ | `(5, 4, 13, 18, 5)` | `6,336` / `2,112` | **`12,166`** | **`+10.83%`** | `56,739` (`+2.09%`) | **`+1.18 pp`** | `True` |
| Uniform $\alpha = 0.35$ / `0.30` | `(4, 3, 11..9, 16..14, 4)` | `6,336` / `2,048` | `12,118` | `+11.26%` | `57,000` (`+1.62%`) | `+1.61 pp` | `True` |
| Uniform $\alpha = 0.25$ .. `0.00` | `(3..2, 2, 8..4, 11..6, 3..2)` | `6,336` / `2,048` | `12,065` | **`+11.75%`** | `56,573` (`+2.39%`) | `+2.10 pp` | `True` |

### 3.2 One-at-a-Time (OAT) Sensitivity (Varying One Parameter, Holding Others at Default `0.5/0.6/0.6/0.5`)

| Varied Parameter | Region Speedup @ `1.0` | Region Speedup @ Default | Region Speedup @ `0.25` | Region Speedup @ `0.0` | Total Span (pp) | Physical Interpretation |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`AAO_TRP_FACTOR` (`tRP`)** | `4.62%` (`14` cyc) | `6.32%` (`7` cyc) | **`10.92%`** (`3` cyc) | **`10.92%`** (`2` cyc) | **`6.30 pp`** | Dominant bottleneck: precharge turnaround stalls all `16` banks in the rank |
| **`AAO_TRCD_FACTOR` (`tRCD/W`)** | `5.11%` (`14/10` cyc) | `6.32%` (`7/5` cyc) | **`10.75%`** (`3/2` cyc) | **`10.75%`** (`2/2` cyc) | **`5.64 pp`** | Co-dominant bottleneck: shortens activation-to-transfer issue latency + avoids `128` extra `PIM_ACT`s |
| **`AAO_TRC_FACTOR` (`tRC`)** | `4.82%` (`47` cyc) | `6.32%` (`28` cyc) | `6.32%` (`11` cyc) | `6.32%` (`6` cyc) | `1.50 pp` | Hurts only when $> 28$; saturates completely below `0.6` (`tRCD + tRP` dominates) |
| **`AAO_TRAS_FACTOR` (`tRAS`)** | `6.32%` (`33` cyc) | `6.32%` (`19` cyc) | `6.32%` (`8` cyc) | `6.32%` (`4` cyc) | **`0.00 pp`** | Completely insensitive across `[0.0, 1.0]` |

*(Plus `tRCD=0.45 / tRP=0.50` and `tRCD=0.50 / tRP=0.45` each yielded `12,662` region cycles = `+6.48%`.)*

---

## 4. Key Calibration Takeaways for Paper & Baseline Documentation

1. **Step Transition at `tRCD=5 / tRP=5` (`0.45 -> 0.40`):** Moving `(tRCD, tRP)` from `(6, 6)` (`+6.88%`) to `(5, 5)` (`+10.83%`) crosses an activation/precharge pipeline boundary (and eliminates `128` extra `PIM_ACT`s: `6,464 -> 6,336`), explaining why `(0.5, 0.6, 0.6, 0.5)` lands at `+6.32%` while more aggressive bitline-bypass assumptions (`<= 0.40`, or `<= 5` cycles) exceed `+9.65%`.
2. **Keep Assumed Defaults Clearly Labeled:** Rather than reverse-fitting `(0.4, 0.4, 0.4, 0.4)` just to hit `+9.65%`, retain defaults `(0.5, 0.6, 0.6, 0.5)` explicitly tagged as **Assumed AAO Factors**, alongside the sensitivity band **`+3.19%` to `+11.75%`** (`[0.0, 1.0]`).
3. **Elementwise Kernels (`ADD`, `MUL`, `ReLU`) Under Aggressive `0/0/0/0` Clamps:** Verified identical cycles to `AAO=0` (`ADD: 3,087 / 9,468`, `MUL: 6,141 / 19,194`, `ReLU: 7,877 / 25,809`, `[AAO-HIST] total=0`).

---

## 5. Reproducibility Command

```bash
cd PIMSimulator
scons NO_LIBRARY=1 -j$(nproc)
python3 aao_sensitivity.py --workers 8
```
