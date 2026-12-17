# `E-BLC` Section 4.2: QoS / Slack-Aware Control (`eblc_qos`) — Design, Calibration & Results

This document records the architecture, step-by-step development, review hardening, calibration, and verified cross-regime results of the **Section 4.2 QoS / slack-aware controller (`eblc_qos`)** implemented in [`ramulator/src/Controller.h`](../ramulator/src/Controller.h) and wired into [`ramulator/evaluate_policies.py`](../ramulator/evaluate_policies.py).

- **Step-by-Step Study Artifacts Index:** [`ramulator/results/section4_eblc/qos_study/README.md`](../ramulator/results/section4_eblc/qos_study/README.md)
- **Verification Summary Report:** [`ramulator/results/section4_eblc/qos_study/qos_verification_report.md`](../ramulator/results/section4_eblc/qos_study/qos_verification_report.md)

> **Isolation & Compatibility Scope:** Every scheduling and prediction change is strictly gated on `policy_type == PolicyType::E_BLC && eblc_qos` (and `!configs.is_pim_only()` at `Controller.h:1432`), keeping all baselines (`Baseline`, `FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`), `E-BLC (all flags off)`, `E-BLC (lending)`, and `E-BLC (blp)` (`eblc_qos = off`) completely untouched.

---

## 1. Control Design (`Controller.h`)

Unlike `AT-BLC`, which only adapts `N_limit` once per `tREFI` refresh epoch (`12,480` ticks) against a fixed `0.90T` progress rate (`effective_target_T = 0.90 * target_time_T`), `eblc_qos` controls scheduling directly from predicted remaining PIM completion slack (`slack = target_time_T - predicted_comp`):

1. **Hardware-Simple Slack Predictor (`Controller.h:1954-1980`):**
   - **Deadline-anchored elapsed time:** `sched_ref = (pim_job_sched_start_clk >= 0) ? pim_job_sched_start_clk : pim_job_start_clk`, so `log_elapsed = max(1L, clk - sched_ref)` incorporates prior-job schedule slip under periodic token releases (`pim_duty_cycle = 0.83`).
   - **Service-rate estimator:** Tracks epoch request delta `d_issued = pim_job_work_issued - prev_epoch_pim_issued` and smooths `recent_rate = d_issued / epoch_dt` using a lightweight hardware EMA (`qos_smoothed_rate = qos_ema_alpha * recent_rate + (1 - qos_ema_alpha) * qos_smoothed_rate`, default `qos_ema_alpha = 0.25`, shift-add `>> 2`), blended `50/50` with the job-cumulative rate (`cum_rate = pim_job_work_issued / log_elapsed`) after startup (`qos_rate_valid` waits for `d_issued > 0`, falling back to `(effective_target_T / total_pim_work)` inverse rate).
   - **Slack & trend:**
     $$\text{predicted\_rem} = \frac{\text{pim\_rem}}{\text{log\_qos\_rate}}, \quad \text{predicted\_comp} = \text{log\_elapsed} + \text{predicted\_rem}, \quad \text{log\_slack\_ratio} = \frac{\text{target\_time\_T} - \text{predicted\_comp}}{\text{target\_time\_T}}$$
     and per-epoch trend `sr_trend = log_slack_ratio - prev_sr` (`qos_epoch_cnt >= 2`).

2. **Hysteresis Tiers & Hold Deadband (`Controller.h:373-377, 1440-1460, 1981-2024`):**
   - **Calibrated Frozen Profile B Defaults:**
     - `eblc_qos_thresh_high = 0.06` (`tier 1`: allow extra host service `N_limit += blc_step` when `host_util > 0.50 && sr_trend >= -0.004`, or trim if `sr_trend < -0.020`)
     - `eblc_qos_thresh_high_exit = 0.04` (exit `tier 1` -> `tier 0`)
     - `eblc_qos_thresh_recover = 0.03` (**`[0.03, 0.06)` hold deadband** in `tier 0`, where `N_limit` only decrements if `log_slack_ratio < qos_thresh_recover || sr_trend < -0.015`, preventing steady moderate slack from dropping straight to `N_min`; also serves as recovery exit from `qos_at_risk`)
     - `eblc_qos_thresh_low = 0.00` (enter `qos_at_risk = true`, `qos_slack_tier = -1` after `qos_epoch_cnt >= 2`)
     - `eblc_qos_ema_alpha = 0.25` (clamped to `[0.01, 1.0]`)
   - **Monotonic Override Guard (`Controller.h:1455-1460`):** Any user/config overrides are automatically clamped to preserve `low < recover <= high_exit <= high`.
   - **At-Risk Fast Throttle (`qos_at_risk`):** Immediately halves `N_limit` (`max(N_min, min(N_limit / 2, N_limit - 2 * blc_step))`) on entry, steps down by `2 * blc_step` each subsequent at-risk epoch, and caps `compute_host_base_quota()` / `compute_host_turn_quota()` at `N_min` (`16` bursts) until `log_slack_ratio >= qos_thresh_recover`.

3. **Row-Aligned PIM Priority Escalation (`Controller.h:371-372, 499-508`):**
   - `compute_pim_turn_quota()` keeps PIM turns row-aligned (multiples of `P_limit = 64` columns per 2 KB LPDDR5 row), doubling `64 -> 128` (`min(256, max(P_limit, P_limit * 2))`) only when `qos_at_risk && qos_epoch_cnt >= (prev_job_p_boosted ? 2 : 3) && N_limit <= N_min && last_qos_slack_ratio < -0.06`.
   - `turn_P_limit` is latched at PIM turn start (`compute_pim_turn_quota()`) and cleanly reset on job completion, back-to-back rollover, post-warmup reset, and pause (`pim_idle`), while `cur_job_p_boosted` carries over into `prev_job_p_boosted` across consecutive jobs.

4. **Opportunistic Host Gating (`qos + lending` & `qos + blp`, `Controller.h:2305-2360`):**
   - **Row-Hit Lending Gate:** When `eblc_qos` and `eblc_lending` are both enabled, mid-turn extensions require `qos_slack_tier >= 1 && !qos_at_risk && last_epoch_delta > blc_lambda`. Blocked turn-end lend attempts increment `eblc_qos_blocked_lends_<ch>`.
   - **BLP Bypass Gate:** During `qos_at_risk`, Host BLP bypasses during PIM turns are suppressed (`eblc_qos_blocked_blp_cycles_<ch>` incremented per blocked cycle), while PIM-to-Host-turn BLP bypasses remain active to accelerate PIM drain.
   - **Balanced `host_util` Budget Accounting:** On host turn end, `turn_base_N` refreshes when `enable_lending || enable_blp || enable_qos` (`eblc_elastic_quota == 0`), and `epoch_host_budget` preserves `max(base_budget_q, min(consecutive_host, turn_base_N))` so mid-turn `qos_at_risk` clamping to `N_min` cannot artificially spike `host_util` (max observed across all runs is `1.0337`, vs `AT-BLC`'s `1.0039` from 64B drain tails, eliminating `2.50` spikes).

5. **Extended Telemetry (`evaluate_policies.py` & `N_timeline`):**
   - `_N_timeline_ch*.csv` appends `qos_rate,qos_slack_ratio,qos_tier,qos_at_risk`.
   - `.stats` and [`evaluate_policies.py`](../ramulator/evaluate_policies.py) export `QoS_At_Risk_Epochs` (`eblc_qos_at_risk_epochs_*`), `QoS_Blocked_Lends` (`eblc_qos_blocked_lends_*`), `QoS_Blocked_BLP_Cycles` (`eblc_qos_blocked_blp_cycles_*`), and `QoS_PIM_Boosted_Turns` (`eblc_qos_pim_boosted_turns_*`).

---

## 2. Step-by-Step Progression & Calibration

All step outputs live under [`ramulator/results/section4_eblc/qos_study/`](../ramulator/results/section4_eblc/qos_study/):

1. **[`step1_hardware_slack_predictor_and_parity/`](../ramulator/results/section4_eblc/qos_study/step1_hardware_slack_predictor_and_parity/):** Predictor-only instrumentation (`sched_ref`-anchored EMA + cumulative rate) with zero scheduling changes; verified exact parity with `AT-BLC` (`10.0948` IPC, `88,018` Mode PREAs, `100.0%` QoS in [`step1_slack_predictor_and_parity_summary.csv`](../ramulator/results/section4_eblc/qos_study/step1_hardware_slack_predictor_and_parity/step1_slack_predictor_and_parity_summary.csv)).
2. **[`step2_slack_driven_quota_and_opp_host_gate/`](../ramulator/results/section4_eblc/qos_study/step2_slack_driven_quota_and_opp_host_gate/):** Enabled `N_limit` quota adaptation, `qos_at_risk` throttling, PIM turn boost (`64 -> 128`), and opportunistic gating; revealed unlatched PIM boost causing `6,304` `PIM_Row_PREAs` at `2.15x` and blind lending/EMA edge cases ([`step2_slack_driven_quota_and_gate_summary.csv`](../ramulator/results/section4_eblc/qos_study/step2_slack_driven_quota_and_opp_host_gate/step2_slack_driven_quota_and_gate_summary.csv)).
3. **[`step3_edge_hardening_and_row_aligned_pim_turns/`](../ramulator/results/section4_eblc/qos_study/step3_edge_hardening_and_row_aligned_pim_turns/):** Latched row-aligned `turn_P_limit` (cutting `2.15x` `PIM_Row_PREAs` from `6,304` down to `212` and recovering `IPC = 10.3099`), added pause resets and `target_time_T > 0` guards, and validated across `SPEC2006` regimes ([`step3_edge_hardening_and_cross_regime_summary.csv`](../ramulator/results/section4_eblc/qos_study/step3_edge_hardening_and_row_aligned_pim_turns/step3_edge_hardening_and_cross_regime_summary.csv)).
4. **[`step4_threshold_calibration_and_blp_lending_ablation/`](../ramulator/results/section4_eblc/qos_study/step4_threshold_calibration_and_blp_lending_ablation/):** Added `last_epoch_delta > blc_lambda` safety to `lend_cond`, swept EMA `alpha ∈ {0.125, 0.25, 0.5}` and threshold profiles on `2.15x` & `1.50x` ([`step4_threshold_and_ema_calibration_sweep.csv`](../ramulator/results/section4_eblc/qos_study/step4_threshold_calibration_and_blp_lending_ablation/step4_threshold_and_ema_calibration_sweep.csv)), selected **Profile B (`0.06 / 0.04 / 0.00`, `alpha = 0.25`)** on the QoS-throughput Pareto frontier (since `0.04 / 0.02` dropped `Full 1.50x` QoS to `53.33%`), and quantified `BLP + Lending + QoS` synergy (`BLP+Lend32` without QoS failed `1.50x` at `21.43%` QoS while `Full 1.50x` hit `100.00%` QoS in [`step4_blp_lending_qos_ablation_summary.csv`](../ramulator/results/section4_eblc/qos_study/step4_threshold_calibration_and_blp_lending_ablation/step4_blp_lending_qos_ablation_summary.csv)).
5. **[`step5_final_review_fixes_and_cross_regime_verification/`](../ramulator/results/section4_eblc/qos_study/step5_final_review_fixes_and_cross_regime_verification/):** Applied final post-review fixes (`[0.03, 0.06)` tier-0 deadband via `qos_thresh_recover = 0.03`, `prev_job_p_boosted` carry-over reducing wait from `12` epochs to `3` / `2`, rollover `turn_P_limit` reset, `host_util` turn-end clamping, split `QoS_Blocked_Lends` / `QoS_Blocked_BLP_Cycles` stats, and monotonic override clamp guard).

---

## 3. Verification Gates & Final `SPEC CPU2006` Results (`Step 5`)

Sources: [`qos_verification_report.md`](../ramulator/results/section4_eblc/qos_study/qos_verification_report.md) and [`step5_final_review_fixes_cross_regime_summary.csv`](../ramulator/results/section4_eblc/qos_study/step5_final_review_fixes_and_cross_regime_verification/step5_final_review_fixes_cross_regime_summary.csv) (`2.40 GHz / 3:4` primary unless noted; live `SPEC2026` execution omitted locally as `ramulator/cputraces/spec2026_traces` has `0` traces on disk).

### 3.1 Compatibility & Accounting Gates (`SPEC2006 2.15x`)

| Gate / Check | Verified Outcome |
| :--- | :--- |
| **`[PARITY-PASS]` (`all_flags_off`)** | Exact bit-for-bit match vs. `AT-BLC` (`IPC = 10.2275`, `dram_cyc = 13,437,209`, 16-core `record_cycs` + 4-ch timelines exact). |
| **`[PARITY-PASS]` (`lending=on, max_epoch_lend=0`)** | Exact bit-for-bit match vs. `AT-BLC`. |
| **`[BLP-COMPAT-PASS]` (`rank, blp=on, qos=off`)** | Exact bit-for-bit match vs. [`ramulator/results/eblc_blp/spec2006_2.15_blp_only/`](../ramulator/results/eblc_blp/spec2006_2.15_blp_only/) (`IPC = 10.9340`, `DRAM_cyc = 12,579,167`, all 4-ch timelines exact). |
| **`host_util` Clamp & Deadband Check** | Max `host_util = 1.0337` across all Step 5 timelines (`0` mid-turn `2.50` collapse spikes). |
| **Monotonic Override Guard Check** | Inverted config override test (`inverted_guard_215`) clamped safely (`IPC = 11.1583`, `Wrst/T = 0.9836x`, `100.00%` QoS). |

### 3.2 Final Cross-Regime Results (`SPEC CPU2006`)

| Regime | Variant | Host IPC (`Slowdown`) | `MeanH_T` / `MeanP_T` | `Wrst/Tgt` (`Stdy/Tgt`) | `QoS %` | `Blocked Lends / BLP Cyc` | `Boosted Turns` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`2.15x`** | `AT-BLC (ch)` | `10.2275` (`38.85%`) | `39.86` / `64.00` | `0.9180x` (`0.9058x`) | `100.00%` | `0 / 0` | `0` |
| **`2.15x`** | `E-BLC (QoS)` | `10.3268` (`38.26%`) | `45.60` / `64.00` | `0.9686x` (`0.9627x`) | `100.00%` | `0 / 0` | `0` |
| **`2.15x`** | `E-BLC (BLP+QoS)` | **`11.1722`** (**`33.21%`**) | `42.51` / `64.00` | `0.9656x` (`0.9637x`) | `100.00%` | `0 / 71,022` | `0` |
| **`2.15x`** | `E-BLC (Full)` | `11.1601` (`33.28%`) | `42.70` / `64.00` | `0.9673x` (`0.9609x`) | `100.00%` | `15,262 / 64,950` | `0` |
| **`3.0x`** | `E-BLC (QoS)` | `11.6686` (`30.24%`) | `86.54` / `64.00` | `0.9690x` (`0.9654x`) | `100.00%` | `0 / 0` | `0` |
| **`3.0x`** | `E-BLC (Full)` | **`12.3156`** (**`26.37%`**) | `82.64` / `64.00` | `0.9674x` (`0.9637x`) | `100.00%` | `8,071 / 28,857` | `0` |
| **`High`** | `E-BLC (QoS)` | `2.7144` (`49.48%`) | `48.15` / `64.00` | `0.9708x` (`0.9615x`) | `100.00%` | `0 / 0` | `0` |
| **`High`** | `E-BLC (Full)` | **`3.0780`** (**`42.72%`**) | `45.45` / `64.00` | `0.9680x` (`0.9579x`) | `100.00%` | `23,467 / 58,850` | `0` |
| **`1.50x`** | `BLP+Lend32 (qos=off)` | `8.2436` *(raw)* | `16.27` / `64.00` | `1.0212x` (`1.0039x`) | **`21.43%` FAIL** | `0 / 0` | `0` |
| **`1.50x`** | `E-BLC (QoS)` | `7.4643` *(raw)* | `15.82` / `64.07` | `0.9656x` (`0.9606x`) | **`100.00%`** | `0 / 0` | `69` |
| **`1.50x`** | `E-BLC (BLP+QoS)` | **`7.8145`** *(raw)* | `15.80` / `64.08` | `0.9967x` (`0.9940x`) | **`100.00%`** | `0 / 7,141,164` | `82` |
| **`1.50x`** | `E-BLC (Full)` | **`7.8145`** *(raw)* | `15.80` / `64.08` | `0.9967x` (`0.9940x`) | **`100.00%`** | `24,962 / 7,141,164` | `82` |
| **`1.25x`** | `AT-BLC (ch)` | `5.8414` *(raw)* | `15.67` / `64.00` | `1.1653x` (`1.1508x`) | `0.00%` | `0 / 0` | `0` |
| **`1.25x`** | `E-BLC (QoS)` | `5.5903` *(raw)* | `15.46` / `83.58` | `1.0613x` (`1.0605x`) | `0.00%` | `0 / 0` | `25,423` |
| **`1.25x`** | `E-BLC (Full)` | `5.5987` *(raw)* | `15.43` / `86.17` | `1.0616x` (`1.0605x`) | `0.00%` | `23,204 / 48,640,840` | `28,359` |
| **`Med`** | `E-BLC (Full)` | `5.7431` *(raw)* | `43.03` / `64.00` | `0.9699x` (`0.9644x`) | `100.00%` | `10,785 / 46,853` | `0` |
| **`Low (8M)`** | `E-BLC (Full)` | `37.1030` *(raw)* | `27.53` / `64.00` | `0.9653x` (`0.9157x`) | `100.00%` | `1,492 / 72,641` | `0` |
| **`clk 1:1`** | `E-BLC (Full)` | `8.8802` *(raw)* | `42.30` / `64.00` | `0.9728x` (`0.9635x`) | `100.00%` | `14,927 / 94,022` | `0` |

### Key Conclusions

1. **Slack Margin Reclamation:** Replacing `AT-BLC`'s fixed `0.90T` progress rule with the hardware-simple EMA + cumulative predictor and `[0.03, 0.06)` hold deadband shifts steady/worst completion from `~0.906x–0.918x` to **`~0.961x–0.969x`**, consistently recovering **`4–6%`** extra host bandwidth across feasible regimes (`+0.97%` IPC QoS-only at `2.15x`, `+9.12%` with BLP+Full at `2.15x`, `+5.84%` at `3.0x`, and `+15.42%` on `High` vs. `AT-BLC`) while holding **`100.0%` QoS**.
2. **Enforcing QoS Under Tight Headroom (`1.50x`):** Whereas aggressive `BLP + Lending (32)` without `eblc_qos` collapses on `SPEC2006 1.50x` (`21.43%` QoS, `1.0212x` worst), `eblc_qos` suppresses `24,962` opportunistic lends and `7,141,164` risky Host-BLP bypass cycles and engages `82` row-aligned `P = 128` PIM turns to restore **`100.00%` QoS** (`0.9967x` worst) at higher IPC (`7.8145` vs. `AT-BLC` `7.5177`).
3. **Physical Bound Behavior at `1.25x`:** Even with `28,359` boosted `P = 128` turns and full opportunistic gating (`48.64M` blocked BLP cycles), `1.25x` (`875,128` ticks, `66.4%` effective PIM bus duty before `PREA` turnaround) shrinks `Worst/T` from `1.1653x` (`AT-BLC`) / `1.2253x` (`BLP+Lend32`) down to **`1.0616x`**, proving bounded-latency failure under `N_min = 16` without destabilizing control.
