# SPEC CPU2026 Tighter-Target QoS Sweep (`2.15x` to `1.25x`)

All sweep points verify `PIM-Only = 700,102` ticks (`0.2188 ms`, `Active BW = 38.34 GB/s`) and `addr_overflow_requests == 0` under `2.40 GHz / 3:4` (`translation = Random`, `srand(0)`).

> **Release-Period & Fixed-Schedule Caveat:** Under `pim_duty_cycle = 0.83`, the fixed periodic release interval is `period = round(T / 0.83)`. Tightening `T` from `2.15x` (`1,505,219` ticks) down to `1.75x` (`1,225,178`), `1.50x` (`1,050,153`), and `1.25x` (`875,128`) raises effective PIM duty (`0.83 / multiplier`) from **`38.6% -> 47.4% -> 55.3% -> 66.4%`**. Deadlines are measured against fixed nominal releases (`s0 + j * period`), counting expired unfinished tail jobs (`s0 + j * period + T <= sim_end`) as misses (`6.43x` on `FR-FCFS` and `5.49x` on `ST-BLC` at `1.25x` due to queue slippage). Under ComPASS's fixed **`P = 64` (1 LPDDR5 row) and `N_min = 16`**, `1.25x` exceeds `AT-BLC`'s capacity ceiling (`Worst = 1.175x`), whereas relaxing the row-boundary yield condition to `P = 128` (2 PIM rows/turn) can reach `846K` (`< 875K`).

## System-Level QoS & Slowdown Summary

| Target (`PIM_Target_Ticks`, Eff. Duty) | Policy | Host Slowdown | `MeanH_T` | `Stdy/Tgt` | `Wrst/Tgt` | `P95/Tgt` | Sys `QoS%` | Ch `QoS%` | `>=99%` Iso-QoS |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `2.15x` (`1,505,219`, `38.6%`) | `frfcfs` | `16.18%` | `0.00` | `0.9207x` | `1.0395x` | `1.0276x` | **`72.73%`** | `93.18%` | `False` |
| `2.15x` (`1,505,219`, `38.6%`) | `batch` | `19.62%` | `0.00` | `0.9140x` | `1.0822x` | `1.0375x` | **`83.33%`** | `95.83%` | `False` |
| `2.15x` (`1,505,219`, `38.6%`) | `stblc` | `13.37%` | `53.35` | `0.9840x` | `1.0331x` | `1.0323x` | **`33.33%`** | `33.33%` | `False` |
| `2.15x` (`1,505,219`, `38.6%`) | `atblc` | `12.54%` | `42.08` | `0.8800x` | `0.9206x` | `0.9161x` | **`100.00%`** | `100.00%` | `True` |
| `1.75x` (`1,225,178`, `47.4%`) | `frfcfs` | `17.83%` | `0.00` | `1.1247x` | `1.2626x` | `1.2610x` | **`15.79%`** | `23.68%` | `False` |
| `1.75x` (`1,225,178`, `47.4%`) | `batch` | `21.60%` | `0.00` | `1.1379x` | `1.3017x` | `1.2922x` | **`10.53%`** | `17.11%` | `False` |
| `1.75x` (`1,225,178`, `47.4%`) | `stblc` | `14.53%` | `52.31` | `1.2663x` | `1.6042x` | `1.5486x` | **`14.29%`** | `14.29%` | `False` |
| `1.75x` (`1,225,178`, `47.4%`) | `atblc` | `16.09%` | `24.81` | `0.8972x` | `0.9158x` | `0.9107x` | **`100.00%`** | `100.00%` | `True` |
| `1.50x` (`1,050,153`, `55.3%`) | `frfcfs` | `18.67%` | `0.00` | `1.6468x` | `2.8089x` | `2.7321x` | **`0.00%`** | `0.00%` | `False` |
| `1.50x` (`1,050,153`, `55.3%`) | `batch` | `22.63%` | `0.00` | `1.6829x` | `2.8119x` | `2.7388x` | **`0.00%`** | `0.00%` | `False` |
| `1.50x` (`1,050,153`, `55.3%`) | `stblc` | `15.43%` | `51.97` | `1.8927x` | `2.9649x` | `2.9258x` | **`0.00%`** | `0.00%` | `False` |
| `1.50x` (`1,050,153`, `55.3%`) | `atblc` | `21.26%` | `15.88` | `0.9484x` | `0.9782x` | `0.9757x` | **`100.00%`** | `100.00%` | `True` |
| `1.25x` (`875,128`, `66.4%`) | `frfcfs` | `18.90%` | `0.00` | `3.3118x` | `6.4271x` | `6.0437x` | **`0.00%`** | `0.00%` | `False` |
| `1.25x` (`875,128`, `66.4%`) | `batch` | `23.05%` | `0.00` | `3.3104x` | `6.5069x` | `6.0722x` | **`0.00%`** | `0.00%` | `False` |
| `1.25x` (`875,128`, `66.4%`) | `stblc` | `15.84%` | `51.11` | `2.9515x` | `5.4856x` | `5.1859x` | **`0.00%`** | `0.00%` | `False` |
| `1.25x` (`875,128`, `66.4%`) | `atblc` | `22.99%` | `15.82` | `1.1351x` | `1.1753x` | `1.1698x` | **`0.00%`** | `0.00%` | `False` |

## Iso-QoS Host Slowdown Table (`Jobs_Meeting_QoS_Pct >= 99%`)

| Target (Eff. Duty) | `FR-FCFS` Sys `QoS%` | `Batch` Sys `QoS%` | `ST-BLC` Sys `QoS%` | `AT-BLC` Sys `QoS%` | Policies Meeting `>= 99%` QoS | Lowest-Slowdown Section 3 Policy @ Iso-QoS |
| :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| `2.15x` (`38.6%`) | `72.73%` | `83.33%` | `33.33%` | **`100.00%`** | atblc=12.54% (100.0%) | **`atblc (12.54%)`** |
| `1.75x` (`47.4%`) | `15.79%` | `10.53%` | `14.29%` | **`100.00%`** | atblc=16.09% (100.0%) | **`atblc (16.09%)`** |
| `1.50x` (`55.3%`) | `0.00%` | `0.00%` | `0.00%` | **`100.00%`** | atblc=21.26% (100.0%) | **`atblc (21.26%)`** |
| `1.25x` (`66.4%`) | `0.00%` | `0.00%` | `0.00%` | **`0.00%`** | None (all policies < 99% fixed-schedule QoS under P=64, N_min=16) | **`INFEASIBLE @ P=64 (<99% for all)`** |
