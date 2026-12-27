# `E-BLC` QoS / Slack-Aware Control (`eblc_qos`) — Design, Calibration & Results

This document records the architecture, step-by-step development, review hardening, calibration, and verified cross-regime results of the **QoS / slack-aware controller (`eblc_qos`)** implemented in [`ramulator/src/Controller.h`](../ramulator/src/Controller.h) and wired into [`ramulator/evaluate_policies.py`](../ramulator/evaluate_policies.py).

- **Final Unified JESD209-5C Results (`5ce5602`, `PIM-Only = 709,928`):** [`ramulator/results/eblc/unified_gb04_qos/unified_gb04_report.md`](../ramulator/results/eblc/unified_gb04_qos/unified_gb04_report.md)
- **Archived Pre-JESD209-5C Study (`700,102`, Steps 1–6):** Removed from `main` and preserved under Git tag `archive-pre-jedec-studies` (`git checkout archive-pre-jedec-studies -- ramulator/results/eblc/qos_study`).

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

## 2. Step-by-Step Progression & Calibration *(Archived under tag `archive-pre-jedec-studies`)*

All pre-JESD209-5C (`700,102`-tick) step outputs are archived under Git tag `archive-pre-jedec-studies` (`ramulator/results/eblc/qos_study/`):

1. **`step1_hardware_slack_predictor_and_parity/`:** Predictor-only instrumentation (`sched_ref`-anchored EMA + cumulative rate) with zero scheduling changes; verified exact parity with `AT-BLC` (`10.0948` IPC, `88,018` Mode PREAs, `100.0%` QoS in `step1_slack_predictor_and_parity_summary.csv`).
2. **`step2_slack_driven_quota_and_opp_host_gate/`:** Enabled `N_limit` quota adaptation, `qos_at_risk` throttling, PIM turn boost (`64 -> 128`), and opportunistic gating; revealed unlatched PIM boost causing `6,304` `PIM_Row_PREAs` at `2.15x` and blind lending/EMA edge cases (`step2_slack_driven_quota_and_gate_summary.csv`).
3. **`step3_edge_hardening_and_row_aligned_pim_turns/`:** Latched row-aligned `turn_P_limit` (cutting `2.15x` `PIM_Row_PREAs` from `6,304` down to `212` and recovering `IPC = 10.3099`), added pause resets and `target_time_T > 0` guards, and validated across `SPEC2006` regimes (`step3_edge_hardening_and_cross_regime_summary.csv`).
4. **`step4_threshold_calibration_and_blp_lending_ablation/`:** Added `last_epoch_delta > blc_lambda` safety to `lend_cond`, swept EMA `alpha ∈ {0.125, 0.25, 0.5}` and threshold profiles on `2.15x` & `1.50x` (`step4_threshold_and_ema_calibration_sweep.csv`), selected **Profile B (`0.06 / 0.04 / 0.00`, `alpha = 0.25`)** on the QoS-throughput Pareto frontier (since `0.04 / 0.02` dropped `Full 1.50x` QoS to `53.33%`), and quantified `BLP + Lending + QoS` synergy (`BLP+Lend32` without QoS failed `1.50x` at `21.43%` QoS while `Full 1.50x` hit `100.00%` QoS in `step4_blp_lending_qos_ablation_summary.csv`).
5. **`step5_final_review_fixes_and_cross_regime_verification/`:** Applied post-review fixes (`[0.03, 0.06)` tier-0 deadband via `qos_thresh_recover = 0.03`, `prev_job_p_boosted` carry-over reducing wait from `12` epochs to `3` / `2`, rollover `turn_P_limit` reset, split `QoS_Blocked_Lends` / `QoS_Blocked_BLP_Cycles` stats, and monotonic override clamp guard).
6. **`step6_p_boost_hysteresis_and_statistical_verification/`:** Added `qos_p_boost_active` hysteresis (unlocking `MeanP_T = 120.26`, `Stdy/Tgt = 0.9955x`, `80.0%` sys / `95.0%` ch QoS on `SPEC2006 1.25x`), replaced `min(consecutive_host, turn_base_N)` with `max(0, consecutive_host - turn_lent_consumed)` (`Max host_util = 1.0000`), wired `Useless_ACTs` into `evaluate_policies.py`, and ran [`verify_qos_results.py`](../ramulator/verify_qos_results.py) (`qos_statistical_and_dram_report.md`, `qos_hypothesis_tests.csv`).

---

## 3. Verification Gates & Final Cross-Regime Results (`Step 6`, Pre-JESD209-5C Archive)

Sources (archived under Git tag `archive-pre-jedec-studies`): `qos_verification_report.md`, `qos_statistical_and_dram_report.md`, and `qos_hypothesis_tests.csv` (`2.40 GHz / 3:4` primary unless noted; includes full `SPEC CPU2006` + 26-trace / 2-mix `SPEC CPU2026` suites). For current JESD209-5C (`709,928`) results, see **§3.5–3.6** below.

### 3.1 Compatibility, DRAM & Accounting Gates (`SPEC2006` + `SPEC2026`)

| Gate / Check | Verified Outcome |
| :--- | :--- |
| **`[PARITY-PASS]` (`all_flags_off` & `max_epoch_lend=0`)** | Exact bit-for-bit match vs. `AT-BLC` (`IPC = 10.2275`, `dram_cyc = 13,437,209`, 16-core `record_cycs` + 4-ch timelines exact). |
| **`[BLP-COMPAT-PASS]` (`rank, blp=on, qos=off`)** | Exact bit-for-bit match vs. [`ramulator/results/eblc/eblc_blp/spec2006_2.15_blp_only/`](../ramulator/results/eblc/eblc_blp/spec2006_2.15_blp_only/) (`IPC = 10.9340`, `DRAM_cyc = 12,579,167`, `Useless_ACTs = 0`, all 4-ch timelines exact). |
| **`GATE_UTIL_LEND` (`max_host_util <= 1.004`)** | **`PASS`** across **all 9** `SPEC2006` + `SPEC2026` regimes (`Max host_util = 1.0000`, `0` rows `> 1.0` after `epoch_host_budget` clamp fix). |
| **`GATE_DRAM` (`Useless_ACTs` ratio, `cap_insts`)** | **`PASS`** across **all 9** regimes (`Useless_ACTs` ratio `0.614..1.100`, `0` on `BLP`/`Full`). |
| **Monotonic Override Guard Check** | Inverted config override test (`inverted_guard_215`) clamped safely (`IPC = 11.1583`, `Wrst/T = 0.9836x`, `100.00%` QoS). |
| **Step 6 Provenance Equivalence (`ef74348` vs `a8ea09c`)** | `SPEC2006` runs recorded `HEAD=ef74348` with the `a8ea09c` `Controller.h` patch already compiled into `./ramulator`, while `SPEC2026` runs recorded `a8ea09c`; `git diff ef74348 a8ea09c -- ramulator/src/Controller.h` confirms identical scheduling logic across all 27 Step 6 runs. |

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

### 3.3 Final Cross-Regime Results (`SPEC CPU2026`, `26` Traces / `2 × 16`-Core Mixes)

| Regime | Variant | Host IPC (`Slowdown`) | `WstCore` (`HrmSpd`) | `MeanH_T` / `MeanP_T` | `Wrst/Tgt` (`Stdy/Tgt`) | `QoS %` | `Blocked Lends / BLP Cyc` | `Boosted Turns` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`2.15x`** | `AT-BLC (ch)` | `39.7954` (`12.54%`) | `53.51%` (`0.7892`) | `42.08` / `64.00` | `0.9206x` (`0.8800x`) | `100.00%` | `0 / 0` | `0` |
| **`2.15x`** | `E-BLC (QoS)` | `39.6937` (`12.77%`) | `53.65%` (`0.7869`) | `47.23` / `64.00` | `0.9715x` (`0.9329x`) | `100.00%` | `0 / 0` | `0` |
| **`2.15x`** | `E-BLC (BLP+QoS)` | **`40.9249`** (**`10.03%`**) | `49.45%` (`0.8265`) | `47.21` / `64.00` | `0.9696x` (`0.9147x`) | `100.00%` | `0 / 36,574` | `0` |
| **`2.15x`** | `E-BLC (Full)` | `40.8575` (`10.20%`) | `49.65%` (`0.8258`) | `47.24` / `64.00` | `0.9688x` (`0.9143x`) | `100.00%` | `10,064 / 20,846` | `0` |
| **`1.75x`** | `AT-BLC (ch)` | `38.2478` (`16.09%`) | `62.76%` (`0.7279`) | `24.81` / `64.00` | `0.9158x` (`0.8972x`) | `100.00%` | `0 / 0` | `0` |
| **`1.75x`** | `E-BLC (QoS)` | `38.7779` (`14.87%`) | `62.93%` (`0.7362`) | `28.97` / `64.00` | `0.9724x` (`0.9458x`) | `100.00%` | `0 / 0` | `0` |
| **`1.75x`** | `E-BLC (BLP+QoS)` | `40.1256` (`11.89%`) | `58.62%` (`0.7843`) | `30.32` / `64.00` | `0.9725x` (`0.9660x`) | `100.00%` | `0 / 41,870` | `0` |
| **`1.75x`** | `E-BLC (Full)` | **`40.1259`** (**`11.89%`**) | `58.52%` (`0.7847`) | `30.42` / `64.00` | `0.9741x` (`0.9640x`) | `100.00%` | `15,808 / 68,038` | `0` |
| **`1.50x`** | `AT-BLC (ch)` | `35.9567` (`21.26%`) | `69.94%` (`0.6494`) | `15.88` / `64.00` | `0.9782x` (`0.9484x`) | `100.00%` | `0 / 0` | `0` |
| **`1.50x`** | `E-BLC (QoS)` | `36.7322` (`19.46%`) | `69.79%` (`0.6639`) | `16.82` / `64.14` | `0.9784x` (`0.9592x`) | `100.00%` | `0 / 0` | `90` |
| **`1.50x`** | `E-BLC (BLP+QoS)` | `37.9945` (`16.64%`) | `67.75%` (`0.7044`) | `16.57` / `64.10` | `0.9874x` (`0.9736x`) | `100.00%` | `0 / 256,398` | `66` |
| **`1.50x`** | `E-BLC (Full)` | **`38.0068`** (**`16.62%`**) | `67.71%` (`0.7051`) | `16.74` / `64.08` | `0.9897x` (`0.9743x`) | `100.00%` | `33,428 / 215,303` | `56` |
| **`1.25x`** | `AT-BLC (ch)` | `35.1640` (`22.99%`) | `82.29%` (`0.5569`) | `15.82` / `64.00` | `1.1753x` (`1.1351x`) | `0.00%` | `0 / 0` | `0` |
| **`1.25x`** | `E-BLC (QoS)` | `32.3997` (`29.15%`) | `77.69%` (`0.5329`) | `14.45` / `105.26` | `1.0192x` (`0.9960x`) | **`54.55%`** *(ch `82.96%`)* | `0 / 0` | `28,006` |
| **`1.25x`** | `E-BLC (Full)` | `32.1681` (`29.67%`) | `77.24%` (`0.5307`) | `14.27` / `101.99` | `1.0181x` (`0.9952x`) | **`54.55%`** | `28,384 / 20,432,168` | `25,890` |

*(Footnotes: On `spec2026_1.25_qos`, `ChQoS = 82.96%` spans `ChJobs = 135` (`[21,21,20,21]` on `mix0` + `[13,13,13,13]` on `mix1`) as Channel 2 lagged by 1 job at exit. Tighter-target Step 6 folders `spec2006_{1.25,1.50}_*` and `spec2026_{1.25,1.50,1.75}_*` embed `target2.15`'s reused `AT-BLC`; regime-matched `AT-BLC` values above are pulled from archived `step3` (`atblc_125`, `atblc_150`, tag `archive-pre-jedec-studies`) and `results/spec2026/target*`.)*

### 3.4 Paired Statistical Hypothesis Tests (`SPEC2006` `n = 16` Cores, `SPEC2026` `n = 26` Benchmarks, Wilcoxon `method='exact'`, `10,000` Bootstraps)

Source (tag `archive-pre-jedec-studies`): `ramulator/results/eblc/qos_study/step6_p_boost_hysteresis_and_statistical_verification/qos_hypothesis_tests.csv`

| Hypothesis (`Comparison`) | Regime | Mean `Delta_SD` (`pp`) | `95% Boot CI` | Cohen `d_z` | Wilcoxon `p` | Holm `p_adj` | Summary (`IPC` chg, `WstCore`, `HrmSpd`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`Q1` (`QoS-only` vs `AT-BLC ch`)** | `S06 2.15x` | `-0.456` | `[-0.978, +0.020]` | `-0.436` | `0.0934` | `0.1962` | `+0.85%` (`11/16`), `-0.67 pp`, `+0.0047` |
| **`Q1` (`QoS-only` vs `AT-BLC ch`)** | `S06 3.0x` | `-0.432` | `[-0.836, +0.014]` | `-0.475` | `0.0654` | `0.1962` | `+0.72%` (`13/16`), `-1.34 pp`, `+0.0048` |
| **`Q1` (`QoS-only` vs `AT-BLC ch`)** | `S06 High` | **`-0.861`** | `[-1.190, -0.535]` | `-1.241` | `0.00076` | **`0.00381`** | `+1.74%` (`13/16`), `-0.64 pp`, `+0.0086` |
| **`Q1` (`QoS-only` vs `AT-BLC ch`)** | `S26 1.75x` | **`-1.197`** | `[-1.733, -0.692]` | `-0.863` | `7.50e-05` | **`0.00045`** | `+1.51%` (`21/26`), `+0.17 pp`, `+0.0083` |
| **`Q1` (`QoS-only` vs `AT-BLC ch`)** | `S26 1.50x` | **`-1.732`** | `[-2.637, -0.840]` | `-0.721` | `0.00251` | **`0.0100`** | `+2.51%` (`20/26`), `-0.15 pp`, `+0.0145` |
| **`Q2` (`BLP+QoS` vs `BLP-only`)** | `S06 2.15x` | **`-1.427`** | `[-2.271, -0.441]` | `-0.727` | `0.00763` | **`0.0153`** | `+2.56%` (`14/16`), `-3.33 pp`, `+0.0153` |
| **`Q2` (`BLP+QoS` vs `BLP-only`)** | `S26 2.15x` | `-0.285` | `[-0.666, +0.083]` | `-0.285` | `0.1974` | `0.1974` | `+0.37%` (`14/26`), `-0.64 pp`, `+0.0019` |
| **`Q2` (`BLP+QoS` vs `BLP-only`)** | `S26 1.75x` | **`-0.592`** | `[-0.922, -0.265]` | `-0.688` | `0.00163` | **`0.00488`** | `+0.74%` (`19/26`), `+0.14 pp`, `+0.0058` |
| **`Q3` (`Full` vs `AT-BLC ch`)** | `S06 2.15x` | **`-5.459`** | `[-6.364, -4.589]` | `-2.926` | `3.05e-05` | **`0.00012`** | `+10.14%` (`16/16`), `-6.18 pp`, `+0.0555` |
| **`Q3` (`Full` vs `AT-BLC ch`)** | `S06 3.0x` | **`-4.211`** | `[-5.072, -3.333]` | `-2.305` | `3.05e-05` | **`0.00012`** | `+6.63%` (`16/16`), `-5.75 pp`, `+0.0431` |
| **`Q3` (`Full` vs `AT-BLC ch`)** | `S06 High` | **`-7.749`** | `[-9.229, -6.598]` | `-2.754` | `3.05e-05` | **`0.00012`** | `+15.68%` (`16/16`), `-7.18 pp`, `+0.0771` |
| **`Q3` (`Full` vs `AT-BLC ch`)** | `S26 2.15x` | **`-3.135`** | `[-3.987, -2.293]` | `-1.384` | `5.96e-08` | **`4.17e-07`** | `+4.46%` (`25/26`), `-3.86 pp`, `+0.0366` |
| **`Q3` (`Full` vs `AT-BLC ch`)** | `S26 1.75x` | **`-5.137`** | `[-6.469, -3.836]` | `-1.492` | `1.79e-07` | **`8.94e-07`** | `+7.61%` (`24/26`), `-4.24 pp`, `+0.0568` |
| **`Q3` (`Full` vs `AT-BLC ch`)** | `S26 1.50x` | **`-5.138`** | `[-6.612, -3.732]` | `-1.342` | `5.96e-08` | **`4.17e-07`** | `+8.33%` (`25/26`), `-2.23 pp`, `+0.0557` |

*(Footnote: All Wilcoxon $p$-values use `method='exact'`. In `Q4_JobQoS` (`SPEC2026 2.15x`), the wide CI (`[-0.0712T, +0.0875T]`) is driven by `mix1 ch0 j3 = 984,070` ticks (`0.6538x`), where host cores drained early and `host_util` dropped to `0.06–0.32`, letting PIM run nearly solo near `PIM-Only` (`0.465x`).)*

### Key Conclusions

1. **Slack Margin Reclamation (Additive over `BLP` Across Both Suites):** Replacing `AT-BLC`'s fixed `0.90T` progress rule with the hardware-simple EMA + cumulative predictor and `[0.03, 0.06)` hold deadband shifts steady/worst completion toward `~0.961x–0.989x`, delivering significant additive gains over `BLP-only` (`SPEC2006 2.15x`: `-1.427 pp`, `p = 0.00763`; `SPEC2026 1.75x`: `-0.592 pp`, `19/26` benchmarks, `Holm p_adj = 0.00488`) and cutting slowdown vs. `AT-BLC (ch)` across all feasible regimes (`SPEC2026`: `-2.34 pp` at `2.15x`, `-4.20 pp` at `1.75x`, `-4.64 pp` at `1.50x`, `Holm p_adj <= 8.94e-07`; `SPEC2006`: `-5.46 pp` at `2.15x` / `Holm p_adj = 0.00012`, `-4.21 pp` at `3.0x`, `-7.75 pp` at `High`) while holding **`100.0%` QoS**.
2. **Enforcing QoS Under Tight Headroom (`1.50x`):** Whereas aggressive `BLP + Lending (32)` without `eblc_qos` collapses on `SPEC2006 1.50x` (`21.43%` QoS, `1.0212x` worst), `eblc_qos` restores **`100.00%` QoS** on both `SPEC2006 1.50x` (`8.0083` IPC, `0.9976x` worst) and `SPEC2026 1.50x` (`38.0068` IPC, `-4.64 pp` vs. `AT-BLC`, `0.9897x` worst).
3. **Hysteresis Impact at `1.25x`:** Latching `qos_p_boost_active` eliminates `64 <-> 128` chattering around `-0.06`, boosting `MeanP_T` to `120.26` (`SPEC2006`) / `101.99–105.26` (`SPEC2026`), bringing steady-state completion below `1.000x` (`0.9955x` on `SPEC2006`, `0.9952x` on `SPEC2026`), and lifting QoS compliance from `0.00%` (`AT-BLC`: `1.1653x` / `1.1753x` worst) to **`80.00%` system (`95.00%` ch) on `SPEC2006`** and **`54.55%` on `SPEC2026`** (`Wrst/T = 1.0174x` / `1.0181x`, `-5.05 pp` worst-core slowdown on `SPEC2026`, `Q4_JobQoS = -0.1287T`, `p = 1.63e-09`).


### 3.5 Tight-Deadline (`1.25x`) `P <= 256`, Guard-Band & Cold vs. Warm-Start Validation (JESD209-5C)

To evaluate whether `1.25x` (`Target = 887,410` ticks vs. `PIM-Only = 709,928` ticks, `0.00%` QoS under frozen `AT-BLC`) can achieve **`100.00%` QoS** on the JESD209-5C baselines, `Controller.h` adds opt-in flags `--eblc-qos-max-p-mult 4` (`P <= 256` escalation when `log_slack_ratio < -0.02`, holding `4x` hysteresis until `!qos_at_risk`), `--eblc-qos-warm-start` (carrying `prev_job_p_boosted` across periodic jobs and enabling Epoch-1 `at_risk` reaction), and CLI slack guard bands (`gb01`–`gb04`). Full results are archived in [`ramulator/results/eblc/decoupled_and_tight_qos/`](../ramulator/results/eblc/decoupled_and_tight_qos/README.md):

- **SPEC CPU2006 `1.25x` — `100.00%` QoS Even Without `warm_start`:** With `warm=off` and `P <= 256`, both `full_cold_p256` and `all_no_warm_p256` (all E-BLC features enabled except `warm_start`) reach **`100.00%` Job QoS (`26/26`) and `100.00%` Channel QoS** at default `gb00` (`Wrst/Tgt = 0.999x`, `IPC = 5.1940`, `WstCore = 74.29%` vs. `AT-BLC` `80.45%`), tightening to `Wrst/Tgt = 0.995x` (`5.2350` IPC, `74.02%` WstCore) at `gb04`; `full_warm_p256_gb03` and `all_warm_p256_gb03` (`warm=on`) also hit `100.00%` (`0.998x`).
- **SPEC CPU2026 `1.25x` — `96.97%` Cold and `100.00%` With `warm_start`:** Without `warm_start`, `full_cold_p256_gb02` and `all_no_warm_p256_gb04` reach **`96.97%` Job QoS (`32/33`) / `99.24%` Ch QoS** (missing 1 job by `+0.002x` / `+0.006x`); enabling `warm_start` (`full_warm_p256_gb02`) reaches **`100.00%` Job QoS (`33/33`) and `100.00%` Ch QoS** (`Wrst/Tgt = 0.999x`, `IPC = 31.2208`, `WstCore = 76.12%` vs. `AT-BLC` `83.80%`, `Mode PREAs` `-76.1%`).

### 3.6 Unified Single-Config `gb04` Evaluation (`1.25x–1.75x` @ `2M`, `2.15x–3.0x` @ `6M`)

Unified `gb04` evaluation (`PIM-Only = 709,928`, zero stale data, `AT-BLC (rank)` anchored, channel + rank dual parity gates **PASS**) is archived in [`ramulator/results/eblc/unified_gb04_qos/unified_gb04_report.md`](../ramulator/results/eblc/unified_gb04_qos/unified_gb04_report.md) with full `6M` `.stats` and configs organized under [`ramulator/results/eblc/unified_gb04_qos/runs/`](../ramulator/results/eblc/unified_gb04_qos/runs/README.md):

- **Unified Single Config (`gb04`):** `eblc_blp=on`, `eblc_qos=on`, `eblc_qos_warm_start=on`, `eblc_qos_max_p_mult=4` (`P<=256`), `eblc_prea_look=on`, `eblc_decouple_base_n=on` (with lending), thresholds **`low=0.04, recover=0.07, high_exit=0.08, high=0.10`**.
- **`100.00%` QoS Across All `40/40` Cells (`2M` Tight & `6M` Loose):** Achieves **`100.00%` Job & Channel QoS**, **`0` missed jobs**, **`0` `Useless_ACTs`**, **`0` `Addr_Overflow_Reqs`**, and **`Max_Host_Util = 1.00000`** across **both** `SPEC CPU2006` and `SPEC CPU2026`, **all 5 multipliers (`1.25x–1.75x` @ `2M` with `11–46` jobs; headline `AT-BLC(rank)`, `gb04_off`, `gb04_adp` @ `6M` for `2.15x`/`3.0x` with `12–29` jobs)** (static `gb04_s32`/`gb04_s64` @ `2.15x`/`3.0x` remain un-rerun `2M`).
- **`6M` `gb04` Headline Results (`2.15x` & `3.0x`, `12–26` Jobs, `100.00%` QoS):**
  - `SPEC2006 2.15x`: `gb04_adp` **`12.2996` IPC (`+11.50%`)** / `gb04_off` `12.2779` (`+11.30%`) vs. `AT-BLC(rank)` `11.0314` (`16/16` cores improved, `Holm p_adj = 1.83e-4`).
  - `SPEC2006 3.00x`: `gb04_off` **`13.8007` IPC (`+6.55%`)** / `gb04_adp` `13.7604` (`+6.23%`) vs. `AT-BLC(rank)` `12.9529` (`16/16` cores improved, `Holm p_adj = 1.83e-4`).
  - `SPEC2026 2.15x`: `gb04_adp` **`41.1121` IPC (`+1.63%`)** / `gb04_off` `40.9726` (`+1.29%`) vs. `AT-BLC(rank)` `40.4525` (`23/26` & `25/26` benchmarks improved, `Holm p_adj <= 2.98e-6`).
  - `SPEC2026 3.00x`: `gb04_off` **`42.7459` IPC (`+1.19%`)** / `gb04_adp` `42.7329` (`+1.16%`) vs. `AT-BLC(rank)` `42.2428` (`23/26` & `24/26` improved, `Holm p_adj <= 4.77e-6`).
- **Hardware Cost (4-Mech Intermediate Profile):** Under the 4-mechanism lending-enabled `warm_off_gb02` profile (`eblc_qos_warm_start = off`), incremental E-BLC storage was `376 bits/ch` (`188 B` across 4 channels; `+2b/ch` = `189 B` under `warm_on`). Omitting lending in §3.10 reduces this to **`278 bits/ch` (`139 B` across 4 channels)**; see [`docs/eblc_hardware_cost_and_overhead.md`](./eblc_hardware_cost_and_overhead.md).

### 3.7 `6M`-Instruction Loose-Target (`2.15x`, `3.0x`) `eblc_qos` Update (`gb00` Profile)

To ensure loose-target runs execute `>= 10` PIM jobs (`e1842c8` / `6c48f51`), `2.15x` and `3.0x` under **`gb00`** (`0.00/0.03/0.04/0.06`, `warm_start = off`, `P <= 128`) were updated to **`expected_limit_insts = 6,000,000`** in [`canonical_709928_5b85ec80`](../ramulator/results/eblc/canonical_709928_5b85ec80/canonical_709928_summary.csv) and [`decoupled_and_tight_qos/decoupled_lending/`](../ramulator/results/eblc/decoupled_and_tight_qos/README.md):

- **Verified `6M` `gb00` QoS-Enabled Results (`12–28` PIM Jobs, `100.00%` QoS, `0` Overflows):**
  - `SPEC2006 2.15x`: `QoS(off)` `11.2653` IPC → `BLP+QoS(off)` `12.3761` IPC → `Full(off)` **`12.4416` IPC** (`+12.78%` vs. `AT-BLC rank`, `31.18%` SD) / `Full(adp)` `12.4355` IPC (`+12.73%`) / `Full(s32)` `12.4035` IPC (`AT-BLC rank 6M`: `11.0314` IPC).
  - `SPEC2006 3.0x`: `QoS(off)` `13.0076` IPC → `BLP+QoS(off)` `13.8507` IPC → `Full(off)` **`13.8630` IPC** (`+7.03%` vs. `AT-BLC rank`, `23.31%` SD) / `Full(adp)` `13.8522` IPC (`+6.94%`) / `Full(s32)` `13.7698` IPC (`AT-BLC rank 6M`: `12.9529` IPC).
  - `SPEC2026 2.15x`: `QoS(off)` `40.4968` IPC → `BLP+QoS(off)` **`41.2306` IPC** (`+1.92%` vs. `AT-BLC rank`, `8.92%` SD) / `Full(s32)` `41.1829` IPC / `Full(adp)` `41.1681` IPC (`AT-BLC rank 6M`: `40.4525` IPC).
  - `SPEC2026 3.0x`: `QoS(off)` `42.1866` IPC → `BLP+QoS(off)` `42.7477` IPC → `Full(s64)` **`42.8023` IPC** (`+1.32%` vs. `AT-BLC rank`, `5.43%` SD) (`AT-BLC rank 6M`: `42.2428` IPC).
- **Important Difference vs. `unified_gb04_qos` (`§3.6`):** `unified_gb04_qos` runs **`gb04` + `warm_start=on` + `P<=256`** (`thresh_low = 0.04, thresh_high = 0.10`), which is **not identical** to `gb00` (`0.00 / 0.06`) even at `2.15x` and `3.0x`; both profiles now have independent, iso-`6M` headline runs (`gb04`: `atblc_rank`, `gb04_off`, `gb04_adp` under `seed0/eblc/unified_gb04_qos/runs/`; `gb00`: all `canonical` & `decoupled_lending` rows). Only the `8` `gb04_s32`/`gb04_s64` @ `2.15x`/`3.0x` sensitivity points remain `(2M)`.

### 3.8 Final 3-Seed Headline Matrix (`warm_off_gb02`, `P <= 256`, Seeds `{0, 1, 2}`)

Aggregated across random page-mapping seeds `{0, 1, 2}` in [`ramulator/results/aggregated_3seed_gb02/headline_3seed_summary.md`](../ramulator/results/aggregated_3seed_gb02/headline_3seed_summary.md) (`2M` on `1.25x–1.75x`, `6M` on `2.15x–3.00x`, `warm = off`, `thresh = 0.02/0.05/0.06/0.08`):

- **`1.50x–3.00x` (`24/24` regime-seed cells):** **`100.0%` Job & Channel QoS** (`Wrst/T <= 0.9948x` global max across all 3 seeds), eliminating `AT-BLC`'s `6.1%` miss rate (`93.9 ± 2.6%` QoS) at `SPEC CPU2026 1.50x`, with **`+4.84%`** arithmetic-mean host IPC gain across the 8 regimes (peaking at **`+11.07 ± 0.16%`** on `6M SPEC CPU2006 2.15x`), `35.9%–42.6%` fewer `Mode_PREA`s, and `0 Useless_ACTs`.
- **`1.25x` Tight SLA (`66.4%` eff. duty, `AT-BLC P=64` = `0.0%` QoS):** Cold-start **`warm_off_gb02`** restores **`98.7 ± 2.2%` Job (`99.7%` Ch) QoS** on `SPEC CPU2006` and **`98.0 ± 1.7%` Job (`99.5%` Ch) QoS** on `SPEC CPU2026` (`Wrst/T <= 1.0042x`, `-76.2%–-76.3%` `Mode_PREA`s); optional `warm_on_gb04` lifts `SPEC CPU2026 1.25x` to `100.0%` (`29/30` cells at `100%`) as shown in §6.5 sensitivity.

### 3.9 3-Seed Iso-Margin Control (`AT-BLC` at `0.98T`, `1.25x–3.00x`) & Cumulative Ablation

Evaluated across Seeds `{0, 1, 2}` under `ramulator/results/seed{0,1,2}/eblc/atblc_098t/` (`--blc-target-margin 0.98`, aggregated in [`ramulator/results/aggregated_3seed_gb02/atblc_098t_3seed_comparison.csv`](../ramulator/results/aggregated_3seed_gb02/atblc_098t_3seed_comparison.csv)):
- **At `1.25x`:** `AT-BLC (0.98T)` remains stuck at **`0.0 ± 0.0%` QoS** (`5.30 ± 0.04` / `34.95 ± 0.05` IPC, max `Wrst/T = 1.198x / 1.268x`), proving the `1.25x` failure is a structural `P=64` ceiling rather than margin slack.
- **At `1.50x–3.00x` (`24` regime-seed cells):** `AT-BLC (0.98T)` introduces two new QoS violations (`SPEC2006 2.15x`: `97.2 ± 2.4%`, max `Wrst/T = 1.007x`; `SPEC2026 1.75x`: `93.8 ± 0.0%`, max `Wrst/T = 1.021x`) while retaining `0.90T`'s `SPEC2026 1.50x` miss (`92.8 ± 2.5%`, max `Wrst/T = 1.015x`). Across all `24/24` feasible cells, `E-BLC (warm_off_gb02)` maintains `100.0%` QoS alongside **`+3.96%` 8-regime mean IPC gain** (`+3.44%` across the `5` iso-QoS regimes where `AT-BLC (0.98T)` hits `100%` QoS across all seeds; peaking at **`+10.08 ± 0.09%`** on `2.15x` `SPEC2006`).
### 3.10 Final Branch A 3-Mechanism Headline (`warm_off_gb02_nolend`, `139 B`)

Sweeping `warm_off_gb02` with lending disabled (`--eblc-lending off --eblc-adaptive-lending off --eblc-decouple-base-n off --eblc-max-epoch-lend 0`) across all 3 seeds `{0, 1, 2}` and all `10` `(suite, target)` cells (`ramulator/results/seed{0,1,2}/eblc/warm_off_gb02_nolend/`, aggregated in [`ramulator/results/aggregated_3seed_gb02_nolend/headline_3seed_summary.md`](../ramulator/results/aggregated_3seed_gb02_nolend/headline_3seed_summary.md)) confirms that **omitting lending matches or beats lending-on**:
- **8-Regime Feasible Mean (`1.50x–3.00x`, `24/24` cells at `100.0%` QoS, global max `Wrst/T <= 0.9939x`):** **`+4.94%`** arithmetic-mean IPC over `AT-BLC (0.90T)` (vs. `+4.84%` with lending on; `+4.07%` over `AT-BLC (0.98T)`, `+3.57%` across the 5 iso-QoS regimes), peaking at **`+11.35 ± 0.51%`** (`12.3465` IPC) on `6M SPEC CPU2006 2.15x` and **`+6.60 ± 0.16%`** (`13.8453` IPC) on `6M SPEC CPU2006 3.00x`.
- **1.25x Tight SLA:** Identical `98.7 ± 2.2%` (`SPEC2006`) and `98.0 ± 1.7%` (`SPEC2026`), `Wrst/T <= 1.0042x`.
- **Hardware State Savings (`-26.1%`):** Drops `98 b/ch`, reducing incremental controller state from `376 b/ch` (`188 B`) to **`278 b/ch` (`139 B` across 4 channels)**, zero FPUs.

### 3.11 Complete Guard-Band (`gb00`/`gb02`/`gb04`) & Seed 0 Ablation/Sensitivity Parity

Aggregated in [`ramulator/results/aggregated_3seed_gb02_nolend/guardband_lending_on_vs_off_complete.csv`](../ramulator/results/aggregated_3seed_gb02_nolend/guardband_lending_on_vs_off_complete.csv) across all 3 seeds (`{0, 1, 2}`):

| Guard Band | Warm Start | Mode | `S06 1.25x` QoS (`Wrst max`) | `S26 1.25x` QoS (`Wrst max`) | Feas `24` QoS (`Wrst max`) | Feas `ΔIPC` vs `0.90T` | Feas `ΔIPC` vs `0.98T` |
|---|---|---|---|---|---|---|---|
| `gb00` | `off` | `4-Mech (lend=on)` | `97.43 ± 2.22%` (`1.0045x`) | `91.92 ± 3.50%` (`1.0052x`) | `23/24` (`1.0011x`) | `+5.79%` | `+4.91%` |
| `gb00` | `off` | **`3-Mech (lend=off)`** | `97.43 ± 2.22%` (`1.0045x`) | `91.92 ± 3.50%` (`1.0052x`) | `23/24` (`1.0011x`) | **`+5.87%`** | **`+4.99%`** |
| `gb00` | `on` | `4-Mech (lend=on)` | `92.31 ± 0.00%` (`1.0035x`) | `86.07 ± 5.96%` (`1.0051x`) | `22/24` (`1.0009x`) | `+5.92%` | `+5.04%` |
| `gb02` | `off` | `4-Mech (lend=on)` | `98.72 ± 2.22%` (`1.0024x`) | `97.98 ± 1.75%` (`1.0042x`) | `24/24` (`0.9948x`) | `+4.84%` | `+3.96%` |
| **`gb02`** | **`off`** | **`3-Mech (lend=off, Hdl)`** | `98.72 ± 2.22%` (`1.0024x`) | `97.98 ± 1.75%` (`1.0042x`) | **`24/24` (`0.9939x`)** | **`+4.94%`** | **`+4.07%`** |
| `gb02` | `on` | `4-Mech (lend=on)` | `96.15 ± 3.85%` (`1.0057x`) | `97.98 ± 1.75%` (`1.0053x`) | `24/24` (`0.9951x`) | `+5.03%` | `+4.15%` |
| `gb04` | `off` | `4-Mech (lend=on)` | `100.00 ± 0.00%` (`0.9972x`) | `98.99 ± 1.75%` (`1.0060x`) | `24/24` (`0.9936x`) | `+4.48%` | `+3.61%` |
| `gb04` | `off` | **`3-Mech (lend=off)`** | `100.00 ± 0.00%` (`0.9972x`) | `98.99 ± 1.75%` (`1.0060x`) | **`24/24` (`0.9935x`)** | **`+4.60%`** | **`+3.73%`** |
| `gb04` | `on` | `4-Mech (lend=on)` | `98.72 ± 2.22%` (`1.0023x`) | `100.00 ± 0.00%` (`0.9977x`) | `24/24` (`0.9944x`) | `+4.77%` | `+3.90%` |

- **Seed 0 `PREA-Lookahead` ablation (`ramulator/results/seed0/eblc/ablation_noprea/`):** Under `gb02` + `lending=off`, `BLP+QoS (prea_look=off)` hits `100.0%` QoS on `SPEC2006` (`1.25x–3.00x`) and `SPEC2026` (`1.50x–3.00x`), while `+PREA-Look` adds `+0.31%` (`12.3555 -> 12.3938`) at `6M SPEC2006 2.15x` and `+0.43%` (`13.8135 -> 13.8727`, cutting `Mode_PREAs` `96,610 -> 94,829`) at `6M SPEC2006 3.00x` (`+0.37%` at `SPEC2026 1.25x`).
- **Seed 0 `3-Mech` intensity & `3.2 GHz` parity (`ramulator/results/seed0/eblc/intensity_and_clock_sensitivity/*_gb02_nolend/`):** vs. `AT-BLC (rank)` at `100.0%` QoS: `+3.82%` (Low 8M), `+13.78%` (Med 2M), `+17.11%` (High 2M), and `+11.93%` (`3.2 GHz` `1:1`).
