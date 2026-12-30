# Task A1.1 Calibration & Kernel DRAM Signature Summary (`hetero-pim`)

Branch: `hetero-pim` (branched from `main` at `4e584cc0`).

## 1. Ramulator Standalone LPDDR5-6400 `PIM-Only` Size Scaling

Measured directly via `ramulator/ramulator` with `pim = true`, `pim_only = on`, `pim_scope = channel`, `scheduling_policy = FR-FCFS`, `LPDDR5_6400` (`4 ch x 2 ranks x 16 banks`, `tWCK = 0.3125 ns`), and near-idle host trace (`1000000000 0`). All counts below are 4-channel totals unless noted per channel.

| Size / Kernel | Reqs / Ch | Total CAS (`RD` / `WR`) | `RD:WR` | `PIM_ACT` (4-ch / per-ch) | `PIM_Row_PREA` | `Refresh_PREA` | `Mode_PREA` | `RBHR` (%) | Measured `PIM-Only` Ticks (WCK) | Ratio vs `GEMV 1.0x` |
|---|---:|---|---:|---|---:|---:|---:|---:|---:|---:|
| `GEMV 0.5x` | `32,768` | `131,072` / `0` | `inf` | `2,048` (`512/ch`) | `1,932` | `112` | `0` | `98.44%` | **`354,653`** (`110.83 us`) | `0.49956x` |
| `GEMV 1.0x` (ref) | `65,536` | `262,144` / `0` | `inf` | `4,096` (`1,024/ch`) | `3,864` | `228` | `0` | `98.44%` | **`709,928`** (`221.85 us`) | `1.00000x` |
| `GEMV 1.5x` | `98,304` | `393,216` / `0` | `inf` | `6,144` (`1,536/ch`) | `5,800` | `340` | `0` | `98.44%` | **`1,064,530`** (`332.67 us`) | `1.49949x` |
| `ADD 0.5x` (`8R+8R+8W`) | `32,768` | `87,392` / `43,680` | `2.001:1` | `16,384` (`4,096/ch`) | `16,072` | — | `0` | `87.50%` | **`983,950`** (`307.48 us`) | `1.38599x` |
| `ADD 1.0x` (`8R+8R+8W`) | `65,536` | `174,784` / `87,360` | `2.001:1` | `32,768` (`8,192/ch`) | `32,144` | — | `0` | `87.50%` | **`1,966,391`** (`614.50 us`) | `2.76985x` |
| `MUL 1.0x` (`8R+8R+8W`) | `65,536` | `174,784` / `87,360` | `2.001:1` | `32,768` (`8,192/ch`) | `32,144` | — | `0` | `87.50%` | **`1,966,391`** (`614.50 us`) | `2.76985x` |
| `ReLU 0.5x` (`8R+8W`) | `32,768` | `65,536` / `65,536` | `1.000:1` | `16,384` (`4,096/ch`) | `16,036` | — | `0` | `87.50%` | **`1,076,922`** (`336.54 us`) | `1.51695x` |
| `ReLU 1.0x` (`8R+8W`) | `65,536` | `131,072` / `131,072` | `1.000:1` | `32,768` (`8,192/ch`) | `32,076` | — | `0` | `87.50%` | **`2,151,963`** (`672.49 us`) | `3.03124x` |

- Note on `1.0x`: Matches frozen `main` (`709,928` ticks) bit-for-bit.
- Note on scaling: `0.5x` is `-311` ticks below exact linear `0.5 * 709,928 = 354,964`, and `1.5x` is `-362` ticks below exact linear `1.5 * 709,928 = 1,064,892`, due to discrete refresh alignment (`57` refreshes/ch at `1.0x` vs `28` at `0.5x` and `85` at `1.5x`).

## 2. `PIMSimulator` Kernel DRAM Signatures (`GEMV`, `ADD`, `MUL`, `ReLU`)

Measured directly via `PIMSimulator/sim` (64-channel HBM2-PIM) in both `PIM-ACT` (`AAO=0` & `AAO=1`) and standard HBM-PIM baseline modes.

### 2A. Active PIM Compute Region (`phase=region`, `PIM-ACT`, `AAO=0`)
| Kernel | Dims | Region Cycles | `RD` | `WR` | `RD:WR` | `PIM_ACT` | `PMPRE` | Bursts / `PIM_ACT` | Region `RBHR%` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`GEMV`** | `4096x4096` | `13,059` (`12,681` AAO=1) | `131,072` | `16,896` | **`7.76 : 1`** (`88.6% RD / 11.4% WR`) | `6,400` (`6,464` AAO=1) | `6,336` (`6,400` AAO=1) | `23.12` | **`95.67%`** |
| **`ADD`** | `1M` | `3,087` | `16,384` | `8,192` | **`2.00 : 1`** (`66.7% RD / 33.3% WR`) | `3,136` | `3,072` | `7.84` | **`87.24%`** |
| **`MUL`** | `2M` | `6,141` | `32,768` | `16,384` | **`2.00 : 1`** (`66.7% RD / 33.3% WR`) | `6,208` | `6,144` | `7.92` | **`87.37%`** |
| **`ReLU`** | `4M` | `7,877` | `32,768` | `32,768` | **`1.00 : 1`** (`50.0% RD / 50.0% WR`) | `8,256` | `8,192` | `7.94` | **`87.40%`** |

### 2B. Whole-Run Counts (`preload + region + readback`, `PIM-ACT` `AAO=0` & Baseline)
- **`GEMV` (`PIM-ACT` `AAO=0`):** `total_cycles = 57,567`, `#ACT = 33,984`, `#PIM_ACT = 6,400`, `#PRE = 40,384`, `#RD = 135,168`, `#WR = 1,065,472` (`Baseline`: `57,923` cyc, `#ACT=42,944`, `#RD=137,216`, `#WR=1,066,048`; region `#RD=133,120`, `#WR=17,536`, `ACT=9,152`).
- **`ADD` (`PIM-ACT` `AAO=0`):** `total_cycles = 9,468`, `#ACT = 28,608`, `#PIM_ACT = 3,136`, `#PRE = 31,744`, `#RD = 81,920`, `#WR = 139,264` (`Baseline`: `9,626` cyc, `#ACT=34,304`, `#RD=83,968`, `#WR=139,840`; region `#RD=18,432`, `#WR=8,768`, `ACT=5,888`).
- **`MUL` (`PIM-ACT` `AAO=0`):** `total_cycles = 19,194`, `#ACT = 58,368`, `#PIM_ACT = 6,208`, `#PRE = 64,576`, `#RD = 163,840`, `#WR = 278,528` (`Baseline`: `19,280` cyc, `#ACT=67,264`, `#RD=165,888`, `#WR=279,104`; region `#RD=34,816`, `#WR=16,960`, `ACT=9,088`).
- **`ReLU` (`PIM-ACT` `AAO=0`):** `total_cycles = 25,809`, `#ACT = 64,384`, `#PIM_ACT = 8,256`, `#PRE = 72,640`, `#RD = 294,912`, `#WR = 294,912` (`Baseline`: `25,131` cyc, `#ACT=74,432`, `#RD=296,960`, `#WR=295,488`; region `#RD=34,816`, `#WR=33,344`, `ACT=11,136`).

## 3. Implications for Task A1.2 & Group 4 (`Kernel Hetero`)

1. **`ReLU` is the most distinct non-GEMV profile (`Alt-A`):** Symmetric **`1:1` RD:WR** (`50%` writes) with low row locality (`~8` bursts/`PIM_ACT`, `87.40%` RBHR vs `GEMV`'s `95.67%`).
2. **`ADD` and `MUL` share an identical `2:1` DRAM access pattern (`Alt-B`):** Both call `computeAddOrMulPIMACT()` (`2` bank reads + `1` bank write per 8-burst GRF tile -> `RD:WR = 2.00:1`, `~87.3%` RBHR), differing only in tensor dimension (`1M` vs `2M`).
3. **3 distinct LPDDR5-6400 `PIMRequestGenerator` kernel templates for A1.2:**
   - **`GEMV`:** Read-dominant (`RD`-only or `8:1` / `7.76:1` `RD:WR`), long row stride (`64` bursts/row, `98.44%` RBHR).
   - **`ADD` / `MUL` (Binary Eltwise):** `2:1` `RD:WR` pattern (`2R + 1W`), shorter row-burst locality (`~8–16` bursts/row switch -> higher `PIM_ACT` and `PREA` density + `RD<->WR` bus turnarounds).
   - **`ReLU` (Unary Eltwise):** `1:1` `RD:WR` pattern (`1R + 1W`), short row-burst locality (`~8–16` bursts/row switch + frequent `RD<->WR` turnarounds).
