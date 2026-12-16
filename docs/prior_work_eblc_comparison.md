# Prior-Work Comparison: Gupta et al. (ISPASS 2025) & Gather-and-Issue vs. E-BLC

This note compares **E-BLC** (implemented via the unified BLC core in [`Controller.h`](../ramulator/src/Controller.h)) against the closest processor–PIM co-scheduling baselines referenced in the ComPASS paper (`MICRO '25`, Section 8). *Note: All four `E-BLC` feature flags (`eblc_lending`, `eblc_blp`, `eblc_qos`, `eblc_prea_look`) default to `off` in `LPDDR5-PIM.cfg` (where `E-BLC == AT-BLC` bit-for-bit) and `E-BLC` is gated behind `--include-eblc` in `evaluate_policies.py` for future BLP/QoS/PREA extensions.*
- **Gupta et al. (ISPASS 2025):** S. Gupta, N. Madan, S. Puthoor, N. Jayasena, and S. Dwarkadas, *"Concurrent PIM and Load/Store Servicing in PIM-Enabled Memory"* (ComPASS `[15]`), which separates PIM and host load/store requests into virtual channels and arbitrates across them for fairness and throughput.
- **Gather & Issue (G&I, Lee et al., ICCE-Asia 2021):** S. Lee et al., *"A High-Performance Scheduling Algorithm for Mode Transition in PIM"* (ComPASS `[41]`), which buffers arriving PIM requests and triggers a PIM execution batch once accumulated PIM requests cross a predefined threshold.
- **ST-BLC / AT-BLC (ComPASS, MICRO 2025):** Turn-based balancers using a dedicated 2-entry `pim_q` and symmetric `32 B` `N:P` turn quotas (`Controller::tick()`).

---

## Five Ways `E-BLC` Differs

1. **Command-Level Opportunistic Interleaving vs. Threshold Batching (`G&I`) and Virtual-Channel Fairness (`Gupta et al.`):**
   - *Gather & Issue* accumulates PIM requests behind a static batch threshold before switching modes, which introduces excess mode transitions when the threshold ignores DRAM row/column geometry and causes long host queuing delays under intense PIM traffic.
   - *Gupta et al. (ISPASS 2025)* decouples PIM and regular loads/stores using virtual channels with fairness/throughput arbitration.
   - *`E-BLC`* retains ComPASS's separated `2`-entry `pim_q` and `64`-entry host `readq`/`writeq`, but layers **turn-boundary/end-of-turn elastic host quota lending, `actq` drain-only guards, unconstrained host execution during `pim_idle` periods, and rank/BG BLP bypass hooks** directly atop symmetric `32 B` `N:P` turn alternation (`Controller::tick()`), counting host turn quotas in `32 B` bursts (`issue_cmd()`) while preserving `64 B` `(type, line)` pairing in `turn_started_host_lines`.

2. **Safe Non-`PREA` Parallelism (BLP Bypass) With Ready-Rank Filtering:**
   - Neither *Gather & Issue* nor *ST-BLC/AT-BLC* allows a ready host request on an idle rank to execute during a PIM turn when `pim_scope = rank` is enabled.
   - Under `pim_scope = channel` (default fair channel-wide baseline across all policies), mode transitions apply channel-wide so cross-rank BLP stays off (`0` bypasses, clean baseline parity); when `pim_scope = rank` or `eblc_rank` is toggled alongside `eblc_blp`, *`E-BLC`* uses `find_safe_no_prea_req(hostq, ..., require_hit = !pim_scope_per_rank, -1, pim_mask)` to overlap same-mode `PRE`/`ACT`/`RD`/`WR` on non-PIM ranks during PIM stalls, and reciprocally lets safe PIM row hits bypass at host-turn stalls against `ready_host_rank_mask()` (avoiding only ranks with active `actq` or ready host commands rather than always-full `0b11` queue occupancy) **without breaking the active turn or leaking multi-step bypass flags across turns**. Bank-group mode tracking (`bg_in_pim_mode`) is also wired (`Substrate 1`) for finer-grain BG-level BLP extensions.

3. **Slack-Gated Elastic Quota Lending Within & Across Turns:**
   - *Gather & Issue* relies on a static accumulation threshold, and *AT-BLC* only adapts `N_limit` once per `tREFI` refresh epoch (`12,480` cycles in `Controller::tick()`).
   - In `Controller.h`, *`E-BLC`* inherits `AT-BLC`'s `tREFI`-epoch progress rate comparison against fixed `0.90 × target_time_T` (`delta = (current_rate - expected_rate) / expected_rate` using issued `pim_job_work_issued`, `blc_lambda = 0.01`, `host_util > 0.50` growth gate, and clean `last_epoch_delta = 0.0` reset on every `pim_duty_cycle = 0.83` periodic release), requires `last_epoch_delta > blc_lambda` (no premature start-of-job lending), centralizes turn quota computation in `compute_host_turn_quota()`, exports `eblc_lent_granted_bursts` / `eblc_lent_consumed_bursts`, and logs extended per-epoch slack telemetry (`base_N,lent_quota,effective_N,last_epoch_delta,host_util,pim_issued,pim_remaining,elapsed,recent_rate,slack`) into `results/eblc_N_timeline_ch*.csv` for follow-on QoS and PREA-lookahead extensions.
