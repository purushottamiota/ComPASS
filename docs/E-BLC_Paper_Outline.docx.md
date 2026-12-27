

| RESEARCH PAPER OUTLINE & OVERLEAF BLUEPRINT E-BLC: Elastic Rank-Parallel and Slack-Aware Memory Scheduling for Deadline-Guaranteed Host–PIM Co-Execution on LPDDR5-PIM *Alternative Title: E-BLC: Eliminating Mode-Switch Stalls and Meeting Tight PIM Deadlines on LPDDR5-PIM* |
| :---- |

| Scope Item | Specification & Verified Anchor |
| :---- | :---- |
| **Target System** | 4-Channel / 2-Rank / 16-Bank LPDDR5-6400 (JESD209-5C, 8.00 GiB, 51.2 GB/s, 16 OOO Cores @ 2.40 GHz) |
| **Headline Policy** | Unified E-BLC: Rank-Scoped BLP \+ Slack QoS (P \<= 256, cold, gb00) \+ PREA-Lookahead \+ Decoupled Adaptive Lending |
| **Key Outcomes** | 100% QoS on 8/8 feasible regimes (1.5x–3.0x); \-3.89 pp mean slowdown (+5.83% IPC; \+12.14% on 6M SPEC2006 2.15x); 100% cold QoS on SPEC2006 1.25x |
| **Hardware Cost** | 376 bits/ch (188 B across 4 ch, warm\_off\_gb02) compact RTL; 0 FPUs (1 shared 35b iterative divider @ \~2.2% of tREFI); 0 DRAM-die/pin changes |
| **Rigor & Handoff** | Workloads: SPEC CPU2006 (mix0 + Low/Med/High) & SPEC CPU2026 (2 balanced mixes) \| 3 seeds {0,1,2} (seed 0 done), \>= 10 PIM jobs (`6M` on 2.15x/3.0x) \| Share Overleaf with phrangboklang@iitg.ac.in |

| Key Structural Upgrades Over the Initial Skeleton • Complete Mechanism Coverage (§4): Integrates Rank-Scoped Non-PREA BLP (with protect\_actq\_banks) and PREA-Lookahead alongside Slack-Aware QoS and Decoupled Adaptive Lending—reflecting the actual drivers of the \+12.14% 6M SPEC2006 2.15x IPC gain, 36%–76% Mode\_PREA reduction, and zero Useless\_ACTs. • Quantitative Stall Motivation (§3): Anchors Motivation in the 7-category DRAM stall breakdown (49%–63% serialized bank timing & re-activations, 30%–34% PREA turnaround, 4%–18% turn-end drain) and the AT-BLC (rank) control (11.0314 vs. 11.0889 IPC at 6M) proving rank-scope tracking alone is insufficient. • Zero-Per-Suite-Tuning Headline Design (§4, §6): Locks one fixed headline configuration across 1.25x–3.00x and places warm\_start \+ guard-band (gb02/gb03/gb04) cleanly in §6.5 Sensitivity as an optional strict-SLA margin knob. • Reviewer-Auditable Cost & Fixed-Point Validation (§4.6, §6.6): Embeds the exact 188 B compact RTL vs. 365 B literal C++ audit, timing-path split (800 MHz CK vs. 3.90 us tREFI), and 36,931-epoch Q0.16/Q4.12 replay (99.66% boundary agreement). |
| :---- |

**1\. Introduction**

▪  **Problem & Context:** Concurrent host CPU and Processing-in-Memory (PIM) execution on mobile/edge LPDDR5-PIM suffers severe host slowdown due to destructive all-bank PREA mode switches and coarse turn arbitration.

▪  **Limitations of Prior Work (ComPASS / AT-BLC):** Channel-wide mode locking serializes dual-rank channels; fixed 0.90T progress pacing with static P \= 64 fails under tight deadlines (0% QoS at 1.25x; 95.45% on SPEC2026 1.50x) while over-constraining host turns on moderate/loose targets; statically raising P to 128 or 256 degrades host IPC on latency-sensitive workloads (-6.17% already at 2M P \= 128 on SPEC2026 2.15x; \-16.0% at P \= 256 on SPEC2026 1.25x).

▪  **Key Insight & Solution (E-BLC):** A single host-controller-only policy coordinating four orthogonal mechanisms—rank-scoped non-PREA BLP, bounded PREA-lookahead, fixed-point slack-aware QoS pacing with elastic P in {64, 128, 256}, and decoupled adaptive row-hit lending—with zero DRAM-chip or pin modifications beyond ComPASS.

▪  **Summary of Contributions:** Four concrete contributions:

–  **1\.** Cycle-accurate JESD209-5C LPDDR5-6400 stall decomposition quantifying co-execution wastage (Bank\_Timing, PREA nRPab/tRAS, Turn\_Drain) under rigorous fixed-schedule periodic release evaluation.

–  **2\.** Design of E-BLC uniting rank-scoped BLP (protect\_actq\_banks), O(1) PREA-lookahead, Q0.16/Q4.12 slack-aware N/P control, and decoupled adaptive lending (job\_lent\_ticks / epoch\_lent\_ticks).

–  **3\.** Hardware cost audit and fixed-point verification: 376 bits/channel (188 B across 4 channels, warm\_off\_gb02) compact RTL, zero FPUs, and 99.66% threshold agreement over 36,931 tREFI epochs.

–  **4\.** Cross-suite evaluation (SPEC CPU2006 & SPEC CPU2026, 1.25x–3.00x, `6M` on loose targets): 100% QoS across all 8/8 feasible regimes (-3.89 pp mean slowdown / \+5.83% IPC; up to \+12.14% IPC on 6M SPEC2006 2.15x), 100% cold-start QoS on SPEC2006 1.25x (95.45% Ch-QoS cold / 100% with warm+gb02 on SPEC2026 1.25x), and 36%–76% fewer Mode PREAs (with 3-seed sweep in progress).

**2\. Background**

**2.1 LPDDR5-PIM Organization and Host/PIM Mode Switching**

▪  **DRAM Architecture:** 4-channel, 2-rank, 16-bank/rank (4x4 bank groups) LPDDR5-6400 (LPDDR5\_8Gb\_x16 \= 8.00 GiB total; 12Gb\_x16 \= 12 GiB variant), 800 MHz CK / 3200 MHz WCK (4:1 CKR), 32 B BL16 bursts, and 64 B split host cache lines (host\_line\_bursts \= 2).

▪  **Mode-Switch Semantics:** ComPASS PIM-ACT activates all banks of a target rank simultaneously (+4 WCK decode penalty), requiring all open banks to be closed via PREA (nRPab \= 68 WCK, nRAS \= 136 WCK, nRTP \= 24 WCK). Dual-rank channels already carry independent chip selects (CS0/CS1), making per-rank PREA natively JEDEC-legal with zero DRAM-die changes.

**2.2 Prior Co-Execution Schedulers (FR-FCFS, PAR-BS, ST-BLC, AT-BLC)**

▪  **Shared-Queue Baselines:** FR-FCFS and Batch (PAR-BS, batch \= 64\) share a 64-entry readq (50% vs. 100% PIM occupancy cap), suffering either PIM deadline starvation (50% cap) or host bandwidth collapse (100% cap: 0.02 GB/s active host BW).

▪  **ComPASS Balancers:** ST-BLC and AT-BLC route PIM micro-requests to a dedicated 2-entry pim\_q and alternate symmetric 32 B burst quotas (P \= 64, N in \[16, 128\]). AT-BLC adapts N once per tREFI (12,480 WCK \= 3.90 us) using fixed 0.90T progress tracking (delta \= (r\_cur \- r\_exp)/r\_exp, step d \= 8, deadband lambda \= 0.01, host\_util \> 0.50).

**3\. Motivation: Where Co-Execution Time Goes & Why AT-BLC Falls Short**

**3.1 Fixed Periodic Release Schedule vs. Slipping Release**

▪  **Evaluation Rigor:** Under slipping release, late jobs push future arrivals back and conceal cumulative SLA drift. Real periodic PIM workloads follow a fixed release schedule (s\_0 \+ j \* T / duty, duty \= 0.83) where expired unfinished tail jobs count as misses.

**3.2 Where DRAM Cycles Are Wasted (7-Category Stall Decomposition)**

▪  **Quantifying AT-BLC Extra Cycles Over Host-Only:** Across 1.25x–3.00x on both suites, AT-BLC's extra DRAM cycles decompose into three dominant wastage sources:

–  **Serialized Bank Timing & Row Re-Activations (48.6%–63.1% of extra cycles):** Channel-wide mode locks stall both ranks and wipe open host rows every switch, inflating host ACTs (`108k -> 248k–482k` at 2M and `312k -> 481k–563k` at 6M on SPEC2026) and causing `19k–67k` Useless\_ACTs across `1.50x–3.00x` on SPEC2006.

–  **Mode-Switch PREA Turnaround (30.4%–33.8% of extra cycles):** `18.4%–21.1%` sits in post-PREA nRPab stalls and `10.9%–13.6%` in pre-PREA tRAS/tWR/tRTP drains—consuming up to `27.3%` (`389k` Mode PREAs on SPEC2006) and `26.4%` (`277k` Mode PREAs on SPEC2026) of total DRAM runtime at 1.25x.

–  **Turn-End Draining (3.5%–18.2% of extra cycles):** Draining paired 64 B host lines and actq entries at every N/P turn handoff (`9.7%–18.2%` on SPEC2006, `3.5%–5.7%` on SPEC2026) stalls the channel for `27–59` cycles per Mode\_PREA (`~55–118` cycles per full host–PIM turn pair) on SPEC2006.

**3.3 Why Rank-Scope Alone Fails and Why No Static P Works**

▪  **Naive Rank-Scope Control:** Enabling per-rank mode tracking without cross-rank overlap (`AT-BLC rank`) actually reduces `SPEC2006 2.15x` (6M) IPC from `11.0889` to `11.0314` (`38.66% -> 38.98%` SD; and `13.0139 -> 12.9529` at `3.0x`) due to uncoordinated rank switches—proving scope change alone is not the source of E-BLC's gains.

▪  **Static P Feasibility Dilemma:** Static P \= 64 hits a hard floor (0% QoS at 1.25x, 95.45% on SPEC2026 1.50x). Conversely, static P \= 128 already regresses 2M SPEC2026 2.15x IPC by \-6.17% (39.5019 \-\> 37.0638) due to ROB/MSHR starvation while still failing 1.25x QoS (96.15% SPEC2006 / 93.94% SPEC2026), and static P \= 256 recovers 1.25x QoS only at \-16.0% SPEC2026 IPC loss (34.9432 \-\> 29.3465) while clamping max host:PIM turn ratio at \<= 1:2 (`N_max = 128`) on looser targets.

**3.4 Closed-Loop Cancellation of Naive Row-Hit Lending**

▪  **Feedback Cancellation:** Adding demand-driven row-hit lending directly on top of AT-BLC causes AT-BLC's 0.90T loop to pull base\_N down proportionally (`46.61 -> 39.56` at 2M; `45.99 -> 39.57` at 6M on SPEC2006 2.15x), neutralizing throughput gains. Under eblc\_qos without decoupling and delta \> lambda gating, adaptive lending over-borrows 16k–21k bursts at 2M and regresses IPC (10.7551 \-\> 10.3588 on 2M SPEC2006 2.15x).

**4\. Proposed Design: Elastic Bank-Level Concurrent (E-BLC) Controller**

**4.1 Architecture Overview and Design Invariants**

▪  **Unified Decoupled Pipeline:** Coordinates four orthogonal modules across three timing domains: (a) per-cycle CA arbitration (BLP \+ PREA-lookahead), (b) turn-boundary quota extensions (lending \+ P selection), and (c) once-per-tREFI (3.90 us) fixed-point QoS/lending updates.

▪  **Strict Verification Invariants:** Zero PREA commands on BLP bypasses (assert-enforced), exact host\_util \<= 1.0000 accounting across all BLP/QoS/Full runs, zero address overflows, and verified bit-for-bit parity with AT-BLC (all 16 cores' record\_cycs and 4-channel timelines) when E-BLC flags are off or max\_epoch\_lend \= 0\.

**4.2 Rank-Scoped Non-PREA BLP and actq Bank Protection**

▪  **Cross-Rank Overlap:** Maintains per-rank mode (rank\_in\_pim\_mode\[2\]) and active PIM row (rank\_active\_pim\_row\[2\]). During idle CA cycles on the active turn's rank, issues ready non-PREA requests from the idle sibling rank while tagging them with a 1-bit is\_blp\_bypass flag so they do not distort turn quotas or epoch\_host\_served.

▪  **actq Bank Protection (protect\_actq\_banks):** Prevents incoming requests from closing a bank that holds a promoted activation in actq, eliminating Useless\_ACTs (dropping from `20k–67k` on SPEC2006 [`19k–24k` at 2M] in AT-BLC to `0` across all 10 regimes).

**4.3 Bounded PREA-Lookahead (eblc\_prea\_look)**

▪  **O(1) Pending-Work State:** Maintains per-rank read/write/actq counters and 8-bit saturating nRAS \= 136 WCK down-timers.

▪  **Two Zero-Violation Mechanisms:** (1) Zero-cost open-row host RD drain during mandatory tRAS pre-PREA waits whenever clk \+ nRTP \<= ras\_done; (2) bounded Mode\_PREA vetoes (\<= 2 open-row host bursts/turn) gated off whenever qos\_at\_risk is asserted.

**4.4 Slack-Aware QoS Pacing and Elastic P-Escalation (eblc\_qos)**

▪  **Fixed-Point Slack Predictor:** Tracks recent epoch PIM service rate via shift-add EMA (alpha \= 0.25, unsigned Q0.16), blends 50/50 with cumulative job rate, projects remaining ticks (pim\_rem / rate\_eff), and computes signed Q4.12 slack ratio with \[-8.0, \+7.9998\] saturation clamping.

▪  **Hysteresis FSM & Elastic P in {64, 128, 256}:** Three-tier slack hysteresis (low \= 0.00, recover \= 0.03, high\_exit \= 0.04, high \= 0.06) drives PD-damped N\_limit adaptation, gates opportunistic host BLP/lending during qos\_at\_risk, and escalates row-aligned PIM turn quota P \-\> 128 \-\> 256 only when N\_limit \<= N\_min and slack drops below trigger thresholds (-0.005 / \-0.02), holding boost until slack recovers.

▪  **Optional Strict-SLA Margin Knob (§6.5):** Cold-start at default gb00 serves as the single headline policy; warm-start carry-over \+ guard-bands (gb02/gb03/gb04) are evaluated separately in §6.5 for ultra-tight 1.25x deployments.

**4.5 Decoupled Adaptive Row-Hit Lending**

▪  **Demand-Driven 64 B Extensions:** Extends host turns only when a queued same-mode row hit exists, in paired 2-burst (64 B) cache-line steps (max\_turn\_lend \= 16, clamped by N\_max \= 128), achieving 99.99%–100.00% lent-burst consumption.

▪  **Adaptive Epoch Cap & base\_N Decoupling:** Selects epoch lend cap over {0, 32, 64} per tREFI with 2-epoch cooldown and mandatory delta \> blc\_lambda gate. Tracks job\_lent\_ticks (22b) and epoch\_lent\_ticks (14b) plus decoupled base\_qos\_smoothed\_rate to exclude lent-turn cycles from pullback denominators while still requiring real headroom to increase N\_limit—cutting SPEC2006 2.15x over-lending from `16,174` coupled bursts (`~2,157`/job at 2M) to `1,556` bursts across `20` jobs (`~75`/job at 6M, `-96.5%` per-job).

**4.6 Hardware Implementation and Cost (Table 2\)**

▪  **Incremental Storage:** 376 bits/channel (47.0 B) compact RTL \= 1,504 bits (188 B) across 4 channels for warm\_off\_gb02 (\< 5% of host request-queue metadata alone; literal C++ struct \= 730 b/ch \= 365 B total; optional shared CSRs \= 118 b \= 14.8 B SoC-wide; 0 DRAM-die/pin bits; +2b/ch \= 189 B if warm\_start=on).

▪  **Zero-FPU Arithmetic:** Multiplier-free shift-add EMA \+ one shared 35-bit unsigned restoring divider (+ sign bit) executing up to 8 sequential divides in \~270–280 WCK cycles once per 12,480-cycle tREFI (\~2.2% divider duty cycle, completely off the 800 MHz CK arbitration path).

**5\. Experimental Methodology**

**5.1 System Configuration (Table 1\)**

▪  **Simulator & Timing:** Cycle-accurate Ramulator configured with 16 OOO cores (4-wide, 128-entry ROB), 4-channel / 2-rank / 16-bank LPDDR5-6400 (JESD209-5C Table 339 WCK timings, 8.00 GiB, 51.2 GB/s peak, 3:4 CPU:DRAM @ 2.40 GHz), addr\_map\_fix \= on, host\_line\_bursts \= 2, 200K-inst warmup.

▪  **Seeding & Job Count Rigor:** Random 4 KB page translation swept across 3 deterministic seeds {0, 1, 2} (`--random-seed` wired in `Memory.h` with `srand` `+1` offset so seed 1 differs from seed 0); ablation and sensitivity studies (§6.3, §6.5) are evaluated on Seed 0; periodic PIM release (`pim_work = 65,536/ch`, `duty = 0.83`, `PIM-Only = 709,928` ticks); unified elevated instruction limit on `2.15x & 3.00x` (`6,000,000` [`6M`] instructions/core uniformly across both SPEC2006 and SPEC2026) ensuring **`12–29` completed PIM jobs per regime (`>= 10` jobs)**.

**5.2 Workloads and Mixes**

▪  **SPEC CPU2006:** 16-core mixed workload (`mix0`, 16 traces) plus Low, Medium, and High 16-core host-intensity stress mixes.

▪  **SPEC CPU2026:** All 26 rate (\*\_r) benchmarks (intrate \+ fprate, L3-filtered via Intel Pin 3.30) grouped into 2 balanced 16-core mixes.

**5.3 Baseline Policies and Ablation Controls**

▪  **Baselines:** Baseline (Host Standalone), FR-FCFS (50% & 100% shared-queue cap), Batch / PAR-BS (50% & 100% cap), ST-BLC (N64/P64 and tight-target N16/P128), and AT-BLC (P \= 64, P \= 128, P \= 256).

▪  **Ablation Controls:** AT-BLC (rank), AT-BLC (rank \+ protect\_actq), \+BLP, \+QoS, \+PREA-Lookahead, coupled vs. decoupled lending (off / s32 / s64 / adapt), and unified headline E-BLC.

**5.4 Evaluation Metrics and Statistical Rigor**

▪  **Metrics:** Fixed-schedule Job & Channel QoS%, Worst/T, P95/T, Aggregate Host IPC & Slowdown%, Weighted Speedup, Harmonic Speedup, Worst-Core Slowdown, Mode PREAs, Useless\_ACTs, and 7-category mutually exclusive Stall\_\* cycles.

▪  **Statistical Reporting:** 3-seed mean ± std across mixes, paired Wilcoxon signed-rank tests across cores/benchmarks, and strict iso-QoS (\>= 99%) host slowdown comparisons.

**6\. Evaluation Results**

**6.1 PIM QoS Across Target Multipliers (1.25x to 3.00x)**

▪  **Feasible Regimes (1.50x–3.00x):** Unified E-BLC achieves 100.0% Job & Channel QoS across all 8/8 regimes—eliminating AT-BLC's 95.45% deadline miss at SPEC2026 1.50x while FR-FCFS, PAR-BS, and ST-BLC fail at 1.50x–2.15x.

▪  **Ultra-Tight 1.25x Regime:** Where AT-BLC (P \= 64\) gets 0.0% QoS (1.198x / 1.268x worst), unified cold-start E-BLC achieves 100.0% Job & Channel QoS on SPEC2006 (Wrst/Tgt \= 0.999x) and 87.88% Job / 95.45% Channel QoS on SPEC2026 (Wrst/Tgt \= 1.005x).

**6.2 Host Throughput and Fairness at Equal QoS**

▪  **Headline Gains vs. AT-BLC (P \= 64):** Across `1.50x–3.00x` (`2M` tight + `6M` loose), E-BLC cuts mean host slowdown by **`-3.89 pp` (`+5.83%` IPC)**, peaking at **`+12.14%` IPC (`-7.45 pp` slowdown; Worst-Core `55.80% -> 45.77%`)** on `6M` SPEC2006 2.15x and **`+5.05%` IPC (`-4.13 pp`)** on SPEC2026 1.50x (`+2.57%` IPC / `-2.29 pp`, Worst-Core `52.29% -> 48.10%` on `6M` SPEC2026 2.15x).

▪  **Comparison vs. Static AT-BLC (P \= 128/256) & 100% Shared-Queue:** On the 2M parameter sweep at 2.15x, decoupled E-BLC beats `AT-BLC (P = 128)` by `+10.70%` IPC on SPEC2006 and `+9.75%` IPC on SPEC2026 (`6M` `P=128/256` baselines queued in Checklist #2), while avoiding 100%-cap FR-FCFS/PAR-BS host starvation (`45.7%–50.6%` slowdown; `0.02 GB/s` active host BW).

**6.3 Component Ablation and Scope Isolation**

▪  **Stepwise Waterfall:** Separates `Delta_Scope` (`AT-BLC channel -> AT-BLC rank`: negative on all 5 SPEC2006 multipliers) from `protect_actq_banks`, cross-rank BLP, slack-aware QoS, PREA-lookahead, and decoupled adaptive lending.

▪  **Coupled vs. Decoupled Lending:** Demonstrates how `base_N` decoupling + `delta > lambda` gating eliminates over-lending regressions (`SPEC2006 2.15x`: `10.3588 -> 10.8008` IPC at 2M, `12.4355` IPC at 6M; `SPEC2006 3.0x`: `11.5223 -> 11.8089` at 2M, `13.8522` at 6M), matching or beating `Full (lend=off)` on `5/8` feasible regimes (within `[-0.08%, +0.19%]` across all `8/8`).

**6.4 Command Overhead and Stall Breakdown**

▪  **PREA & Activation Reduction:** Cuts Mode PREAs by **`36.2%–42.1%`** (`1.50x–3.00x`, `-38.9%` avg) and **`74.9%–76.0%`** (`1.25x`), reduces `PREA_Stall_Cycles` by **`14.9%–33.1%` (`1.50x–3.00x`) and `58.0%–59.6%` (`1.25x`)**, and eliminates `Useless_ACTs` (`0` across all 10 regimes).

▪  **Residual Bottleneck Insight:** Identifies `Stall_QoS_BLP_Gated` (**`10.1%–37.6%`** of total DRAM cycles across `1.25x–1.50x`: `37.6%` / `28.1%` on SPEC2006, `26.0%` / `10.1%` on SPEC2026) as the deliberate shared-DQ/CA safety ceiling under tight deadlines.

**6.5 Sensitivity Studies**

▪  **Host Intensity & Clock Ratio:** Evaluates E-BLC across SPEC2006 Low / Medium / High intensity mixes, secondary 3.20 GHz (1:1) CPU:DRAM clock ratio, and 50% vs. 100% shared-queue caps.

▪  **1.25x Strict-SLA Margin Knob:** Sweeps cold-start vs. warm\_start and guard-bands gb00–gb04, showing warm \+ gb02 closes SPEC2026 1.25x to 100.0% Job & Channel QoS (Wrst/Tgt \= 0.999x) and explaining why warm\_start without guard-band exits early.

▪  **Lending Cap Sensitivity:** Compares off, static 32, static 64, and decoupled adaptive {0, 32, 64} across regimes.

**6.6 Hardware Overhead and Fixed-Point Verification**

▪  **Cost & Replay Summary:** Presents Table 2 (188 B compact RTL vs. 365 B literal C++; 0 FPUs; 0 extra DRAM bits) and end-to-end fixed-point replay over 36,931 deduplicated tREFI epochs (0.0674% max Q0.16 rate error, 0.000820 max Q4.12 slack error, 0 saturation clamps, 99.66% at\_risk / 99.64% tier agreement).

**7\. Related Work**

▪  **PIM Architectures & Protocols:** HBM-PIM, GDDR6-AiM, UPMEM, and ComPASS (PIM-ACT / ST-BLC / AT-BLC).

▪  **Memory Scheduling & QoS/Fairness:** FR-FCFS, PAR-BS, TCM, BLISS, Atlas, and deadline/slack-aware heterogeneous memory controllers.

▪  **Rank/Bank Parallelism & Precharge Management:** Rank-level parallelism, bank-group interleaving, and row-buffer/precharge lookahead techniques.

**8\. Conclusion**

▪  **Synthesis:** E-BLC achieves 100% QoS across all feasible LPDDR5-PIM regimes and pushes tight 1.25x deadlines into feasibility with substantial host IPC and worst-core fairness gains, at just 188 B of host-controller storage and zero DRAM modifications.

▪  **Future Direction:** DQ-free cross-rank shadow row preparation (PRE/ACT during Stall\_QoS\_BLP\_Gated and PIM prep during Stall\_Turn\_Drain) to reclaim the remaining shared-bus idle CA slots.

**Reference Snapshot: Verified JESD209-5C Headline Results (Seed 0\)**

*Anchor metrics verified from frozen JESD209-5C baselines (`2M` on `1.25x–1.75x`; `6M` `12–29` PIM jobs on `2.15x–3.00x` per `6c48f51` / `5090472`) and `decoupled_and_tight_qos/` (3-seed `{0,1,2}` mean +/- std sweep pending).*

| Suite & Target | AT-BLC IPC (SD%) | E-BLC IPC (SD%) | Delta IPC (Delta SD) | WstCore (AT \-\> EB) | QoS% (AT \-\> EB) | Mode PREA Cut |
| :---- | ----: | ----: | ----: | :---: | :---: | ----: |
| **SPEC2006 1.25x\*** | 5.2643 (67.35%) | 5.1940 (67.79%) | \-1.34% (+0.44 pp) | 80.45% \-\> 74.29% | 0.0% \-\> 100.0% | \-75.9% |
| **SPEC2006 1.50x** | 6.9854 (56.68%) | 7.1596 (55.59%) | \+2.49% (-1.09 pp) | 67.95% \-\> 68.31% | 100.0% \-\> 100.0% | \-42.1% |
| **SPEC2006 1.75x** | 8.0995 (49.77%) | 9.0163 (44.08%) | \+11.32% (-5.69 pp) | 61.58% \-\> 57.43% | 100.0% \-\> 100.0% | \-37.9% |
| **SPEC2006 2.15x (`6M`)** | 11.0889 (38.66%) | 12.4355 (31.21%) | \+12.14% (-7.45 pp) | 55.80% \-\> 45.77% | 100.0% \-\> 100.0% | \-38.5% |
| **SPEC2006 3.00x (`6M`)** | 13.0139 (28.01%) | 13.8522 (23.37%) | \+6.44% (-4.64 pp) | 45.00% \-\> 35.67% | 100.0% \-\> 100.0% | \-41.0% |
| **SPEC2026 1.25x\*** | 34.9432 (23.21%) | 32.0531 (29.62%) | \-8.27% (+6.41 pp) | 83.80% \-\> 76.33% | 0.0% \-\> 87.9% (Ch 95.5%) | \-74.9% |
| **SPEC2026 1.50x** | 35.8480 (21.22%) | 37.6567 (17.09%) | \+5.05% (-4.13 pp) | 70.02% \-\> 69.63% | 95.5% \-\> 100.0% | \-36.2% |
| **SPEC2026 1.75x** | 38.1562 (15.95%) | 39.9424 (11.96%) | \+4.68% (-3.99 pp) | 63.64% \-\> 60.09% | 100.0% \-\> 100.0% | \-38.6% |
| **SPEC2026 2.15x (`6M`)** | 40.1380 (11.36%) | 41.1681 (9.07%) | \+2.57% (-2.29 pp) | 52.29% \-\> 48.10% | 100.0% \-\> 100.0% | \-37.6% |
| **SPEC2026 3.00x (`6M`)** | 41.9293 (7.36%) | 42.7463 (5.56%) | \+1.95% (-1.80 pp) | 39.09% \-\> 34.93% | 100.0% \-\> 100.0% | \-38.9% |
| **8-Regime Mean (1.5x–3x)** | **—** | **—** | **\+5.83% (-3.89 pp)** | **Consistent drop** | **7/8 \-\> 8/8 (100%)** | **\-38.9% avg** |

*\*At 1.25x, AT-BLC (P=64) fails every job (0% QoS) by letting host overrun PIM; E-BLC restores QoS via P \<= 256 escalation (SPEC2026 1.25x reaches 100.0% Job & Ch QoS at 31.2208 IPC with optional warm \+ gb02 in §6.5).*

**Draft Table 1: System & Simulation Configuration (§5.1)**

| Parameter | Configuration |
| :---- | :---- |
| **Host Processor** | 16 Out-of-Order cores, 4-wide issue/retire, 128-entry ROB, 2.40 GHz primary (3:4 CPU:DRAM; 3.20 GHz 1:1 sensitivity) |
| **Memory Organization** | LPDDR5-6400 (LPDDR5\_8Gb\_x16), 4 channels, 2 ranks/ch, 16 banks/rank (4x4 BGs), 32,768 rows, 2 KB row (8.00 GiB, 51.2 GB/s peak) |
| **JESD209-5C Timings (WCK)** | tCK\_sim \= 0.3125 ns (3200 MHz WCK / 800 MHz CK), nCL=68, nRCD=60, nRPpb=60, nRPab=68, nCWL=36, nRAS=136, nRC=196, nWR=112, nRTP=24, nREFI=12,480 (3.90 us) |
| **Controller Queues & Mapping** | 64-entry readq, 64-entry writeq, 32-entry actq, 2-entry pim\_q; RoBaRaCoCh (addr\_map\_fix=on, host\_line\_bursts=2); Random 4 KB translation (seeds {0,1,2}) |
| **PIM Workload & Deadlines** | 65,536 reqs/ch/job (32 B BL16), periodic release (duty \= 0.83), PIM-Only \= 709,928 ticks (0.2219 ms); Targets \= {1.25x, 1.50x, 1.75x, 2.15x, 3.00x} x PIM-Only |
| **Host Benchmarks** | SPEC CPU2006 (16-core mixes \+ Low/Med/High intensity) & SPEC CPU2026 (all 26 rate \*\_r traces across 2 balanced mixes); 200K-inst warmup; \>= 10 PIM jobs/regime |

**Draft Table 2: Incremental E-BLC Hardware Overhead over AT-BLC (§4.6, §6.6)**

| E-BLC Component | Incremental State per Channel | Compact RTL | Literal C++ | Logic Primitives & Timing Path |
| :---- | :---- | ----: | ----: | :---- |
| **Rank-Scoped BLP** | rank\_in\_pim\_mode (+1b), rank\_active\_pim\_row (+16b), is\_blp\_bypass tag (98b readq+actq+pim\_q; \+64b writeq literal) | 115 b (14.4 B) | 179 b (22.4 B) | 2-bit rank-mask XOR/AND \+ 1b tag mux (per-cycle CK) |
| **Slack QoS \+ P-Boost** | job\_sched\_elapsed (24b), prev\_epoch\_pim\_issued (17b), qos\_smoothed\_rate (16b Q0.16), last\_qos\_slack\_ratio (16b Q4.12), epoch\_cnt (8b), FSM/boost (11b warm\_off; +2b warm\_on) | 92 b (11.5 B) | 94 b (11.8 B) | Shift-add EMA (alpha=0.25), comparators, 1 shared 35b iterative divider (\~2.2% of tREFI) |
| **Decoupled Lending** | elastic\_quota (5b), lent\_consumed (5b), turn\_base\_N (8b), epoch\_lent\_bursts (7b), adapt/cooldown (4b), job/epoch\_lent\_ticks (22b+14b), decoupled EMA/slack (33b) | 98 b (12.3 B) | 98 b (12.3 B) | Small 5b–8b adders/comparators (turn-end & per-tREFI) |
| **PREA-Lookahead** | rd/wr/actq rank counters (40b), 2x8b nRAS=136 down-timers (16b), veto/defer FSM & age (15b); literal adds redundant bank\_cnt/bmp (+288b) | 71 b (8.9 B) | 359 b (44.9 B) | Up/down counters, zero-check NORs, 8b compare (per-cycle CK) |
| **Total (1 Channel)** | **Incremental host-controller storage over AT-BLC** *(warm\_off\_gb02)* | **376 b (47.0 B)** | **730 b (91.25 B)** | **Zero FPUs; 0 extra DRAM-die / pin bits** |
| **Total (4 Channels)** | **Full LPDDR5-6400 controller (excl. 118b / 14.8 B shared CSRs)** | **1,504 b (188 B)** | **2,920 b (365 B)** | **\< 5% of host request-queue metadata (\> 8 Kb/ch)** |

**Master Map of Figures and Tables**

| ID | Content & Visual Design | Section | Primary Data Source |
| :---: | :---- | :---: | :---- |
| **Fig. 1** | Dual-rank LPDDR5-PIM architecture diagram: per-rank CS0/CS1 mode states vs. channel-wide lock | 2.1 | Architectural diagram |
| **Fig. 2** | Timeline contrasting fixed periodic release (s\_0 \+ j \* period) vs. slipping release | 3.1 | Conceptual / pim\_jobs CSV |
| **Fig. 3** | Stacked 7-category DRAM stall breakdown (AT-BLC extra cycles over Baseline across 1.25x–3.00x) | 3.2 | compass\_evaluation\_metrics.csv |
| **Fig. 4** | Host slowdown vs. Worst/T Pareto frontier (ST-BLC N x P grid, AT-BLC P=64/128/256, FR-FCFS, PAR-BS) | 3.3 | parameter\_sweep\_2d\_np.csv \+ 1.25x runs |
| **Fig. 5** | base\_N over time: AT-BLC vs. coupled lending vs. decoupled adaptive lending (SPEC2006 2.15x) | 3.4, 4.5 | \*\_N\_timeline\_ch0.csv |
| **Fig. 6** | E-BLC controller block diagram separating per-cycle CA arbitration from per-tREFI Q0.16/Q4.12 control | 4.1 | Architectural diagram |
| **Fig. 7** | E-BLC turn-switching, cross-rank BLP, and PREA-lookahead decision flowchart | 4.2–4.5 | Controller.h scheduling flow |
| **Fig. 8** | Fixed-schedule Job & Channel QoS% across 1.25x–3.00x for SPEC2006 & SPEC2026 (3-seed mean \+/- std) | 6.1 | 3-seed evaluation matrix |
| **Fig. 9** | Host slowdown & Worst-Core slowdown at equal QoS (\>= 99%) across 1.25x–3.00x | 6.2 | 3-seed evaluation matrix |
| **Fig. 10** | Stepwise ablation waterfall (AT-BLC ch \-\> rank \-\> \+protect\_actq \-\> \+BLP \-\> \+QoS \-\> \+PREA \-\> E-BLC) | 6.3 | Ablation & decoupled matrix |
| **Fig. 11** | Mode PREA count, Useless\_ACTs, and stacked 7-category Stall\_\* cycles (AT-BLC vs. E-BLC) | 6.4 | compass\_evaluation\_metrics.csv |
| **Fig. 12** | Multi-panel sensitivity: host intensity (Low/Med/High), 3.2 GHz, 1.25x warm+gb00–gb04, lending caps | 6.5 | sensitivity folders & tight\_qos\_1.25x |
| **Table 1** | System, JESD209-5C LPDDR5-6400, workload mix, and PIM deadline configuration | 5.1 | LPDDR5.h & LPDDR5-PIM.cfg |
| **Table 2** | Incremental E-BLC hardware overhead (188 B compact RTL vs. 365 B literal C++) & timing paths | 4.6, 6.6 | eblc\_hardware\_cost\_and\_overhead.md |
| **Table 3** | Fixed-point (Q0.16/Q4.12) vs. IEEE-754 double replay accuracy across 36,931 tREFI epochs (optional) | 6.6 | Fixed-point replay script |

**Pre-Writing Action Checklist (Before Finalizing Sections 4 & 6\)**

| Priority | Action Item | Purpose / Requirement |
| :---: | :---- | :---- |
| **1 (High)** | Run `full_adapt` with `--eblc-qos-max-p-mult 4` on `1.50x–3.00x` (`decoupled_lending` used `P <= 128` while `1.25x` & `unified_gb04` used `P <= 256`) | Ensures every column (1.25x–3.00x) in the main headline tables uses one identical E-BLC CLI flag set |
| **2 (High)** | **`1.25x` Done** (`tight_125x_baselines/`: `ST-BLC N16/P{128,256}`, `AT-BLC P={128,256}`); **Pending:** run `AT-BLC P=128` & `P=256` at `6M` `2.15x` (and `3.00x`) | Satisfies supervisor baseline checklist & provides `6M`-matched apples-to-apples P ceiling comparison |
| **3 (High)** | **Seed 0 `6M` Done** (`12–29` PIM jobs at `2.15x` & `3.00x`); **Pending:** run seeds `{1, 2}` (`--random-seed`) with `6M` per-core across both suites (optional extra `SPEC2006 mix1` if needed) | Meets supervisor rigor target: \>= 2 mixes, 3 seeds, and \>= 10 completed PIM jobs per regime |
| **4 (Done)** | **`E-BLC` + `AT-BLC (rank)` controls Done** (`intensity_and_clock_sensitivity/`), plus **`AT-BLC (rank + protect_actq)` at `1.50x (2M)` & `2.15x (6M)`** under `eblc_blp/` | Completes Fig. 10 (scope-isolation waterfall) and Fig. 12 (sensitivity panel with rank controls) |
| **5 (Med)** | Create Overleaf project with Sections 1–8, Tables 1–2, and figure placeholders; share with phrangboklang@iitg.ac.in | Supervisor milestone handoff before full prose drafting |

