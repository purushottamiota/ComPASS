# Prior-Work Comparison: Gupta et al. (ISPASS 2025) & Gather-and-Issue vs. E-BLC

This note compares **E-BLC** (Elastic Bank-Conflict-Aware Balancer, implemented in [`Controller.h`](../ramulator/src/Controller.h#L850-L899)) against the closest processor–PIM co-scheduling baselines referenced in the ComPASS paper (`MICRO '25`, Section 8):
- **Gupta et al. (ISPASS 2025):** S. Gupta, N. Madan, S. Puthoor, N. Jayasena, and S. Dwarkadas, *"Concurrent PIM and Load/Store Servicing in PIM-Enabled Memory"* (ComPASS `[15]`), which separates PIM and host load/store requests into virtual channels and arbitrates across them for fairness and throughput.
- **Gather & Issue (G&I, Lee et al., ICCE-Asia 2021):** S. Lee et al., *"A High-Performance Scheduling Algorithm for Mode Transition in PIM"* (ComPASS `[41]`), which buffers arriving PIM requests and triggers a PIM execution batch once accumulated PIM requests cross a predefined threshold.
- **ST-BLC / AT-BLC (ComPASS, MICRO 2025):** Turn-based balancers using a dedicated 2-entry `pim_q` and `N:P` turn quotas (`Controller.h:900-948`).

---

## Five Ways `E-BLC` Differs

1. **Command-Level Opportunistic Interleaving vs. Threshold Batching (`G&I`) and Virtual-Channel Fairness (`Gupta et al.`):**
   - *Gather & Issue* accumulates PIM requests behind a static batch threshold before switching modes, which introduces excess mode transitions when the threshold ignores DRAM row/column geometry and causes long host queuing delays under intense PIM traffic.
   - *Gupta et al. (ISPASS 2025)* decouples PIM and regular loads/stores using virtual channels with fairness/throughput arbitration.
   - *`E-BLC`* retains ComPASS's separated 2-entry `pim_q` and 64-entry host `readq`/`writeq` (`Controller.h:534-536, 680-687`), but layers **cycle-by-cycle, row-state-aware bypass rules** directly atop `N:P` turn alternation rather than coarse count-triggered batching or virtual-channel fairness weights alone.

2. **Explicit Bank-Group Parallelism (BLP) Bypass Without Breaking PIM Turns:**
   - Neither *Gather & Issue* nor *ST-BLC/AT-BLC* allows a ready host request to execute during an active PIM turn when both streams target independent DRAM bank groups (`Controller.h:900-948`).
   - *`E-BLC`* computes bank-group IDs (`bg = addr_vec[Bank] / 4` across LPDDR5's 4 bank groups) and immediately schedules a ready host row hit (`host_hit`) whenever `pim_bg != host_bg` and the candidate PIM request is not a row hit (`!pim_hit`), **without ending the current PIM turn** (`Controller.h:858-866`).

3. **Row-Conflict-Triggered Elastic Quota Lending Within Turns:**
   - *Gather & Issue* relies on a static accumulation threshold, and *AT-BLC* only adapts host quota `N_limit` once per refresh epoch (`ref_interval = 12480` cycles; `Controller.h:716-748`).
   - *`E-BLC`* reacts immediately during a PIM turn (`tb_pim_turn`) when `!pim_hit && host_hit` (even if both target the same bank group): it lends that turn slot to the ready host row hit and increments `eblc_elastic_quota`, expanding the upcoming host turn budget to `N_limit + eblc_elastic_quota` until reset at the next host-to-PIM switch (`Controller.h:868-873, 894-898`).

4. **`PREA` Overhead Model vs. Mode-Switch Elimination:**
   - *Gather & Issue* is designed to amortize explicit DRAM mode-switch latencies, whereas ComPASS's `PIM-ACT` protocol removes mode-switch commands and exposes rank-wide `PREA` turnaround penalties (`prea_count`, `Controller.h:1019-1026`) when switching between PIM and host streams.
   - *`E-BLC`* gates both BLP interleaving and quota lending on `host_hit && !pim_hit` so host bypasses only fire when PIM already needs row-management/activation work, avoiding gratuitous interruption of open-row PIM bursts (though `E-BLC` does not yet perform cross-bank `PREA`-aware lookahead or optype compatibility checks).

5. **QoS / Completion-Time Awareness and Current Architectural Gap:**
   - *Gupta et al. (ISPASS 2025)* targets general concurrent load/store vs. PIM throughput and fairness rather than an explicit PIM completion deadline `T_target`, while *Gather & Issue* has no completion-time feedback.
   - In the current implementation (`Controller.h:711-748`), *`E-BLC`* inherits `AT-BLC`'s `tREFI`-epoch progress comparison (`W_cur / T_cur` vs. `W / (0.9 * T)` with `blc_lambda = 0.01` and the 50% host-slot rule), but its per-cycle BLP bypasses and `eblc_elastic_quota` lending are not yet bounded by remaining PIM slack (`T_target - T_predicted`)—defining the next extension target (`E-BLC + QoS + PREA lookahead`).
