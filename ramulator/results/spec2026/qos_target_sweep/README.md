# SPEC CPU2026 Tighter-Target QoS Sweep (`2.15x` to `1.25x`)

All sweep points verify `PIM-Only = 709,928` ticks (`0.2219 ms`, `Active BW = 37.81 GB/s`) and `addr_overflow_requests == 0` under `2.40 GHz / 3:4` (`translation = Random`, `srand(0)`).

> **Release-Period & Fixed-Schedule Caveat:** Under `pim_duty_cycle = 0.83`, the fixed periodic release interval is `period = round(T / 0.83)`. Tightening `T` from `2.15x` (`1,526,345` ticks) down to `1.75x` (`1,242,374`), `1.50x` (`1,064,892`), and `1.25x` (`887,410`) raises effective PIM duty (`0.83 / multiplier`) from **`38.6% -> 47.4% -> 55.3% -> 66.4%`**. Deadlines are measured against fixed nominal releases (`s0 + j * period`), counting expired unfinished tail jobs (`s0 + j * period + T <= sim_end`) as misses. Under ComPASS's fixed **`P = 64` (1 LPDDR5 row) and `N_min = 16`**, `1.25x` exceeds `AT-BLC`'s capacity ceiling, whereas relaxing the row-boundary yield condition to `P = 128` (2 PIM rows/turn) keeps worst jobs near `~897K` ticks (vs. `887,410` target) in the `N=16, P=128` sweep.

## System-Level QoS & Slowdown Summary

| Target (`PIM_Target_Ticks`, Eff. Duty) | Policy | Host Slowdown | `MeanH_T` | `Stdy/Tgt` | `Wrst/Tgt` | `P95/Tgt` | Sys `QoS%` | Ch `QoS%` | `>=99%` Iso-QoS |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `2.15x` (`1,526,345`, `38.6%`) | `frfcfs` | `16.08%` | `0.00` | `0.9365x` | `1.0483x` | `1.0444x` | **`75.00%`** | `93.75%` | `False` |
| `2.15x` (`1,526,345`, `38.6%`) | `batch` | `19.93%` | `0.00` | `0.9348x` | `1.0620x` | `1.0300x` | **`83.33%`** | `95.83%` | `False` |
| `2.15x` (`1,526,345`, `38.6%`) | `stblc` | `13.58%` | `55.11` | `1.0549x` | `1.0952x` | `1.0891x` | **`30.00%`** | `30.00%` | `False` |
| `2.15x` (`1,526,345`, `38.6%`) | `atblc` | `12.87%` | `40.81` | `0.9056x` | `0.9156x` | `0.9129x` | **`100.00%`** | `100.00%` | `True` |
| `1.75x` (`1,242,374`, `47.4%`) | `frfcfs` | `17.70%` | `0.00` | `1.1301x` | `1.2594x` | `1.2543x` | **`15.79%`** | `18.42%` | `False` |
| `1.75x` (`1,242,374`, `47.4%`) | `batch` | `21.88%` | `0.00` | `1.1270x` | `1.2360x` | `1.2258x` | **`15.00%`** | `18.75%` | `False` |
| `1.75x` (`1,242,374`, `47.4%`) | `stblc` | `14.68%` | `52.35` | `1.4050x` | `1.9735x` | `1.8709x` | **`6.67%`** | `6.67%` | `False` |
| `1.75x` (`1,242,374`, `47.4%`) | `atblc` | `15.95%` | `22.24` | `0.9054x` | `0.9189x` | `0.9113x` | **`100.00%`** | `100.00%` | `True` |
| `1.50x` (`1,064,892`, `55.3%`) | `frfcfs` | `18.57%` | `0.00` | `1.7535x` | `3.0045x` | `2.9339x` | **`0.00%`** | `0.96%` | `False` |
| `1.50x` (`1,064,892`, `55.3%`) | `batch` | `22.91%` | `0.00` | `1.6815x` | `2.9262x` | `2.8228x` | **`0.00%`** | `0.00%` | `False` |
| `1.50x` (`1,064,892`, `55.3%`) | `stblc` | `15.65%` | `51.67` | `2.0442x` | `3.4952x` | `3.3174x` | **`0.00%`** | `0.00%` | `False` |
| `1.50x` (`1,064,892`, `55.3%`) | `atblc` | `21.22%` | `15.78` | `0.9650x` | `1.0127x` | `0.9985x` | **`95.45%`** | `96.59%` | `False` |
| `1.25x` (`887,410`, `66.4%`) | `frfcfs` | `18.74%` | `0.00` | `3.4347x` | `6.7379x` | `6.2632x` | **`0.00%`** | `0.00%` | `False` |
| `1.25x` (`887,410`, `66.4%`) | `batch` | `23.29%` | `0.00` | `3.4432x` | `6.6439x` | `6.3199x` | **`0.00%`** | `0.00%` | `False` |
| `1.25x` (`887,410`, `66.4%`) | `stblc` | `16.04%` | `50.88` | `3.0520x` | `6.1219x` | `5.5618x` | **`0.00%`** | `0.00%` | `False` |
| `1.25x` (`887,410`, `66.4%`) | `atblc` | `23.21%` | `15.81` | `1.1654x` | `1.2679x` | `1.2420x` | **`0.00%`** | `0.00%` | `False` |

## Iso-QoS Host Slowdown Table (`Jobs_Meeting_QoS_Pct >= 99%`)

| Target (Eff. Duty) | `FR-FCFS` Sys `QoS%` | `Batch` Sys `QoS%` | `ST-BLC` Sys `QoS%` | `AT-BLC` Sys `QoS%` | Policies Meeting `>= 99%` QoS | Lowest-Slowdown Baseline Policy @ Iso-QoS |
| :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| `2.15x` (`38.6%`) | `75.00%` | `83.33%` | `30.00%` | **`100.00%`** | atblc=12.87% (100.0%) | **`atblc (12.87%)`** |
| `1.75x` (`47.4%`) | `15.79%` | `15.00%` | `6.67%` | **`100.00%`** | atblc=15.95% (100.0%) | **`atblc (15.95%)`** |
| `1.50x` (`55.3%`) | `0.00%` | `0.00%` | `0.00%` | **`95.45%`** | None (all policies < 99% fixed-schedule QoS under P=64, N_min=16) | **`INFEASIBLE @ P=64 (<99% for all)`** |
| `1.25x` (`66.4%`) | `0.00%` | `0.00%` | `0.00%` | **`0.00%`** | None (all policies < 99% fixed-schedule QoS under P=64, N_min=16) | **`INFEASIBLE @ P=64 (<99% for all)`** |
