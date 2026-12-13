# Prior-Work Comparison: Gupta et al. (ISPASS 2025) & Gather-and-Issue vs. E-BLC

This note compares **E-BLC** (Elastic Bank-Level Balancer, implemented in [`Controller.h`](../ramulator/src/Controller.h#L1676-L1767)) against the closest processor–PIM co-scheduling baselines referenced in the ComPASS paper (`MICRO '25`, Section 8):
- **Gupta et al. (ISPASS 2025):** S. Gupta, N. Madan, S. Puthoor, N. Jayasena, and S. Dwarkadas, *"Concurrent PIM and Load/Store Servicing in PIM-Enabled Memory"* (ComPASS `[15]`), which separates PIM and host load/store requests into virtual channels and arbitrates across them for fairness and throughput.
- **Gather & Issue (G&I, Lee et al., ICCE-Asia 2021):** S. Lee et al., *"A High-Performance Scheduling Algorithm for Mode Transition in PIM"* (ComPASS `[41]`), which buffers arriving PIM requests and triggers a PIM execution batch once accumulated PIM requests cross a predefined threshold.
- **ST-BLC / AT-BLC (ComPASS, MICRO 2025):** Turn-based balancers using a dedicated 2-entry `pim_q` and `N:P` turn quotas (`Controller.h:1769-1838`).

---

## Five Ways `E-BLC` Differs

1. **Command-Level Opportunistic Interleaving vs. Threshold Batching (`G&I`) and Virtual-Channel Fairness (`Gupta et al.`):**
   - *Gather & Issue* accumulates PIM requests behind a static batch threshold before switching modes, which introduces excess mode transitions when the threshold ignores DRAM row/column geometry and causes long host queuing delays under intense PIM traffic.
   - *Gupta et al. (ISPASS 2025)* decouples PIM and regular loads/stores using virtual channels with fairness/throughput arbitration.
   - *`E-BLC`* retains ComPASS's separated `2`-entry `pim_q` and `64`-entry host `readq`/`writeq` (`Controller.h:1013-1015`), but layers **cycle-by-cycle, rank-mode-safe bypass rules, `actq` drain-only guards, and unconstrained host execution during `pim_idle` periods** directly atop `N:P` turn alternation (`Controller.h:1676-1767`), counting host turn quotas once per paired `64 B` cache line (`!is_line_first_half`, `Controller.h:2017-2027`).

2. **Cross-Rank Safe Non-`PREA` Parallelism (BLP Bypass) Without Breaking Turns:**
   - Neither *Gather & Issue* nor *ST-BLC/AT-BLC* allows a ready host request on an idle rank to execute during a PIM turn when both streams target independent ranks (`Controller.h:1769-1838`).
   - *`E-BLC`* uses `find_safe_no_prea_req(hostq, ..., require_hit = true, avoid_bg = -1, avoid_rank_mask = queue_rank_mask(&pim_q))` (`Controller.h:1741-1745`) to opportunistically issue atomic single-CAS host row hits on non-PIM ranks whenever no same-mode `pim_q` row hit is ready (`!draining_pim`), and reciprocally lets safe non-`PREA` PIM row hits bypass at host-turn stalls (`avoid_rank_mask = queue_rank_mask(hostq) | queue_rank_mask(altq)`, `Controller.h:1762-1766`) **without breaking the active turn or leaking multi-step bypass flags across turns**. Bank-group mode tracking (`bg_in_pim_mode`, `Controller.h:355-360`) is also wired (`Substrate 1`) for finer-grain BG-level BLP in Section 4 extensions.

3. **Slack-Gated Elastic Quota Lending Within & Across Turns:**
   - *Gather & Issue* relies on a static accumulation threshold, and *AT-BLC* only adapts `N_limit` once per `tREFI` refresh epoch (`12,480` cycles; `Controller.h:1447-1477`).
   - *`E-BLC`* reacts at turn boundaries (`Controller.h:1691-1696`) when `last_epoch_delta > blc_lambda`, pre-lending `eblc_elastic_quota ∈ [2, blc_step]` extra host requests above `N_limit`, and during host-turn end checks (`Controller.h:1706-1709`) extends `eblc_elastic_quota++` while `last_epoch_delta >= 0.0 && (N_limit + eblc_elastic_quota) < N_max && has_ready_same_mode_hit(hostq)`.

4. **`PREA` Amortization & Mode-Switch Safety:**
   - *Gather & Issue* targets coarse mode-switch batching without row-boundary PIM enforcement, whereas Ramulator models ComPASS §4.1/§5.1 `PIM-ACT` (`+4`-tick `tRCD` decode penalty, row-boundary `Command::PREA` per 64-col PIM row) plus real rank-wide host↔PIM `PREA` turnarounds (`prea_count`, `Controller.h:1841-1865`).
   - *`E-BLC`* uses `prefer_same_mode = false` early in host turns to amortize needed rank switches, sets `prefer_same_mode = true` and suppresses cross-rank mode switches when `rem_host <= 4` and a host-mode rank already has pending work (`Controller.h:1748-1751`), and restricts BLP bypasses to `require_hit = true` so bypasses never trigger extra `PREA` flushes. (Fine-grained BG isolation, `PREA` lookahead, and explicit slack budgeting remain next-phase Section 4 extensions.)

5. **QoS / Completion-Time Awareness & Periodic Job Release:**
   - *Gupta et al. (ISPASS 2025)* and *Gather & Issue* have no explicit PIM deadline feedback.
   - In [`Controller.h`](../ramulator/src/Controller.h#L1447-L1477), *`E-BLC`* inherits `AT-BLC`'s `tREFI`-epoch progress rate comparison against fixed `0.90 × target_time_T` (`delta = (current_rate - expected_rate) / expected_rate` with `blc_lambda = 0.01`, `host_util > 0.50` growth gate, and clean per-job reset on `pim_duty_cycle = 0.83` periodic releases, `Controller.h:1243-1350`).
