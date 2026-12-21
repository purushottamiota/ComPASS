# JESD209-5C Cross-Mode Static vs. Adaptive Lending Ablation (`200` Runs) — Usage & Staleness Guide

> **Read Before Citing (Formerly `adaptive_lending/`):**  
> All `200` runs here ran on the **current JESD209-5C DRAM timing model** (`AT-BLC = 9.5241` IPC at `SPEC2006 2.15x`, `39.5019` IPC at `SPEC2026 2.15x`), **but predated two `Controller.h` lending fixes**. Know which subsets are valid and which are superseded!

## 1. Valid on Current `main` (Safe to Cite & Compare Directly)

1. **`*_off` iso-JEDEC comparators (`base_ch_off`, `blp_off`, `qos_off`, `blp_qos_off`, `full_off`):**
   - Lending is `off`, so they do not invoke any coupled-lending or adaptive-lending bug.
   - Safe iso-JEDEC references for `decoupled_and_tight_qos/` (e.g., `full_off`: `10.7551` IPC at `SPEC2006 2.15x`, `11.8267` at `3.0x`, `40.5095` at `SPEC2026 2.15x`) and for §6 ablations.
2. **Extended `eblc_blp` multipliers (`1.25x`, `1.5x`, `1.75x`, `3.0x` without QoS):**
   - Cross-referenced directly by [`../eblc_blp/blp_verification_report.md`](../eblc_blp/blp_verification_report.md).

## 2. Superseded Subsets (DO NOT Use for Final E-BLC Lending / QoS+Adapt Numbers)

1. **`*qos* + *_adapt` & `*full* + *_adapt` rows (e.g., `s06_2.15/full_adapt = 10.3588` IPC, `s06_3.0/full_adapt = 11.5223` IPC):**
   - Ran **before** adding the missing `last_epoch_delta > blc_lambda` gate to `eblc_qos && eblc_adaptive_lending`, causing massive over-lending (`16,174–16,374` bursts) and an artificial `-0.40` to `-0.80` IPC regression.
2. **Coupled `base_N` lending runs (`*_s32`, `*_s64`, `*_adapt`):**
   - Ran **before** `--eblc-decouple-base-n` (`job_lent_ticks` / `epoch_lent_ticks`).

- **Use Instead for Post-Fix Lending (`s32` / `adapt` + Decoupled `base_N`) & Tight `1.25x` QoS:**  
  [`../decoupled_and_tight_qos/README.md`](../decoupled_and_tight_qos/README.md) (`full_adapt` improves cleanly to `10.8008` IPC on `SPEC2006 2.15x` and `11.8089` IPC on `SPEC2006 3.0x`, with `100.0%` QoS across all `1.5x–3.0x` regimes).
