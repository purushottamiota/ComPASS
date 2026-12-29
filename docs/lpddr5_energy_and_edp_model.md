# LPDDR5 Analytical Energy & EDP Model (`E-BLC`)

This document records the exact parameters, analytical equations, datasheet proxy disclosures, sensitivity bounds (`k_PREA`, `tRFCab`, and rank `active_cycles`), and 3-seed results used for the **LPDDR5 DRAM Energy and Energy–Delay Product (EDP)** evaluation (`§6.7` in [`main.tex`](../overleaf_pkg/main.tex)) on branch `hetero`.

---

## 1. Simulated Topology vs. Public Datasheet Proxy

Simulated DRAM timings match [`LPDDR5.h`](../ramulator/src/LPDDR5.h) and [`LPDDR5.cpp`](../ramulator/src/LPDDR5.cpp):
- **Simulated Organization:** `LPDDR5_8Gb_x16`, `4` channels × `2` ranks/channel = **`8` ×16 dies** (`8 GiB` total), `16` banks/rank (`4 × 4` bank groups), `2 KB` row buffer (`64 × 32 B` BL16 bursts).
- **Simulated Timings (`LPDDR5-6400`, JESD209-5C):**
  - `tWCK = 0.3125 ns` (`3200 MHz` WCK; `800 MHz` CK `4:1` ratio)
  - `nRAS = 136 WCK` (`42.50 ns`), `nRPpb = 60 WCK` (`18.75 ns`), `nRPab = 68 WCK` (`21.25 ns`), `nRC = 196 WCK` (`61.25 ns`)
  - `nRFCab = 672 WCK` (`210.0 ns` for `8 Gb`), `nREFI = 12,480 WCK` (`3.90 us`)
- **Public Datasheet Power Proxy (`Micron Y4BM`, CCM005-1974498342-136, Rev. D, Aug. 2022):** Because JESD209-5C specifies timings and rails without manufacturer `I_DD` current limits, we parameterize single-die `I_DD` currents from **Micron Y4BM Table 8 (`12 Gb x16, 7500 Mb/s, WT` single-die maximum `I_DD`, with `I_DD4RQ` typical reference at `5 pF`, `40 ohm`, `25 °C`)**. To keep physical `CV^2 f` burst energy consistent with the datasheet's test rate, CAS read/write burst energy uses the datasheet's native burst window **`tBL_7500 = 16 / 7.5 = 2.1333 ns`** (rather than `2.50 ns`), and Section 4 explicitly evaluates sensitivity to switching `tRFCab` from the simulated `8 Gb` `210 ns` to Y4BM Table 4's native `12 Gb` `280 ns`.

---

## 2. Micron Y4BM (`x16, 7500 Mb/s, WT`) Currents & Die Powers

Using nominal voltage rails (`VDD1 = 1.80 V`, `VDD2H = 1.05 V`, `VDD2L = 0.90 V`, `VDDQ = 0.50 V`):

| Symbol | `VDD1` (`1.80 V`) | `VDD2H` (`1.05 V`) | `VDD2L` (`0.90 V`) | `VDDQ` (`0.50 V`) | Power Symbol (`mW/die`) | Description |
|---|---:|---:|---:|---:|---:|---|
| **`I_DD2N`** | `1.50 mA` | `16.00 mA` | `0.20 mA` | `0.60 mA` | `P_IDD2N = 19.980` | All-bank precharge standby |
| **`I_DD3N`** | `1.70 mA` | `21.00 mA` | `0.20 mA` | `0.60 mA` | `P_IDD3N = 25.590` | Active standby ($\ge 1$ bank open) |
| **`I_DD0`** | `4.50 mA` | `28.00 mA` | `0.20 mA` | `0.60 mA` | `P_IDD0 = 37.980` | 1-bank Activate–Precharge |
| **`I_DD4R`** *(core)* | `11.00 mA` | `425.00 mA` | `0.20 mA` | — | `P_IDD4R,core = 466.230` | Continuous burst read (array + periphery) |
| **`I_DD4RQ`** *(I/O, typ. ref.)* | — | — | — | `116.00 mA` | `P_IDD4R,io = 58.000` | External DQ read burst (`+57.700 mW` delta over `0.60 mA` DQ stby) |
| **`I_DD4W`** *(core)* | `10.00 mA` | `280.00 mA` | `0.20 mA` | — | `P_IDD4W,core = 312.180` | Continuous burst write (DRAM array + periphery) |
| **`I_DD5`** (`REFab`) | `17.00 mA` | `115.00 mA` | `0.20 mA` | `0.60 mA` | `P_IDD5 = 151.830` | All-bank refresh peak (`REFab`) |
| **`I_DD5AB`** *(avg check)* | `2.50 mA` | `24.00 mA` | `0.20 mA` | `0.60 mA` | `P_IDD5AB = 30.180` | All-bank refresh `tREFI`-averaged standby |

### Derived Incremental Unit Energies (DRAMPower Differential Formulation)
Following DRAMPower's differential energy formulation (`Chandrasekar et al., DSD 2011`):
- **Host 1-bank `ACT`:** `E_ACT_1B = (P_IDD0 - P_IDD3N) * tRAS = (37.980 - 25.590) mW * 42.50 ns = 0.5266 nJ`
- **1-bank `PRE`:** `E_PRE_1B = (P_IDD0 - P_IDD2N) * tRPpb = (37.980 - 19.980) mW * 18.75 ns = 0.3375 nJ`
- **Multi-bank `PIM-ACT` (`16` banks in target rank):** `16 × VDD2H` bank array activation (`16 × 1.05 V × (28 - 21) mA`) + `1 × VDD1` shared row pre-decoder (`1.80 V × (4.5 - 1.7) mA`) over `tRAS = 42.50 ns` = **`5.2122 nJ`**
- **Rank `PREA` (mode-switch / refresh `PREA`):** `E_PREA = k_PREA * E_PRE_1B` with **`k_PREA = 4` (`1.3500 nJ`)** as a **conservative nominal value** (relative to closing all `16` banks on `PIM->Host` transitions, while `Host->PIM` `PREA` closes `0–16` open host banks), bounded via `k_PREA in {1, 4, 16}` in Section 4.
- **Host CAS `RD` (`32 B` BL16 at `tBL = 2.1333 ns`):** Core `(466.230 - (25.590 - 0.300)) mW * 2.1333 ns = 0.9407 nJ` + external I/O `57.700 mW * 2.1333 ns = 0.1231 nJ` = **`1.0638 nJ`**
- **PIM internal `RD` (`32 B` BL16 at `tBL = 2.1333 ns`):** Core only = **`0.9407 nJ`** (`VDDQ` external DQ drivers excluded)
- **DRAM CAS `WR` (`32 B` BL16 at `tBL = 2.1333 ns`):** Core `(312.180 - 25.290) mW * 2.1333 ns` = **`0.6120 nJ`**
- **All-bank Refresh (`REFab`, per rank):** `(151.830 - 19.980) mW * 210.0 ns = 27.6885 nJ` (`8 Gb` simulated timing), vs. **`36.9180 nJ`** at Y4BM's native `12 Gb tRFCab = 280 ns` (consistent with `I_DD5AB`: `(30.180 - 19.980) mW * 3.90 us = 39.7800 nJ`).

---

## 3. Energy Equations & Key Modeling Assumptions

From `_csvs/per_channel_breakdown.csv` and `Total_DRAM_Cycles` in `_csvs/compass_evaluation_metrics.csv`:
- `RD_host = RD_Count - PIM_Requests` (exact CAS conservation verified: `RD_Count + WR_Count = Host_CAS_Bursts + PIM_Requests`)
- `E_bg = 8 * P_stby * (Total_DRAM_Cycles * 0.3125e-9)` (`P_stby = P_IDD3N` nominally)
- `E_ref = 8 * (Total_DRAM_Cycles / 12480) * E_REF_rank`
- `E_RAS = ACT_Count * E_ACT_1B + PRE_Count * E_PRE_1B + (PREA_Count + Refresh_PREA_Count) * k_PREA * E_PRE_1B + PIM_ACT_Count * E_PIM_ACT`
- `E_CAS = RD_host * (E_RD_core + E_RD_io) + WR_Count * E_WR_core + PIM_Requests * E_RD_core`
- `E_tot = E_bg + E_ref + E_RAS + E_CAS`

### Explicit Assumptions & Causality Notes
1. **A1 — Fixed-instruction stop-time normalization (`Energy per 32 B Burst`, `nJ/burst`):** Simulations stop when all host cores reach `expected_limit_insts` (`2M` on `1.25x–1.75x`, `6M` on `2.15x–3.00x`). Reporting **`E / burst = E_tot / (Host_CAS_Bursts + PIM_Requests)`** normalizes by total DRAM transfer work and removes stop-time window differences.
2. **A2 — Host-Normalized `EDP` definition & IPC-vs-Energy Attribution:** We define **`EDP_host = (E / burst) / Host_IPC`**. While the arithmetic mean across the `8` feasible regimes (`1.50x–3.00x`) is `-5.94%` `EDP_host`, on the geometric mean (`-5.99%` `EDP_host` across `1.50x–3.00x`) an exact log-additive decomposition (`ln(EDP_EBLC / EDP_AT) = ln(E_EBLC / E_AT) + ln(IPC_AT / IPC_EBLC)`) attributes **`77.3%`** of the reduction to **host IPC speedups** (`-4.66%` standalone) and **`22.7%`** to **DRAM energy/burst savings** (`-1.39%`). At the single `SPEC2006 2.15x` peak (`-11.10%` EDP), **`91.4%`** is IPC-driven and **`8.6%`** is E/burst-driven. Thus `EDP_host` gains are driven primarily by throughput improvements, with DRAM energy/burst contributing a modest additional reduction.
3. **A3 — `PREA` bank-close multiplier (`k_PREA = 4`, conservative nominal value):** `PIM->Host` `PREA` closes all `16` banks (`16 * E_PRE_1B = 5.400 nJ`), whereas `Host->PIM` `PREA` closes `0–16` open host banks. Setting `k_PREA = 4` (`1.3500 nJ`) serves as a conservative nominal value relative to closing all `16` banks (`16x` is evaluated in Section 4, where E-BLC gains increase further because it cuts `Mode_PREA` by `35.9%–76.3%`).
4. **A4 — `P_IDD3N` standby vs. exact open-row active dwell:** Under Seed-0 `active_cycles` averaged across all `8` ranks (`4` channels × `2` ranks), rank active-row dwell across the `8` feasible regimes (`1.50x–3.00x`) rises from `55.6%–72.3%` (AT-BLC) to `57.8%–86.0%` (E-BLC) (note: across all `10` regimes including `1.25x`, the minimum begins at `51.9%` / `53.8%`). Because `_stats` active-cycle counters are only kept on Seed 0, the 3-seed headline model conservatively applies `P_IDD3N` (`25.590 mW/die`) across all runs, while Section 4 verifies exact active-cycle weighting on Seed 0 (`P_IDD2N + f_act * (P_IDD3N - P_IDD2N)`).
5. **A5 — External DQ exclusion for PIM & constant MAC compute:** In-bank PIM reads bypass `VDDQ` off-chip I/O drivers (`0` `E_RD_io`), while MAC ALU energy per `32 B` PIM request and SoC-side write drivers cancel in policy deltas.
6. **A6 — Periodic `REFab` count:** `Refresh_PREA_Count` only counts pre-`REF` `PREA` on open banks ([`LPDDR5.cpp L117`](../ramulator/src/LPDDR5.cpp#L117)); true refresh energy uses `8 × Total_DRAM_Cycles / 12,480` `REFab` events (`3.90 us` interval).

---

## 4. Seed 0 Sensitivity Bounds (`E-BLC` vs. `AT-BLC 0.90T`, 8 Feasible Regimes `1.50x–3.00x`)

| `tRFCab` | `k_PREA` | Standby Model | Mean `d(E/burst)` | Mean `d(EDP_host)` |
|---:|---:|---|---:|---:|
| `210 ns` (`8 Gb`, headline) | `1x` (1-bank PRE lower bound) | Constant `P_IDD3N` | **`-0.82%`** | **`-5.26%`** |
| `210 ns` (`8 Gb`, headline) | `1x` (1-bank PRE lower bound) | Exact Seed-0 8-rank `active_cycles` | **`-0.49%`** | **`-4.95%`** |
| `210 ns` (`8 Gb`, headline) | **`4x` (Conservative nominal value)** | Constant `P_IDD3N` | **`-1.37%`** | **`-5.79%`** |
| `210 ns` (`8 Gb`, headline) | `4x` (Conservative nominal value) | Exact Seed-0 8-rank `active_cycles` | **`-1.05%`** | **`-5.49%`** |
| `210 ns` (`8 Gb`, headline) | `16x` (Full-rank 16-bank PREA) | Constant `P_IDD3N` | **`-3.39%`** | **`-7.73%`** |
| `210 ns` (`8 Gb`, headline) | `16x` (Full-rank 16-bank PREA) | Exact Seed-0 8-rank `active_cycles` | **`-3.11%`** | **`-7.47%`** |
| `280 ns` (`12 Gb` Y4BM) | `4x` (Conservative nominal value) | Constant `P_IDD3N` | **`-1.41%`** | **`-5.82%`** |

---

## 5. Full 3-Seed Results (`warm_off_gb02`, 3-Mechanism No-Lending)

Source CSV: [`lpddr5_energy_edp_3seed.csv`](../ramulator/results/aggregated_3seed_gb02_nolend/lpddr5_energy_edp_3seed.csv)

| Suite | Target | `FR-FCFS` (`nJ`) | `PAR-BS` (`nJ`) | `ST-BLC` (`nJ`) | `AT-BLC 0.90T` (`nJ`) | `AT-BLC 0.98T` (`nJ`) | `E-BLC` (`nJ`) | `d(E/B)` vs `0.90T` | `d(RAS/B)` vs `0.90T` | `d(EDP_h)` vs `0.90T` | `d(EDP_h)` vs `0.98T` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SPEC2006 | `1.25x` | `1.475` | `1.495` | `1.452` | `1.376` | `1.376` | **`1.356`** | `-1.45%` | `-3.99%` | `-0.17%` | `-0.17%` |
| SPEC2006 | `1.50x` | `1.475` | `1.495` | `1.452` | `1.415` | `1.414` | **`1.403`** | `-0.84%` | `-5.59%` | `-1.21%` | `-0.71%` |
| SPEC2006 | `1.75x` | `1.475` | `1.495` | `1.452` | `1.440` | `1.437` | **`1.427`** | `-0.90%` | `-1.46%` | **`-8.31%`** | **`-7.80%`** |
| SPEC2006 | `2.15x` | `1.483` | `1.514` | `1.459` | `1.465` | `1.464` | **`1.451`** | `-1.00%` | `+0.80%` | **`-11.10%`** | **`-10.22%`** |
| SPEC2006 | `3.00x` | `1.518` | `1.551` | `1.501` | `1.504` | `1.505` | **`1.492`** | `-0.81%` | `+1.43%` | **`-6.95%`** | **`-6.97%`** |
| SPEC2026 | `1.25x` | `1.363` | `1.379` | `1.319` | `1.338` | `1.338` | **`1.277`** | **`-4.62%`** | **`-30.24%`** | `+7.22%` | `+7.22%` |
| SPEC2026 | `1.50x` | `1.363` | `1.379` | `1.317` | `1.315` | `1.319` | **`1.295`** | `-1.54%` | `-13.88%` | **`-5.60%`** | `-2.78%` |
| SPEC2026 | `1.75x` | `1.356` | `1.375` | `1.314` | `1.311` | `1.316` | **`1.283`** | **`-2.18%`** | **`-13.62%`** | **`-6.39%`** | **`-5.61%`** |
| SPEC2026 | `2.15x` | `1.316` | `1.335` | `1.292` | `1.288` | `1.291` | **`1.262`** | **`-2.02%`** | **`-12.37%`** | **`-4.20%`** | **`-3.96%`** |
| SPEC2026 | `3.00x` | `1.283` | `1.301` | `1.265` | `1.267` | `1.266` | **`1.243`** | **`-1.85%`** | **`-12.31%`** | **`-3.80%`** | **`-3.58%`** |

- **8 Feasible Regimes (`1.50x–3.00x`) Arithmetic Mean:**
  - vs. `AT-BLC (0.90T)`: **`-1.39%` `E/burst`**, **`-7.12%` row-management `E_RAS/burst`**, **`-5.94%` Host-Normalized `EDP`**.
  - vs. `AT-BLC (0.98T)`: **`-1.45%` `E/burst`**, **`-5.20%` Host-Normalized `EDP`**.
  - Across all `10/10` regimes, `E-BLC` attains the lowest `E/burst` among `FR-FCFS`, `PAR-BS`, `ST-BLC`, `AT-BLC (0.90T)`, and `AT-BLC (0.98T)`.
  - Total 8-die average LPDDR5 subsystem power ranges over `1379.7–1457.7 mW` under `E-BLC` (vs. `1340.0–1399.3 mW` under `AT-BLC 0.90T`, reflecting higher host memory throughput).
