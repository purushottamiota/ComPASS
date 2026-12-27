# Prior-Work Comparison: Co-Scheduling & Heterogeneous PIM Baselines vs. E-BLC

This note compares **E-BLC** (implemented in [`Controller.h`](../ramulator/src/Controller.h), requiring **`278 bits/ch` / `139 B` across 4 channels** for the headline 3-mechanism Branch A profile `warm_off_gb02_nolend`) against processor–PIM and heterogeneous co-scheduling baselines referenced in ComPASS (`MICRO '25`) and COSM (`arXiv:2606.30553v2`, 2026). *All three headline `E-BLC` modules (`eblc_blp`, `eblc_qos`, `eblc_prea_look`, plus `protect_actq_banks`) are enabled (`lending=off`) and verified across seeds `{0, 1, 2}` (`aggregated_3seed_gb02_nolend`), while optional decoupled adaptive lending (`+98 b/ch`) was evaluated and omitted (`-0.09%` feasible IPC); when `eblc_*` flags default `off`, `E-BLC == AT-BLC` bit-for-bit (`--eblc-parity-check`).*

- **Gupta et al. / F3FS (ISPASS 2025):** S. Gupta, N. Madan, S. Puthoor, N. Jayasena, and S. Dwarkadas, *"Concurrent PIM and Load/Store Servicing in PIM-Enabled Memory"* (ComPASS `[15]`), which separates PIM and host load/store requests into virtual channels and arbitrates across them for fairness and throughput without closed-loop PIM deadline pacing.
- **Gather & Issue (G&I, Lee et al., ICCE-Asia 2021):** S. Lee et al., *"A High-Performance Scheduling Algorithm for Mode Transition in PIM"* (ComPASS `[41]`), which buffers arriving PIM requests and triggers a PIM execution batch once accumulated PIM requests cross a predefined threshold.
- **COSM (Zhao et al., `arXiv:2606.30553v2`, 2026):** Introduces custom preemptive DRAM commands (`PIM_Exec`, `PIM_Pause`), bandwidth-decoupled CPU-mediated transfers (`PIM_RdBuf`/`WrBuf`, `PIM_LdBuf`/`StBuf`), per-bank execution engines with **`1 KB` per-bank SRAM buffers**, and an Idle Window Estimator (`7.4%` estimated controller area overhead), targeting CPU-first idleness harvesting without PIM deadline QoS guarantees.
- **Heterogeneous / Cloud QoS (Dash, TACO '16; PIM-Cloud, HPCA '22):** Address accelerator/task-level SLAs without LPDDR5 all-bank `PREA` mode switching or dual-rank turn constraints.
- **ST-BLC / AT-BLC (ComPASS, MICRO 2025):** Turn-based balancers using a dedicated 2-entry `pim_q` and symmetric `32 B` `N:P` turn quotas (`Controller::tick()`).

---

## Six Ways `E-BLC` Differs

1. **Command-Level Opportunistic Interleaving vs. Threshold Batching (`G&I`), Virtual Channels (`F3FS`), and Custom Commands (`COSM`):**
   - *Gather & Issue* accumulates PIM requests behind a static batch threshold before switching modes, causing excess mode transitions or long host queuing stalls.
   - *COSM* achieves bank-level concurrency on LPDDR5-PIM via custom DRAM commands, per-bank `1 KB` SRAM staging buffers, and an FR-FCFS lookahead Idle Window Estimator, incurring `7.4%` controller area overhead and leaving PIM execution best-effort behind CPU accesses.
   - *`E-BLC`* requires zero DRAM-die, pin, or command-ISA changes beyond ComPASS (`278 b/ch` / `139 B` across 4 channels), layering rank-scoped non-`PREA` BLP (`protect_actq_banks`), bounded `PREA`-Lookahead, and slack-aware QoS (`100.0%` QoS across all `24/24` `1.50x–3.00x` cells; `98.0%–98.7%` cold-start at `1.25x`).

2. **Safe Non-`PREA` Parallelism (BLP Bypass) + `O(1)` `PREA`-Lookahead:**
   - Neither *Gather & Issue* nor *ST-BLC/AT-BLC* overlaps ready host work on an idle sibling rank during PIM turns (`pim_scope = rank` alone reduces `6M SPEC CPU2006 2.15x` IPC from `11.0889` to `11.0314`).
   - *`E-BLC`* enables `eblc_blp` with `is_blp_bypass` and `protect_actq_banks` (`0 Useless_ACTs`), plus `O(1)` `PREA`-Lookahead (`t_RAS` open-row host read drain while `clk + n_RTP <= ras_done` + up to 2 open-row Mode-`PREA` vetoes when `!qos_at_risk`), cutting `Mode_PREA`s by `35.9%–76.3%` and `PIM_Row_PREAs` by `90.4%–94.0%`.

3. **Fixed-Point Slack-Aware QoS (`Q0.16`/`Q4.12`) & Elastic `P ∈ {64, 128, 256}`:**
   - In `Controller.h`, *`E-BLC`* replaces static/AT-BLC's blind `0.90T` linear loop with an EMA+cumulative fixed-point slack predictor (`gb02`: `0.02/0.05/0.06/0.08`, zero FPUs, one shared 35-bit `800 MHz` CK restoring divider at `~4.5%` of `tREFI`) and escalates `P` in row-aligned steps `{64, 128, 256}` when `N_limit <= N_min` and slack drops below `-0.005`/`-0.02` (decoupled adaptive lending is also supported via CLI flags at `+98 b/ch`, though omitted from Branch A).
