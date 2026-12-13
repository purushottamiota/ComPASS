# Prior-Work Comparison: Gupta et al. (ISPASS 2025) & Gather-and-Issue vs. E-BLC

This note compares **E-BLC** (Elastic Bank-Level Balancer, implemented in [`Controller.h`](../ramulator/src/Controller.h#L1773-L1868)) against the closest processor–PIM co-scheduling baselines referenced in the ComPASS paper (`MICRO '25`, Section 8):
- **Gupta et al. (ISPASS 2025):** S. Gupta, N. Madan, S. Puthoor, N. Jayasena, and S. Dwarkadas, *"Concurrent PIM and Load/Store Servicing in PIM-Enabled Memory"* (ComPASS `[15]`), which separates PIM and host load/store requests into virtual channels and arbitrates across them for fairness and throughput.
- **Gather & Issue (G&I, Lee et al., ICCE-Asia 2021):** S. Lee et al., *"A High-Performance Scheduling Algorithm for Mode Transition in PIM"* (ComPASS `[41]`), which buffers arriving PIM requests and triggers a PIM execution batch once accumulated PIM requests cross a predefined threshold.
- **ST-BLC / AT-BLC (ComPASS, MICRO 2025):** Turn-based balancers using a dedicated 2-entry `pim_q` and symmetric `32 B` `N:P` turn quotas (`Controller.h:1869-1940`).

---

## Five Ways `E-BLC` Differs

1. **Command-Level Opportunistic Interleaving vs. Threshold Batching (`G&I`) and Virtual-Channel Fairness (`Gupta et al.`):**
   - *Gather & Issue* accumulates PIM requests behind a static batch threshold before switching modes, which introduces excess mode transitions when the threshold ignores DRAM row/column geometry and causes long host queuing delays under intense PIM traffic.
   - *Gupta et al. (ISPASS 2025)* decouples PIM and regular loads/stores using virtual channels with fairness/throughput arbitration.
   - *`E-BLC`* retains ComPASS's separated `2`-entry `pim_q` and `64`-entry host `readq`/`writeq` (`Controller.h:1119-1121`), but layers **turn-boundary/end-of-turn elastic host quota lending, `actq` drain-only guards, unconstrained host execution during `pim_idle` periods, and rank/BG BLP bypass hooks** directly atop symmetric `32 B` `N:P` turn alternation (`Controller.h:1773-1868`), counting host turn quotas in `32 B` bursts (`Controller.h:2149-2160`) while preserving `64 B` `(type, line)` pairing in `turn_started_host_lines`.

2. **Safe Non-`PREA` Parallelism (BLP Bypass) With Ready-Rank Filtering:**
   - Neither *Gather & Issue* nor *ST-BLC/AT-BLC* allows a ready host request on an idle rank to execute during a PIM turn when `pim_scope = rank` is enabled (`Controller.h:1869-1940`).
   - Under `pim_scope = channel` (Section 3 fair freeze across all policies), mode transitions apply channel-wide so cross-rank BLP stays off (`0` bypasses, clean baseline parity); when `pim_scope = rank` or `eblc_rank` is toggled for Section 4 Ablation B, *`E-BLC`* uses `find_safe_no_prea_req(hostq, ..., require_hit = !pim_scope_per_rank, -1, pim_mask)` (`Controller.h:1839-1844`) to overlap same-mode `PRE`/`ACT`/`RD`/`WR` on non-PIM ranks during PIM stalls, and reciprocally lets safe PIM row hits bypass at host-turn stalls against `ready_host_rank_mask()` (`Controller.h:1859-1866`, avoiding only ranks with active `actq` or ready host commands rather than always-full `0b11` queue occupancy) **without breaking the active turn or leaking multi-step bypass flags across turns**. Bank-group mode tracking (`bg_in_pim_mode`, `Controller.h:318`) is also wired (`Substrate 1`) for finer-grain BG-level BLP in Section 4 extensions.

3. **Slack-Gated Elastic Quota Lending Within & Across Turns:**
   - *Gather & Issue* relies on a static accumulation threshold, and *AT-BLC* only adapts `N_limit` once per `tREFI` refresh epoch (`12,480` cycles; `Controller.h:1525-1555`).
   - *`E-BLC`* reacts at turn boundaries (`Controller.h:1788-1793`) when `last_epoch_delta > blc_lambda`, pre-lending `eblc_elastic_quota ∈ [2, blc_step]` extra host requests above `N_limit`, and during host-turn end checks (`Controller.h:1803-1806`) extends `eblc_elastic_quota++` while `last_epoch_delta >= 0.0 && (N_limit + eblc_elastic_quota) < N_max && has_ready_same_mode_hit(hostq)`.

4. **`PREA` Amortization & Mode-Switch Safety:**
   - *Gather & Issue* targets coarse mode-switch batching without row-boundary PIM enforcement, whereas Ramulator models ComPASS §4.1/§5.1 `PIM-ACT` (`+4`-tick `tRCD` decode penalty, row-boundary `Command::PREA` per 64-col PIM row) plus real channel-wide host↔PIM `PREA` turnarounds (`prea_count`, `channel_switch_in_progress`, `Controller.h:1941-2039`).
   - *`E-BLC`* uses `prefer_same_mode = false` early in host turns to amortize needed mode switches, sets `prefer_same_mode = true` and suppresses late-turn switches when `rem_host <= 4` and host requests are already in-mode (`Controller.h:1846-1850`). (Fine-grained rank/BG isolation, `PREA` lookahead, and explicit slack budgeting remain next-phase Section 4 extensions.)

5. **QoS / Completion-Time Awareness & Periodic Job Release:**
   - *Gupta et al. (ISPASS 2025)* and *Gather & Issue* have no explicit PIM deadline feedback.
   - In [`Controller.h`](../ramulator/src/Controller.h#L1525-L1555), *`E-BLC`* inherits `AT-BLC`'s `tREFI`-epoch progress rate comparison against fixed `0.90 × target_time_T` (`delta = (current_rate - expected_rate) / expected_rate` with `blc_lambda = 0.01`, `host_util > 0.50` growth gate, and clean per-job reset on `pim_duty_cycle = 0.83` periodic releases, `Controller.h:1306-1435`).
