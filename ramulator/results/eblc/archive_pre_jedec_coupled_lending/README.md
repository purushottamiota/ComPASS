# [ARCHIVED — DO NOT MIX WITH JESD209-5C RESULTS] Pre-JESD209-5C E-BLC Coupled Lending Study

> **Stale Data Warning (Read Before Using):**  
> This folder (formerly `eblc_lending/`) is an **archived pre-JESD209-5C dataset** (`commit 6c076cc` and earlier). **Do NOT compare numbers from this folder directly against the current JESD209-5C `main` baselines** (`ramulator/results/spec2006/`, `ramulator/results/spec2026/`, `eblc_blp/`, `decoupled_and_tight_qos/`).

## Why This Folder Must Not Be Mixed Into Current Tables

1. **Outdated DRAM Timing Model (Pre-JESD209-5C):**
   - Runs here used the older `LPDDR5_6400` preset (`nCL=58`, `nRCD=58`, `nRPab=64`, `nCWL=30`, `nWR=60`) without full sibling-rank DQ turnaround timing (`AT-BLC = 10.2275` IPC at `SPEC2006 2.15x`, `39.7954` IPC at `SPEC2026 2.15x`).
   - Current `main` uses JESD209-5C timings (`nCL=68`, `nRCD=60`, `nRPpb=60`, `nRPab=68`, `nCWL=36`, `nRAS=136`, `nRC=196`, `nWR=112`, full cross-rank turnarounds), where frozen `AT-BLC` is `9.5241` IPC (`SPEC2006 2.15x`) and `39.5019` IPC (`SPEC2026 2.15x`).

2. **Coupled `base_N` Control Loop:**
   - These runs also predate `eblc_decouple_base_n` (`job_lent_ticks` / `epoch_lent_ticks` decoupling in `Controller.h`).

## What Is Safe to Cite vs. Where to Find Current Data

- **Safe historical use only (iso-baseline within this archive):** Relative 1-D/2-D cap sensitivity trends (`max_turn_lend` in `{0, 4, 8, 16, 32}`, `max_epoch_lend` in `{0, 16, 32, 64, 128}`) and dual parity gates documented in [`docs/eblc_lending_design_and_results.md`](../../../../docs/eblc_lending_design_and_results.md) (§3.1–§3.4).
- **Use for ALL current JESD209-5C comparisons:** [`../decoupled_and_tight_qos/README.md`](../decoupled_and_tight_qos/README.md) (post-fix decoupled-`base_N` matrix across `1.5x`–`3.0x` and tight `1.25x` QoS matrix).
