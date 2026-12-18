# E-BLC Config F (`eblc_prea_look`): PREA Lookahead Design, Hardware Cost, Ablations & Step 4 Verification

> **Scope:** Config F implementation in [Controller.h](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/src/Controller.h) (`99b7ea8` scheduling behavior + `L3016` `(eblc_blp || eblc_prea_look)` hygiene guard) and [evaluate_policies.py](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/evaluate_policies.py), rebased cleanly onto `origin/main` commit `1ec2414` (`P=128` hysteresis + `epoch_host_budget` clamp from `a8ea09c`, on top of Step 1/2 audit [prea_lookahead_audit_step2.md](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/docs/prea_lookahead_audit_step2.md)).
> **Evaluated Config:** `LPDDR5_8Gb_x16 @ LPDDR5_6400`, `4 ch x 2 ranks x 16 banks`, `3:4` clock ratio (`2.40 GHz` CPU / `3.20 GHz` DRAM, `tCK = 0.3125 ns`), `pim_work = 65536/ch`, `--pim-scope eblc_rank`, `--rerun-keys atblc eblc` (regime-matched `AT-BLC` and `Config F`; `Baseline`/`PIM-Only` reused from `staged_tar_baselines`, with cached `target2.15` `FR-FCFS`/`Batch`/`ST-BLC` rows excluded on non-`2.15x` targets).
> **Deferred `LPDDR5.cpp` Cross-Rank Note:** With `LPDDR5_6400` timings (`nCL = 58`, `nCWL = 30`, `nBL = 8`, `nRTRS = 2`, `nDQSCK = 2`), sibling `RD -> WR` (`L265–268`: currently `10` ticks vs. `40` ticks) and sibling `WR -> WR` (`8` vs. `10` ticks) are slightly under-modeled, whereas cross-rank `WR -> RD` requires no stall (`30 + 8 + 2 - 58 = -18` ticks). `ramulator/src/LPDDR5.cpp` is kept frozen here (held for a future coordinated baseline rebuild) so `Section 3` and `1ec2414 Config E` baselines remain bit-exact; during `tb_pim_turn`, Config F only pulls Host BLP from `&readq`.

---

## 1. Architecture & Sub-Mechanisms (`Config F = E_BLC + eblc_prea_look`)

All Config F logic in [Controller.h](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/src/Controller.h) is strictly gated on `policy_type == PolicyType::E_BLC && eblc_prea_look && !configs.is_pim_only()`. When `eblc_prea_look = off`, zero scheduling decisions or stats change.

**Default Active vs. Disabled Sub-Mechanisms:** Under default Config F settings, three mechanisms are **active**: (a) pre-`PREA` `tRAS`-wait `nRAS` drain, (b) bounded `Host->PIM` open-hit veto (`prea_look_max_pim_veto = 2`), and (c) `qos_at_risk` bubble-aware Host BLP overlap (`compute_pim_cas_floor_clk()`). Three lookahead-deferral/cooling mechanisms remain **disabled by default** (`prea_look_max_age = 1`, `prea_look_min_dwell = 0`, `prea_look_cool_win = 0`): sibling-deferral veto, tail `ACT` cooling, and early tail yield.

1. **Per-Rank / Per-Bank / Per-BG Pending-Work Tracking ($O(1)$ bitmaps & counters):**
   - Updated incrementally on `enqueue()`, `actq` promotion, and `queue->q.erase()` via `prea_bmp_add_host()` and `prea_bmp_remove_host()`:
     - `prea_host_bank_bmp[rk]` (16-bit bank occupancy bitmap), `prea_host_bg_bmp[rk]` (4-bit bank-group bitmap)
     - `prea_host_bank_cnt[rk][bk]`, `prea_host_rd_rank_cnt[rk]`, `prea_host_wr_rank_cnt[rk]`, `prea_host_actq_cnt[rk]`
     - `prea_rank_last_host_act_clk[rk]` (last Host `ACT` timestamp for mandatory `tRAS` pre-`PREA` window calculation)
   - Both these pending-work bitmaps/counters and `get_pim_lookahead_rank()` (which identifies `pim_next_r` from `pim_q.q.front()` or `pim_gen.current_rank`) are $O(1)$ lookups without scanning `readq`/`writeq`/`actq`. Conversely, `compute_pim_cas_floor_clk()` scans `actq.q` and `pim_q.q` (`pim_q.max = 2`), `has_same_mode_hit_in_q()` scans its target queue, and the dormant sibling-defer age check (when `prea_look_max_age > 1`) scans `hostq->q`.
2. **Bubble-Aware Host BLP Overlap Under `tb_pim_turn` (`qos_at_risk`):**
   - `compute_pim_cas_floor_clk()` computes the earliest cycle `pim_cas_floor` when any pending PIM request (`actq` or `pim_q`) can issue a column read (accounting for `get_prea_turnaround_ticks` `nRPab = 64`, `get_pim_rcd_ticks` `nRCD + 4 = 62` ticks, and `bank_pim_cas_ready`).
   - During `tb_pim_turn` when `qos_at_risk` is active, instead of unconditionally blocking all non-PIM Host ranks (`eblc_qos_blocked_blp_cycles` in Config E), non-accessing `PRE`/`ACT` commands on non-PIM ranks are allowed freely, and Host `RD` (`readq`) commands are permitted iff:
     $$\text{clk} + \text{get\_interrank\_cas\_gap} \le \text{pim\_cas\_floor}$$
     where `get_interrank_cas_gap<LPDDR5>` is `nBL + nRTRS = 8 + 2 = 10` ticks (`LPDDR5_6400`), ensuring Host bursts never slip across a `Mode_PREA + PIM-ACT` bubble and delay incoming PIM column reads (`eblc_prea_overlap_reqs`).
3. **Pre-`PREA` `tRAS` Drain & Bounded `Host->PIM` Open-Hit Veto:**
   - During a `tb_pim_turn` transition on rank `prk`, if a prior Host `ACT` holds `PREA` back until `last_host_act + nRAS` (`nRAS = 134`), ready Host `RD` hits (`readq`, `clk + nRTP <= ras_done`) drain for free (`eblc_prea_overlap_reqs`).
   - Additionally, when `!qos_at_risk`, up to `prea_look_max_pim_veto` (`2` default) ready open-row Host `RD` hits on `prk` drain before issuing `Host->PIM` `Mode_PREA` (`eblc_prea_vetoes`, `eblc_prea_delayed_cycles`).
4. **Host-Turn Lookahead Deferral & Tail `ACT` Cooling (Configurable, Ablated Off by Default):**
   - `find_best_req()` accepts `cool_new_act_rank_mask` (with `out_cooled_act`) and `pref_same` is decoupled into soft preference (`eff_pref_same = (enable_prea_look && prea_look_max_age > 1) ? !pim_idle : pref_same`) vs. mode-switch lockout (`allow_sw_hostq`, preserved at `rem_host <= 4`).
   - Bounded sibling deferral (`prea_look_max_age`), minimum dwell (`prea_look_min_dwell`), and tail `ACT` cooling (`prea_look_cool_win`) remain exposed as `.cfg` parameters for ablation; `PIM_BLP` bypasses during active deferral are blocked via `!deferring_now` and `avoid_mask |= block_pim_mask | cool_pim_mask`.

---

## 2. Telemetry & Hardware Implementation Cost (Section 8 / Acceptance Criterion 7)

Four `ScalarStat` counters are exported per channel in [Controller.h](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/src/Controller.h) and aggregated in [evaluate_policies.py](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/evaluate_policies.py) (`[E-BLC Counters]` banner + `compass_evaluation_metrics.csv`):

- `eblc_prea_vetoes` (`PREA_Vetoes`) — `Host->PIM` open-hit veto transitions + `sibling_defer_veto` episodes
- `eblc_prea_cooled_acts` (`PREA_Cooled_ACTs`) — tail-window cold Host `ACT` suppressions (active when `cool_win > 0`)
- `eblc_prea_delayed_cycles` (`PREA_Delayed_Cycles`) — cycles spent delaying `Mode_PREA` (under default `max_age = 1`, `sibling_defer_veto` is off, so only the `Host->PIM` open-hit veto path triggers and increments `PREA_Vetoes` and `PREA_Delayed_Cycles` 1:1)
- `eblc_prea_overlap_reqs` (`PREA_Overlap_Reqs`) — overlapped DRAM commands (`PRE`, `ACT`, and `RD`/`WR`) unlocked by `eblc_prea_look` (`tRAS`-window drain + `qos_at_risk` bubble overlap + tail overlap; baseline `!qos_at_risk` BLP bypasses already present in Config E are excluded). Because a single bypassed row-conflict request can issue multiple commands (e.g., `PRE` + `ACT` + `RD`) while `EBLC_BLP_Bypasses` increments only once per unique request (`if (req->is_first_command)`), `PREA_Overlap_Reqs` can exceed `EBLC_BLP_Bypasses` (e.g., `573,694` overlapped commands vs. `461,535` unique bypassed requests on `SPEC2006 1.25x`).

**Per-Channel Hardware Storage Estimate (`R = 2` ranks, `B = 16` banks, `4` BGs/rank, `readq.max = writeq.max = 64`):**

| Structure | Per-Channel Sizing | Bits / Ch | Purpose |
| :--- | :--- | :---: | :--- |
| `prea_host_bank_bmp` | `R x 16` bits | `32` | `O(1)` rank/bank Host-pending check |
| `prea_host_bg_bmp` | `R x 4` bits | `8` | `O(1)` bank-group Host-pending check |
| `prea_host_{rd,wr,actq}_cnt` | `3 x R x 7`-bit counters (`0..64` queue depth) | `42` | Rank Host queue/in-flight depth |
| `prea_host_bank_cnt` | `R x B x 8`-bit refcounts (`readq+writeq` max `128`) | `256` | Exact bitmap clear without queue scan |
| `prea_rank_last_host_act_clk` | `R x 8`-bit relative timer (`nRAS = 134`) | `16` | `tRAS` pre-`PREA` drain window |
| Veto / deferral / state regs | `max_pim_veto` (2b), `defer_active` (1b), `defer_start` (16b) | `19` | Bounded veto/escape tracking |
| **Total Lookahead Logic State** | *(excl. `Stats` & existing `bank_pim_cas_ready`)* | **`373 bits`** | **~`46.6 B` per channel (<`0.19 KB` across 4 ch)** |

The pending-work bitmap/counter checks (`prea_host_bank_bmp[rk] != 0`, `prea_host_{rd,wr,actq}_cnt`, `get_pim_lookahead_rank()`) and cycle bounds (`clk + nBL + nRTRS <= pim_cas_floor`, `clk + nRTP <= last_act + nRAS`) are fixed-width bitwise tests and integer comparisons that avoid scanning Host `readq`/`writeq` on the bitmap path itself; separately, `compute_pim_cas_floor_clk()` scans `actq.q` and `pim_q.q` (`pim_q.max = 2`), `has_same_mode_hit_in_q()` scans queues, and the dormant sibling-defer age check (`prea_look_max_age > 1`) scans `hostq->q`.

---

## 3. Parity, Invariants & `evaluate_policies.py` Verification

| Check | Command / Scope | Observed Result |
| :--- | :--- | :--- |
| **All-off vs `AT-BLC` (`SPEC2006 2.15x`)** | `E_BLC` (`eblc_*=off`, `scope=channel`) vs `AT-BLC (ch)` reference | **`IPC 10.227524 == 10.227524`**, `diffs = 0` |
| **PREA-look off vs `1ec2414 Config E` (`SPEC2006 1.25x`)** | `E_BLC` (`prea_look=off`, `scope=eblc_rank`) vs `1ec2414` `spec2006_1.25_full` CSV | **`IPC 5.5108 == 5.5108`**, **`ModePRA 94,465 == 94,465`**, **`QoS 80.00%`**, **`Wrst 1.0174`**, `prea_cnts = (0,0,0,0)` |
| **`PREA` trace accounting (`warmup_insts=0`)** | `record_cmd_trace=on`, `expected_limit_insts=200000` across 8 trace files | **`TRACE_PREA = 7,176 == mode(6,446) + row(4) + ref(726) = 7,176`** |
| **Address balance across final matrix** | All 11 Config F runs (`SPEC2006` + `SPEC2026`) | **`addr_overflow = 0`** everywhere |
| **`evaluate_policies.py --reparse` smoke** | `spec2006 2.15x`, cached `baseline_stats.tar.gz` + fresh Config F | Exit `0`; `[E-BLC Counters]` prints `prea_vetoes=5279, prea_cooled_acts=0, prea_delayed_cycles=5279, prea_overlap_reqs=5274`; CSVs written cleanly |
| **Final `L3016`-only parity suite** | `11` Config F runs vs. `99b7ea8`, `Config E` vs. `1ec2414`, `all_flags_off` vs. `AT-BLC (ch)` | **`13/13` checks passed (`stat_diffs=0`, `tl_diffs=0`, `jl_diffs=0`)** |

---

## 4. Sub-Mechanism Ablation & Negative Result Record (Why Defaults Are `max_age=1, cool_win=0, min_dwell=0, max_pim_veto=2`)

We tested three iterative design hypotheses before freezing `Config F` defaults:

1. **Locking `allow_sw_hostq = false` for the full Host turn regresses `SPEC2006`:**
   - Setting `pref_same = !pim_idle` for both soft preference *and* `allow_sw_hostq = !(pref_same && has_pending_same_mode_host(...))` prevented mode switching whenever unready same-mode misses sat in `hostq`/`actq`. Host stalled into `65,984` uncounted `PIM_BLP` bypasses (`v2 bubble_only`), dropping `SPEC2006 2.15x` IPC from `11.1601` to `9.8621` and inflating `RowPRA` from `118` to `1,475`. Keeping `allow_sw` at `rem_host <= 4` while using `!pim_idle` only as a soft preference (`eff_pref_same`), plus blocking `PIM_BLP` during active deferral, eliminated the regression.
2. **`sibling_defer_veto` (`max_age >= 8`) and tail `ACT` cooling (`cool_win > 0`) hurt borderline `SPEC2006 1.50x` QoS:**
   - On `SPEC2006 1.50x` (`1,050,153` ticks, `100%` QoS target with very tight `0.9967x` margin under Config E):
     - `bubble_only` (`max_age=1, cool=0, veto=0`): `IPC = 8.1581`, **`QoS = 64.3% (9/14)`**, `Wrst = 1.0017` (`+101K` BLP bursts drained non-PIM hits early, leaving subsequent Host turns with more cold misses and `111,400 ModePRA`).
     - `cool2_only` (`cool=2`): `IPC = 8.2046`, `QoS = 92.9% (13/14)`, `Wrst = 1.0029`.
     - `defer24 + cool2 + veto2`: `IPC = 8.2608`, `QoS = 78.6% (11/14)`, `Wrst = 1.0019`.
     - `defer8 + veto2` (`cool=0`): `IPC = 8.2723`, `QoS = 85.7% (12/14)`, `Wrst = 1.0011`.
     - **`veto2_only` (`max_age=1, min_dwell=0, cool_win=0, max_pim_veto=2`):** **`IPC = 8.1913 (+4.82%)`, `QoS = 100.0% (14/14)`, `Wrst = 0.9996`, `RowPRA = 2,933 (-45.6%)`**!
   - Draining up to `2` ready open-row Host hits on `prk` prior to `Host->PIM Mode_PREA` reduces `RowPRA` and lowers pressure enough to retain **100.0% QoS** at `1.50x` while preserving bubble-overlap Host IPC gains.
3. **Preserving Host turn-order parity (`eff_pref_same`) restores `SPEC2006 1.50x` (`100%`) and elevates `SPEC2026 1.25x` (`96.3%`):**
   - Forcing `eff_pref_same = !pim_idle` unconditionally altered Host turn request order even before `qos_at_risk` engaged (`39` fewer PIM bursts already in Epoch 1 of `SPEC2006 1.25x`), dropping `SPEC2006 1.50x` on `1ec2414` to `92.86%` (`1.0006x`). Gating `eff_pref_same = (enable_prea_look && prea_look_max_age > 1) ? !pim_idle : pref_same` restored `SPEC2006 1.50x` to **`100.00%` (`14/14`, `0.9997x`)** and lifted **`SPEC2026 1.25x`** from `1ec2414 Config E`'s **`54.55%` (`1.0181x`)** up to **`96.30%` QoS (`26/27`, `1.0030x` worst; Mix 1 `100.00%`)** with **`-7.92%` `ModePRA/job`** (`-24.2%` whole-run across `13.97` vs. `16.97` jobs) and **`+10.0%` IPC**.
   - On `SPEC2006 1.25x`, `1ec2414 Config E` achieved `80.00%` QoS (`1.0174x`) over `25.00` fractional PIM jobs by blocking Host `BLP` (`19,754` bypasses) and throttling Host cores (`IPC = 5.5108`, `67.05%` slowdown). Unlocking bubble-safe `Host BLP` (`461,535` bypasses) recovers **`+24.8%` Host IPC (`6.8763`)** and trims `RowPRA/job` (`-4.67%`) while completing `22.00` fractional PIM jobs faster in wall-clock (`+5.45% ModePRA/job`, `+2.74% StallCyc/job`), placing all 22 jobs just above the `875K` deadline (`1.003x–1.017x`, `0.00%` QoS) due to higher Host MSHR pressure (`~100%` `host_util`).
4. **Negative Ablation: Host `ACT` Gate (`allow_opening` near PIM rank switch) & Cross-Job `P`-Boost Carry-Over (`pboost_carry`):**
   - To test whether gating fresh Host `ACT`s during `tb_pim_turn && qos_at_risk` near a PIM rank switch (`rem_pim_turn <= 16` or last PIM bank with `cols_remaining <= 32`, `PRE`-only `allow_accessing=false` fallback) and carrying `qos_p_boost_active` across jobs (`ep 0` hold + rollover/resume `turn_P_limit` latch) could recover `SPEC2006 1.25x` QoS, we ablated both mechanisms incrementally on top of `99b7ea8` (`frac_jobs`-normalized):

| Regime & Variant | Host IPC | QoS% | Wrst/Tgt | `frac_jobs` | ModePRA/job | StallCyc/job | Missing Jobs |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **SPEC2006 `1.50x` — `Cfg F (99b7ea8, retained)`** | `8.2637` | **`100.00%`** | **`0.9997`** | `14.75` | `7,403.5` | `728,706.9` | `none` |
| SPEC2006 `1.50x` — `ActGate only (carry=off)` | `8.2561` | `92.86%` | `1.0005` | `14.64` | `7,390.9` | `727,397.5` | `mix0:sched[13]` |
| SPEC2006 `1.50x` — `ActGate + pboost_carry` | `8.2337` | `85.71%` | `1.0063` | `14.47` | `7,376.6` | `726,258.5` | `mix0:sched[11,13]` |
| **SPEC2006 `1.25x` — `Cfg F (99b7ea8, retained)`** | `6.8763` | `0.00%` | **`1.0170`** | `22.00` | `3,984.7` | `551,731.6` | `mix0:sched[0..21]` |
| SPEC2006 `1.25x` — `ActGate only (carry=off)` | `6.8056` | `0.00%` | `1.0198` | `22.00` | `3,964.7` | `552,276.0` | `mix0:sched[0..21]` |
| SPEC2006 `1.25x` — `ActGate + pboost_carry` | `6.8504` | `0.00%` | `1.0198` | `22.00` | `3,789.4` | `543,238.2` | `mix0:sched[0..21]` |
| **SPEC2026 `1.25x` — `Cfg F (99b7ea8, retained)`** | `35.3756` | **`96.30%`** | **`1.0030`** | `13.97` | `4,077.4` | `568,938.2` | `mix0:sched[2]` |
| SPEC2026 `1.25x` — `ActGate only (carry=off)` | `35.5967` | `92.59%` | `1.0155` | `13.95` | `4,093.4` | `570,661.5` | `mix0:sched[1,2]` |
| SPEC2026 `1.25x` — `ActGate + pboost_carry` | `35.5670` | `85.71%` | `1.0197` | `14.00` | `4,005.7` | `567,077.4` | `mix0:sched[1]; mix1:sched[1,2,10]` |

   - Both `ActGate` (blocking non-PIM-rank pre-opens hurt subsequent turns and pushed `Wrst/Tgt` from `0.9997 -> 1.0005` on `SPEC2006 1.50x` and `1.0030 -> 1.0155` on `SPEC2026 1.25x`) and `pboost_carry` (cost an extra `-7.15 pp` and `-6.88 pp` QoS) regressed deadline compliance without recovering `SPEC2006 1.25x` (`1.0198`). We therefore reverted both heuristics and retained `99b7ea8` scheduling (keeping only the `L3016` `(eblc_blp || eblc_prea_look)` `epoch_host_served++` hygiene guard, which preserves `0-diff` parity across all `11/11` Config F runs).

---

## 5. Final Verified Evaluation Results (`1ec2414 Config E` vs. Retained `Config F`, Per-Job Normalized)

On the 4 primary feasible regimes (`SPEC2006 2.15x` and `SPEC2026 2.15x`/`1.75x`/`1.50x`), Config F is roughly neutral versus Config E (`-0.36%` to `+0.23%` Host IPC, `ModePRA/job` flat at `-0.24%` to `+0.70%`, `StallCyc/job` `+1.73%` to `+6.53%`), with the meaningful shifts occurring on the tighter stress regimes (`SPEC2006 1.50x`, `SPEC2006 1.25x`, and `SPEC2026 1.25x`).

Because Config F retires `2M` Host instructions faster at tight targets (running fewer PIM jobs before exit, e.g., `22.00` vs. `25.00` fractional jobs on `SPEC2006 1.25x` and `13.97` vs. `16.97` on `SPEC2026 1.25x`), whole-run PREA/stall totals distort comparisons. All `ModePRA/job`, `RowPRA/job`, and `StallCyc/job` values and percentage deltas below are normalized by each policy's own `frac_jobs = PIM_Requests / (4 x 65536)` (matching [prea_lookahead_comparison_summary.csv](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/results/section4_eblc/prea_lookahead_study/prea_lookahead_comparison_summary.csv)).

### A. SPEC CPU2006 (`16-core`, `2.40 GHz`, `--pim-scope eblc_rank`)

| Target | Config | Host IPC | Host SD | WstCore SD | `frac_jobs` | `ModePRA/job` | `RowPRA/job` | `StallCyc/job` | QoS% (Met/Tot) | Wrst/Tgt | BLP | Veto / Delay / Overlap |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`2.15x`** | `Config E` | `11.1601` | `33.28%` | `47.07%` | `7.00` | `7,812.1` | `16.9` | `750,372.0` | **`100.00%`** | `0.9673` | `259,127` | `0 / 0 / 0` |
| **`2.15x`** | **`Config F`** | `11.1200` | `33.52%` | **`46.38%`** | `7.00` | `7,836.4` (`+0.31%`) | **`7.6`** (`-55.08%`) | `763,390.7` (`+1.73%`) | **`100.00%`** (`7/7`) | **`0.9669`** | **`272,848`** | `5,279 / 5,279 / 5,274` |
| **`1.50x`** | `Config E` | `8.0083` | `52.12%` | `66.50%` | `15.74` | `7,104.7` | `375.6` | `731,113.4` | **`100.00%`** | `0.9976` | `255,315` | `0 / 0 / 0` |
| **`1.50x`** | **`Config F`** | **`8.2637`** (`+3.19%`) | **`50.59%`** | **`64.77%`** | `14.75` | `7,403.5` (`+4.21%`) | **`230.3`** (`-38.69%`) | **`728,706.9`** (`-0.33%`) | **`100.00%`** (`14/14`) | `0.9997` | **`378,123`** | `1,219 / 1,219 / 408,283` |
| **`1.25x`** | `Config E` | `5.5108` | `67.05%` | `74.88%` | `25.00` | `3,778.6` | `2,008.6` | `537,013.4` | **`80.00%`** | `1.0174` | `19,754` | `0 / 0 / 0` |
| **`1.25x`** | **`Config F`** | **`6.8763`** (`+24.78%`) | **`58.89%`** | **`71.19%`** | `22.00` | `3,984.7` (`+5.45%`) | **`1,914.8`** (`-4.67%`) | `551,731.6` (`+2.74%`) | `0.00%` (`0/22`) | **`1.0170`** | **`461,535`** (`23.4x`) | `248 / 248 / 573,694` |

### B. SPEC CPU2026 (`26-benchmark` `2 x 16-core` Mixes, Mix-Averaged)

| Target | Config | Host IPC | Host SD | WstCore SD | `frac_jobs` | `ModePRA/job` | `RowPRA/job` | `StallCyc/job` | QoS% | Wrst/Tgt | BLP | Veto / Delay / Overlap |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`2.15x`** | `Config E` | `40.8575` | `10.20%` | `49.65%` | `4.61` | `7,626.2` | `122.0` | `757,793.6` | **`100.00%`** | `0.9688` | `114,846` | `0 / 0 / 0` |
| **`2.15x`** | **`Config F`** | **`40.8794`** (`+0.05%`) | **`10.12%`** | **`48.81%`** | `4.50` | **`7,607.6`** (`-0.24%`) | `129.9` (`+6.50%`) | `790,338.8` (`+4.29%`) | **`100.00%`** (`9/9`) | `0.9704` | **`137,180`** | `6,919 / 6,919 / 4,970` |
| **`1.75x`** | `Config E` | `40.1259` | `11.89%` | `58.52%` | `6.63` | `7,478.0` | `196.7` | `767,714.6` | **`100.00%`** | `0.9741` | `152,558` | `0 / 0 / 0` |
| **`1.75x`** | **`Config F`** | **`40.2175`** (`+0.23%`) | **`11.67%`** | **`58.13%`** | `6.60` | `7,530.1` (`+0.70%`) | **`168.0`** (`-14.58%`) | `805,931.4` (`+4.98%`) | **`100.00%`** (`13/13`) | **`0.9673`** | **`192,974`** | `9,917 / 9,917 / 12,156` |
| **`1.50x`** | `Config E` | `38.0068` | `16.62%` | `67.71%` | `10.00` | `7,486.2` | `191.0` | `778,025.6` | **`100.00%`** | `0.9897` | `237,842` | `0 / 0 / 0` |
| **`1.50x`** | **`Config F`** | `37.9492` (`-0.15%`) | `16.75%` | **`66.69%`** | `9.66` | `7,487.2` (`+0.01%`) | **`190.1`** (`-0.47%`) | `828,805.9` (`+6.53%`) | **`100.00%`** (`18/18`) | `0.9946` | **`310,529`** | `18,522 / 18,522 / 59,256` |
| **`1.25x`** | `Config E` | `32.1681` | `29.67%` | `77.24%` | `16.97` | `4,428.1` | `1,692.6` | `583,265.5` | `54.55%` | `1.0181` | `26,453` | `0 / 0 / 0` |
| **`1.25x`** | **`Config F`** | **`35.3756`** (`+9.97%`) | **`22.48%`** | **`72.45%`** | `13.97` | **`4,077.4`** (`-7.92%`) | `1,864.3` (`+10.14%`) | **`568,938.2`** (`-2.46%`) | **`96.30%`** (`26/27`) | **`1.0030`** | **`337,064`** (`12.7x`) | `970 / 970 / 341,801` |

*(Regime-matched `AT-BLC (channel)` baselines in the packaged directories achieve: `SPEC2006 2.15x = 10.2275 IPC / 100.00% / 0.9180x`, `1.50x = 7.5177 IPC / 100.00% / 0.9706x`, `1.25x = 5.8414 IPC / 0.00% / 1.1653x`; `SPEC2026 2.15x = 39.7954 IPC / 100.00% / 0.9206x`, `1.75x = 38.2478 IPC / 100.00% / 0.9158x`, `1.50x = 35.9567 IPC / 100.00% / 0.9782x`, `1.25x = 35.1640 IPC / 0.00% / 1.1753x`. Cached `target2.15` `FR-FCFS`/`Batch`/`ST-BLC` rows are excluded on non-`2.15x` runs.)*

*(Note: Under default `max_age = 1`, `sibling_defer_veto` is inactive, so only the `Host->PIM` open-hit veto path fires and `PREA_Vetoes == PREA_Delayed_Cycles` 1:1. `PREA_Overlap_Reqs` excludes baseline `!qos_at_risk` BLP bypasses and counts overlapped DRAM commands (`PRE`/`ACT`/`RD`) rather than unique requests, so a single multi-command bypassed request can contribute multiple increments and allow `PREA_Overlap_Reqs > EBLC_BLP_Bypasses`.)*

*Per-mix SPEC CPU2026 `1.25x` Config F breakdown:*
- `Mix 0` (memory-heavier): Host IPC `31.4584` (`SD 25.44%`, `WstCore 73.08%`), `ModePRA 69,394`, `QoS 93.75% (15/16)`, `Wrst 1.0030x`, `V=996`, `O=465,597`.
- `Mix 1` (lighter): Host IPC `39.2928` (`SD 19.53%`, `WstCore 71.82%`), `ModePRA 44,554`, `QoS 100.00% (11/11)`, `Wrst 0.9974x`, `V=945`, `O=218,005`.
