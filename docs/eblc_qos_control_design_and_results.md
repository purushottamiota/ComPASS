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

3. **Row-Aligned PIM Priority Escalation with Hysteresis (`Controller.h`):**
   - `tREFI` epoch logic latches `qos_p_boost_active = true` once `qos_at_risk && qos_epoch_cnt >= (prev_job_p_boosted ? 2 : 3) && N_limit <= N_min && log_slack_ratio < -0.02`, and holds `qos_p_boost_active` until `!qos_at_risk` (slack recovered to `+0.03`). `compute_pim_turn_quota()` checks `qos_p_boost_active` cleanly, doubling `64 -> 128` (`min(256, max(P_limit, P_limit * 2))`) without chattering around `-0.06`.
   - `turn_P_limit` is latched at PIM turn start and cleanly reset on job completion, back-to-back rollover, post-warmup reset, and pause (`pim_idle`), while `cur_job_p_boosted` carries over into `prev_job_p_boosted` across consecutive jobs.

4. **Opportunistic Host Gating (`qos + lending` & `qos + blp`, `Controller.h`):**
   - **Row-Hit Lending Gate:** When `eblc_qos` and `eblc_lending` are both enabled, mid-turn extensions require `qos_slack_tier >= 1 && !qos_at_risk && last_epoch_delta > blc_lambda`. Blocked turn-end lend attempts increment `eblc_qos_blocked_lends_<ch>`.
   - **BLP Bypass Gate:** During `qos_at_risk`, Host BLP bypasses during PIM turns are suppressed (`eblc_qos_blocked_blp_cycles_<ch>` incremented per blocked cycle), while PIM-to-Host-turn BLP bypasses remain active to accelerate PIM drain.
   - **Exact `host_util` Transition Clamping:** On host turn end, `turn_base_N` refreshes when `enable_lending || enable_blp || enable_qos` (`eblc_elastic_quota == 0`), and `epoch_host_budget` preserves `max(base_budget_q, max(0, (int)consecutive_host - turn_lent_consumed))` so mid-turn `qos_at_risk` clamping to `N_min` never shrinks the denominator below non-lent bursts already served (`max host_util = 1.0000`, zero epochs `> 1.0`).

5. **Extended Telemetry (`evaluate_policies.py`, `verify_qos_results.py` & `N_timeline`):**
   - `_N_timeline_ch*.csv` appends `qos_rate,qos_slack_ratio,qos_tier,qos_at_risk`.
   - `.stats` and [`evaluate_policies.py`](../ramulator/evaluate_policies.py) export `Useless_ACTs` (`useless_activates_*_core`), `EBLC_QoS_At_Risk_Epochs`, `EBLC_QoS_Blocked_Lends`, `EBLC_QoS_Blocked_BLP_Cycles`, and `EBLC_QoS_PIM_Boosted_Turns`.
   - [`verify_qos_results.py`](../ramulator/verify_qos_results.py) runs full DRAM invariant gates and paired statistical tests (`Q1`–`Q4`, Wilcoxon signed-rank + paired `t` + 10,000 bootstrap `95%` CI + Holm-Bonferroni correction).

---

## 2. Step-by-Step Progression & Calibration

All step outputs live under [`ramulator/results/section4_eblc/qos_study/`](../ramulator/results/section4_eblc/qos_study/):

1. **[`step1_hardware_slack_predictor_and_parity/`](../ramulator/results/section4_eblc/qos_study/step1_hardware_slack_predictor_and_parity/):** Predictor-only instrumentation (`sched_ref`-anchored EMA + cumulative rate) with zero scheduling changes; verified exact parity with `AT-BLC` (`10.0948` IPC, `88,018` Mode PREAs, `100.0%` QoS in [`step1_slack_predictor_and_parity_summary.csv`](../ramulator/results/section4_eblc/qos_study/step1_hardware_slack_predictor_and_parity/step1_slack_predictor_and_parity_summary.csv)).
2. **[`step2_slack_driven_quota_and_opp_host_gate/`](../ramulator/results/section4_eblc/qos_study/step2_slack_driven_quota_and_opp_host_gate/):** Enabled `N_limit` quota adaptation, `qos_at_risk` throttling, PIM turn boost (`64 -> 128`), and opportunistic gating; revealed unlatched PIM boost causing `6,304` `PIM_Row_PREAs` at `2.15x` and blind lending/EMA edge cases ([`step2_slack_driven_quota_and_gate_summary.csv`](../ramulator/results/section4_eblc/qos_study/step2_slack_driven_quota_and_opp_host_gate/step2_slack_driven_quota_and_gate_summary.csv)).
3. **[`step3_edge_hardening_and_row_aligned_pim_turns/`](../ramulator/results/section4_eblc/qos_study/step3_edge_hardening_and_row_aligned_pim_turns/):** Latched row-aligned `turn_P_limit` (cutting `2.15x` `PIM_Row_PREAs` from `6,304` down to `212` and recovering `IPC = 10.3099`), added pause resets and `target_time_T > 0` guards, and validated across `SPEC2006` regimes ([`step3_edge_hardening_and_cross_regime_summary.csv`](../ramulator/results/section4_eblc/qos_study/step3_edge_hardening_and_row_aligned_pim_turns/step3_edge_hardening_and_cross_regime_summary.csv)).
4. **[`step4_threshold_calibration_and_blp_lending_ablation/`](../ramulator/results/section4_eblc/qos_study/step4_threshold_calibration_and_blp_lending_ablation/):** Added `last_epoch_delta > blc_lambda` safety to `lend_cond`, swept EMA `alpha ∈ {0.125, 0.25, 0.5}` and threshold profiles on `2.15x` & `1.50x` ([`step4_threshold_and_ema_calibration_sweep.csv`](../ramulator/results/section4_eblc/qos_study/step4_threshold_calibration_and_blp_lending_ablation/step4_threshold_and_ema_calibration_sweep.csv)), selected **Profile B (`0.06 / 0.04 / 0.00`, `alpha = 0.25`)** on the QoS-throughput Pareto frontier (since `0.04 / 0.02` dropped `Full 1.50x` QoS to `53.33%`), and quantified `BLP + Lending + QoS` synergy (`BLP+Lend32` without QoS failed `1.50x` at `21.43%` QoS while `Full 1.50x` hit `100.00%` QoS in [`step4_blp_lending_qos_ablation_summary.csv`](../ramulator/results/section4_eblc/qos_study/step4_threshold_calibration_and_blp_lending_ablation/step4_blp_lending_qos_ablation_summary.csv)).
5. **[`step5_final_review_fixes_and_cross_regime_verification/`](../ramulator/results/section4_eblc/qos_study/step5_final_review_fixes_and_cross_regime_verification/):** Applied post-review fixes (`[0.03, 0.06)` tier-0 deadband via `qos_thresh_recover = 0.03`, `prev_job_p_boosted` carry-over reducing wait from `12` epochs to `3` / `2`, rollover `turn_P_limit` reset, split `QoS_Blocked_Lends` / `QoS_Blocked_BLP_Cycles` stats, and monotonic override clamp guard).
6. **[`step6_p_boost_hysteresis_and_statistical_verification/`](../ramulator/results/section4_eblc/qos_study/step6_p_boost_hysteresis_and_statistical_verification/):** Added `qos_p_boost_active` hysteresis (unlocking `MeanP_T = 120.26`, `Stdy/Tgt = 0.9955x`, `80.0%` sys / `95.0%` ch QoS on `SPEC2006 1.25x`), replaced `min(consecutive_host, turn_base_N)` with `max(0, consecutive_host - turn_lent_consumed)` (`Max host_util = 1.0000`), wired `Useless_ACTs` into `evaluate_policies.py`, and ran [`verify_qos_results.py`](../ramulator/verify_qos_results.py) ([`qos_statistical_and_dram_report.md`](../ramulator/results/section4_eblc/qos_study/step6_p_boost_hysteresis_and_statistical_verification/qos_statistical_and_dram_report.md), [`qos_hypothesis_tests.csv`](../ramulator/results/section4_eblc/qos_study/step6_p_boost_hysteresis_and_statistical_verification/qos_hypothesis_tests.csv)).

---

## 3. Verification Gates & Final `SPEC CPU2006` Results (`Step 6`)

Sources: [`qos_verification_report.md`](../ramulator/results/section4_eblc/qos_study/qos_verification_report.md), [`qos_statistical_and_dram_report.md`](../ramulator/results/section4_eblc/qos_study/step6_p_boost_hysteresis_and_statistical_verification/qos_statistical_and_dram_report.md), and [`qos_hypothesis_tests.csv`](../ramulator/results/section4_eblc/qos_study/step6_p_boost_hysteresis_and_statistical_verification/qos_hypothesis_tests.csv) (`2.40 GHz / 3:4` primary unless noted; live `SPEC2026` execution omitted locally as `ramulator/cputraces/spec2026_traces` has `0` traces on disk).

### 3.1 Compatibility, DRAM & Accounting Gates (`SPEC2006`)

| Gate / Check | Verified Outcome |
| :--- | :--- |
| **`[PARITY-PASS]` (`all_flags_off` & `max_epoch_lend=0`)** | Exact bit-for-bit match vs. `AT-BLC` (`IPC = 10.2275`, `dram_cyc = 13,437,209`, 16-core `record_cycs` + 4-ch timelines exact). |
| **`[BLP-COMPAT-PASS]` (`rank, blp=on, qos=off`)** | Exact bit-for-bit match vs. [`ramulator/results/eblc_blp/spec2006_2.15_blp_only/`](../ramulator/results/eblc_blp/spec2006_2.15_blp_only/) (`IPC = 10.9340`, `DRAM_cyc = 12,579,167`, `Useless_ACTs = 0`, all 4-ch timelines exact). |
| **`GATE_UTIL_LEND` (`max_host_util <= 1.004`)** | **`PASS`** across **every** regime (`Max host_util = 1.0000`, `0` rows `> 1.0` after `epoch_host_budget` clamp fix). |
| **`GATE_DRAM` (`Useless_ACTs` ratio, `cap_insts`)** | **`PASS`** across all 5 regimes (`Useless_ACTs` ratio `0.846..1.075` on `QoS`-only, `0` on `BLP`/`Full`). |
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
| **`1.50x`** | `BLP+Lend32 (qos=off)` | `8.2436` *(Step 4 raw)* | `16.27` / `64.00` | `1.0212x` (`1.0039x`) | **`21.43%` FAIL** | `0 / 0` | `0` |
| **`1.50x`** | `E-BLC (QoS)` | `7.5465` (`54.88%`) | `15.84` / `64.11` | `0.9631x` (`0.9594x`) | **`100.00%`** | `0 / 0` | `114` |
| **`1.50x`** | `E-BLC (BLP+QoS)` | **`8.0083`** (**`52.12%`**) | `15.74` / `64.16` | `0.9976x` (`0.9937x`) | **`100.00%`** | `0 / 8,635,918` | `158` |
| **`1.50x`** | `E-BLC (Full)` | **`8.0083`** (**`52.12%`**) | `15.74` / `64.16` | `0.9976x` (`0.9937x`) | **`100.00%`** | `24,648 / 8,635,918` | `158` |
| **`1.25x`** | `AT-BLC (ch)` | `5.8414` *(Step 3 raw)* | `15.67` / `64.00` | `1.1653x` (`1.1508x`) | `0.00%` | `0 / 0` | `0` |
| **`1.25x`** | `E-BLC (QoS)` | `5.4373` (`67.49%`) | `15.21` / `114.94` | `1.0153x` (`1.0002x`) | `52.00%` *(ch `84.0%`)* | `0 / 0` | `45,381` |
| **`1.25x`** | `E-BLC (BLP+QoS)` | `5.5108` (`67.05%`) | `15.38` / `120.26` | `1.0174x` (`0.9955x`) | **`80.00%`** *(ch `95.0%`)* | `0 / 43,853,655` | `47,807` |
| **`1.25x`** | `E-BLC (Full)` | `5.5108` (`67.05%`) | `15.38` / `120.26` | `1.0174x` (`0.9955x`) | **`80.00%`** *(ch `95.0%`)* | `14,807 / 43,853,655` | `47,807` |
| **`Med`** | `E-BLC (Full)` | `5.7431` *(Step 5)* | `43.03` / `64.00` | `0.9699x` (`0.9644x`) | `100.00%` | `10,785 / 46,853` | `0` |
| **`Low (8M)`** | `E-BLC (Full)` | `37.1030` *(Step 5)* | `27.53` / `64.00` | `0.9653x` (`0.9157x`) | `100.00%` | `1,492 / 72,641` | `0` |
| **`clk 1:1`** | `E-BLC (Full)` | `8.8802` *(Step 5)* | `42.30` / `64.00` | `0.9728x` (`0.9635x`) | `100.00%` | `14,927 / 94,022` | `0` |

### 3.3 Paired Statistical Hypothesis Tests (`SPEC2006`, `n = 16` Cores, `10,000` Bootstraps)

Source: [`qos_hypothesis_tests.csv`](../ramulator/results/section4_eblc/qos_study/step6_p_boost_hysteresis_and_statistical_verification/qos_hypothesis_tests.csv)

| Hypothesis (`Comparison`) | Regime | Mean `Delta_SD` (`pp`) | `95% Boot CI` | Cohen `d_z` | Wilcoxon `p` | Holm `p_adj` | Summary (`IPC` chg, `WstCore`, `HrmSpd`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`Q1` (`QoS-only` vs `AT-BLC ch`)** | `2.15x` | `-0.456` | `[-0.978, +0.020]` | `-0.436` | `0.0879` | `0.1252` | `+0.85%` (`11/16`), `-0.67 pp`, `+0.0047` |
| **`Q1` (`QoS-only` vs `AT-BLC ch`)** | `3.0x` | `-0.432` | `[-0.836, +0.014]` | `-0.475` | `0.0626` | `0.1252` | `+0.72%` (`13/16`), `-1.34 pp`, `+0.0048` |
| **`Q1` (`QoS-only` vs `AT-BLC ch`)** | `High` | **`-0.861`** | `[-1.190, -0.535]` | `-1.241` | `0.00076` | **`0.00229`** | `+1.74%` (`13/16`), `-0.64 pp`, `+0.0086` |
| **`Q2` (`BLP+QoS` vs `BLP-only`)** | `2.15x` | **`-1.427`** | `[-2.271, -0.441]` | `-0.727` | `0.00763` | **`0.00763`** | `+2.56%` (`14/16`), `-3.33 pp`, `+0.0153` |
| **`Q3` (`Full` vs `AT-BLC ch`)** | `2.15x` | **`-5.459`** | `[-6.364, -4.589]` | `-2.926` | `0.00044` | **`0.00044`** | `+10.14%` (`16/16`), `-6.18 pp`, `+0.0555` |
| **`Q3` (`Full` vs `AT-BLC ch`)** | `3.0x` | **`-4.211`** | `[-5.072, -3.333]` | `-2.305` | `3.05e-05` | **`9.16e-05`** | `+6.63%` (`16/16`), `-5.75 pp`, `+0.0431` |
| **`Q3` (`Full` vs `AT-BLC ch`)** | `High` | **`-7.749`** | `[-9.229, -6.598]` | `-2.754` | `3.05e-05` | **`9.16e-05`** | `+15.68%` (`16/16`), `-7.18 pp`, `+0.0771` |

### Key Conclusions

1. **Slack Margin Reclamation (Additive over `BLP`):** Replacing `AT-BLC`'s fixed `0.90T` progress rule with the hardware-simple EMA + cumulative predictor and `[0.03, 0.06)` hold deadband shifts steady/worst completion from `~0.906x–0.918x` to **`~0.961x–0.969x`**, yielding significant additive gains over `BLP-only` (`2.15x`: `-1.427 pp`, `p = 0.00763`, `WstCore -3.33 pp`) and over `AT-BLC (ch)` (`Full`: `2.15x` `+9.12%` IPC / `3.0x` `+5.84%` / `High` `+15.42%`, all `16/16` cores improved, `Holm p_adj <= 0.00044`) while holding **`100.0%` QoS**.
2. **Enforcing QoS Under Tight Headroom (`1.50x`):** Whereas aggressive `BLP + Lending (32)` without `eblc_qos` collapses on `SPEC2006 1.50x` (`21.43%` QoS, `1.0212x` worst), `eblc_qos` suppresses `24,648` opportunistic lends and `8,635,918` risky Host-BLP bypass cycles and engages `158` row-aligned `P = 128` PIM turns to restore **`100.00%` QoS** (`0.9976x` worst) at `8.0083` IPC.
3. **Hysteresis Impact at `1.25x`:** Latching `qos_p_boost_active` eliminates `64 <-> 128` chattering around `-0.06`, boosting `MeanP_T` from `86.17` to **`120.26`**, cutting steady-state completion from `1.0605x` to **`0.9955x` (`< 1.000x`)**, and lifting QoS compliance on `SPEC2006 1.25x` from `0.00%` to **`80.00%` system (`20/25` jobs, `95.00%` per-channel, `0` unfinished expired jobs, `Worst = 1.0174x`)**. (Remaining `SPEC2026` validation across `{2.15x, 1.75x, 1.50x, 1.25x}` can be executed directly with `--baseline-dir` and audited via [`verify_qos_results.py`](../ramulator/verify_qos_results.py) on the machine hosting `spec2026_traces`.)
