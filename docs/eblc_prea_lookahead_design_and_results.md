# E-BLC Config F (`eblc_prea_look`): PREA Lookahead Design, Hardware Cost, Ablations & Step 4 Verification

> **Scope:** Config F implementation in [Controller.h](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/src/Controller.h) and [evaluate_policies.py](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/evaluate_policies.py), rebased cleanly onto `origin/main` commit `1ec2414` (`P=128` hysteresis + `epoch_host_budget` clamp from `a8ea09c`, on top of Step 1/2 audit [prea_lookahead_audit_step2.md](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/docs/prea_lookahead_audit_step2.md)).
> **Evaluated Config:** `LPDDR5_8Gb_x16 @ LPDDR5_6400`, `4 ch x 2 ranks x 16 banks`, `3:4` clock ratio (`2.40 GHz` CPU / `3.20 GHz` DRAM, `tCK = 0.3125 ns`), `pim_work = 65536/ch`, `--pim-scope eblc_rank`, all baseline policies (`Baseline`, `FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`, `PIM-Only`) reused without re-running.

---

## 1. Architecture & Sub-Mechanisms (`Config F = E_BLC + eblc_prea_look`)

All Config F logic in [Controller.h](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/src/Controller.h) is strictly gated on `policy_type == PolicyType::E_BLC && eblc_prea_look && !configs.is_pim_only()`. When `eblc_prea_look = off`, zero scheduling decisions or stats change.

1. **`O(1)` Per-Rank / Per-Bank / Per-BG Pending-Work Tracking:**
   - Updated incrementally on `enqueue()`, `actq` promotion, and `queue->q.erase()` via `prea_bmp_add_host()` and `prea_bmp_remove_host()`:
     - `prea_host_bank_bmp[rk]` (16-bit bank occupancy bitmap), `prea_host_bg_bmp[rk]` (4-bit bank-group bitmap)
     - `prea_host_bank_cnt[rk][bk]`, `prea_host_rd_rank_cnt[rk]`, `prea_host_wr_rank_cnt[rk]`, `prea_host_actq_cnt[rk]`
     - `prea_rank_last_host_act_clk[rk]` (last Host `ACT` timestamp for mandatory `tRAS` pre-`PREA` window calculation)
   - `get_pim_lookahead_rank()` identifies `pim_next_r` from `pim_q.q.front()` (or `pim_gen.current_rank`) in `O(1)`.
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

**Per-Channel Hardware Storage Estimate (`R = 2` ranks, `B = 16` banks, `4` BGs/rank, `Q = 32..64` queue depth):**

| Structure | Per-Channel Sizing | Bits / Ch | Purpose |
| :--- | :--- | :---: | :--- |
| `prea_host_bank_bmp` | `R x 16` bits | `32` | `O(1)` rank/bank Host-pending check |
| `prea_host_bg_bmp` | `R x 4` bits | `8` | `O(1)` bank-group Host-pending check |
| `prea_host_{rd,wr,actq}_cnt` | `3 x R x 6`-bit counters | `36` | Rank Host queue/in-flight depth |
| `prea_host_bank_cnt` | `R x B x 6`-bit refcounts | `192` | Exact bitmap clear without queue scan |
| `prea_rank_last_host_act_clk` | `R x 16`-bit relative timer | `32` | `tRAS` pre-`PREA` drain window |
| Veto / deferral / state regs | `max_pim_veto` (2b), `defer_active` (1b), `defer_start` (16b) | `19` | Bounded veto/escape tracking |
| **Total Lookahead Logic State** | *(excl. `Stats` & existing `bank_pim_cas_ready`)* | **`319 bits`** | **~`40 B` per channel (<`0.16 KB` across 4 ch)** |

All checks (`prea_host_bank_bmp[rk] != 0`, `clk + nBL + nRTRS <= pim_cas_floor`, `clk + nRTP <= last_act + nRAS`) are fixed-width bitwise tests and integer comparisons—no CAMs or extra multi-cycle queue scans are added on the critical path.

---

## 3. Parity, Invariants & `evaluate_policies.py` Verification

| Check | Command / Scope | Observed Result |
| :--- | :--- | :--- |
| **All-off vs `AT-BLC` (`SPEC2006 2.15x`)** | `E_BLC` (`eblc_*=off`, `scope=channel`) vs `AT-BLC (ch)` reference | **`IPC 10.227524 == 10.227524`**, `diffs = 0` |
| **PREA-look off vs `1ec2414 Config E` (`SPEC2006 1.25x`)** | `E_BLC` (`prea_look=off`, `scope=eblc_rank`) vs `1ec2414` `spec2006_1.25_full` CSV | **`IPC 5.5108 == 5.5108`**, **`ModePRA 94,465 == 94,465`**, **`QoS 80.00%`**, **`Wrst 1.0174`**, `prea_cnts = (0,0,0,0)` |
| **`PREA` trace accounting (`warmup_insts=0`)** | `record_cmd_trace=on`, `expected_limit_insts=200000` across 8 trace files | **`TRACE_PREA = 7,176 == mode(6,446) + row(4) + ref(726) = 7,176`** |
| **Address balance across final matrix** | All 11 Config F runs (`SPEC2006` + `SPEC2026`) | **`addr_overflow = 0`** everywhere |
| **`evaluate_policies.py --reparse` smoke** | `spec2006 2.15x`, cached `baseline_stats.tar.gz` + fresh Config F | Exit `0`; `[E-BLC Counters]` prints `prea_vetoes=5279, prea_cooled_acts=0, prea_delayed_cycles=5279, prea_overlap_reqs=5274`; CSVs written cleanly |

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
   - Forcing `eff_pref_same = !pim_idle` unconditionally altered Host turn request order even before `qos_at_risk` engaged (`39` fewer PIM bursts already in Epoch 1 of `SPEC2006 1.25x`), dropping `SPEC2006 1.50x` on `1ec2414` to `92.86%` (`1.0006x`). Gating `eff_pref_same = (enable_prea_look && prea_look_max_age > 1) ? !pim_idle : pref_same` restored `SPEC2006 1.50x` to **`100.00%` (`14/14`, `0.9997x`)** and lifted **`SPEC2026 1.25x`** from `1ec2414 Config E`'s **`54.55%` (`1.0181x`)** up to **`96.30%` QoS (`26/27`, `1.0030x` worst; Mix 1 `100.00%`)** with **`-24.2%` `ModePRA`** and **`+10.0%` IPC**.
   - On `SPEC2006 1.25x`, `1ec2414 Config E` achieved `80.00%` QoS (`1.0174x`) by blocking Host `BLP` (`19,754` bypasses) and throttling Host cores (`IPC = 5.5108`, `67.05%` slowdown). Unlocking bubble-safe `Host BLP` (`461,535` bypasses) recovers **`+24.8%` Host IPC (`6.8763`)**, improves worst-job ratio slightly (`1.0174x -> 1.0170x`), and cuts `ModePRA` (`-7.2%`), `RowPRA` (`-16.1%`), and `StallCyc` (`-9.6%`), while placing all 22 jobs just above the `875K` deadline (`1.003x–1.017x`, `0.00%` QoS) due to higher Host MSHR pressure (`~100%` `host_util`).

---

## 5. Final Verified Evaluation Results (`1ec2414 Config E` vs. Rebased `Config F`)

### A. SPEC CPU2006 (`16-core`, `2.40 GHz`, `--pim-scope eblc_rank`)

| Target | Config | Host IPC | Host SD | WstCore SD | ModePRA | RowPRA | StallCyc | QoS% (Met/Tot) | Wrst/Tgt | BLP | Veto / Delay / Overlap |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`2.15x`** | `Config E` | `11.1601` | `33.28%` | `47.07%` | `54,685` | `118` | `5,252,604` | **`100.00%`** | `0.9673` | `259,127` | `0 / 0 / 0` |
| **`2.15x`** | **`Config F`** | `11.1200` | `33.52%` | **`46.38%`** | `54,855` | **`53`** (`-55.1%`) | `5,343,735` | **`100.00%`** (`7/7`) | **`0.9669`** | **`272,848`** | `5,279 / 5,279 / 5,274` |
| **`1.50x`** | `Config E` | `8.0083` | `52.12%` | `66.50%` | `111,822` | `5,911` | `11,507,182` | **`100.00%`** | `0.9976` | `255,315` | `0 / 0 / 0` |
| **`1.50x`** | **`Config F`** | **`8.2637`** (`+3.2%`) | **`50.59%`** | **`64.77%`** | **`109,217`** (`-2.3%`) | **`3,397`** (`-42.5%`) | **`10,749,989`** (`-6.6%`) | **`100.00%`** (`14/14`) | `0.9997` | **`378,123`** | `1,219 / 1,219 / 408,283` |
| **`1.25x`** | `Config E` | `5.5108` | `67.05%` | `74.88%` | `94,465` | `50,215` | `13,425,334` | **`80.00%`** | `1.0174` | `19,754` | `0 / 0 / 0` |
| **`1.25x`** | **`Config F`** | **`6.8763`** (`+24.8%`) | **`58.89%`** | **`71.19%`** | **`87,663`** (`-7.2%`) | **`42,125`** (`-16.1%`) | **`12,138,096`** (`-9.6%`) | `0.00%` (`0/22`) | **`1.0170`** | **`461,535`** (`23.4x`) | `248 / 248 / 573,694` |

### B. SPEC CPU2026 (`26-benchmark` `2 x 16-core` Mixes, Mix-Averaged)

| Target | Config | Host IPC | Host SD | WstCore SD | ModePRA | RowPRA | StallCyc | QoS% | Wrst/Tgt | BLP | Veto / Delay / Overlap |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`2.15x`** | `Config E` | `40.8575` | `10.20%` | `49.65%` | `35,141` | `562` | `3,491,845` | **`100.00%`** | `0.9688` | `114,846` | `0 / 0 / 0` |
| **`2.15x`** | **`Config F`** | **`40.8794`** | **`10.12%`** | **`48.81%`** | **`34,262`** (`-2.5%`) | `585` | `3,559,398` | **`100.00%`** (`9/9`) | `0.9704` | **`137,180`** | `6,919 / 6,919 / 4,970` |
| **`1.75x`** | `Config E` | `40.1259` | `11.89%` | `58.52%` | `49,584` | `1,304` | `5,090,432` | **`100.00%`** | `0.9741` | `152,558` | `0 / 0 / 0` |
| **`1.75x`** | **`Config F`** | **`40.2175`** | **`11.67%`** | **`58.13%`** | `49,665` | **`1,108`** (`-15.0%`) | `5,315,518` | **`100.00%`** (`13/13`) | **`0.9673`** | **`192,974`** | `9,917 / 9,917 / 12,156` |
| **`1.50x`** | `Config E` | `38.0068` | `16.62%` | `67.71%` | `74,862` | `1,910` | `7,780,256` | **`100.00%`** | `0.9897` | `237,842` | `0 / 0 / 0` |
| **`1.50x`** | **`Config F`** | `37.9492` | `16.75%` | **`66.69%`** | **`72,351`** (`-3.4%`) | **`1,837`** (`-3.8%`) | `8,009,006` | **`100.00%`** (`18/18`) | `0.9946` | **`310,529`** | `18,522 / 18,522 / 59,256` |
| **`1.25x`** | `Config E` | `32.1681` | `29.67%` | `77.24%` | `75,156` | `28,728` | `9,899,538` | `54.55%` | `1.0181` | `26,453` | `0 / 0 / 0` |
| **`1.25x`** | **`Config F`** | **`35.3756`** (`+10.0%`) | **`22.48%`** | **`72.45%`** | **`56,974`** (`-24.2%`) | **`26,050`** (`-9.3%`) | **`7,949,812`** (`-19.7%`) | **`96.30%`** (`26/27`) | **`1.0030`** | **`337,064`** (`12.7x`) | `970 / 970 / 341,801` |

*(Note: Under default `max_age = 1`, `sibling_defer_veto` is inactive, so only the `Host->PIM` open-hit veto path fires and `PREA_Vetoes == PREA_Delayed_Cycles` 1:1. `PREA_Overlap_Reqs` excludes baseline `!qos_at_risk` BLP bypasses and counts overlapped DRAM commands (`PRE`/`ACT`/`RD`) rather than unique requests, so a single multi-command bypassed request can contribute multiple increments and allow `PREA_Overlap_Reqs > EBLC_BLP_Bypasses`.)*

*Per-mix SPEC CPU2026 `1.25x` Config F breakdown:*
- `Mix 0` (memory-heavier): Host IPC `31.4584` (`SD 25.44%`, `WstCore 73.08%`), `ModePRA 69,394`, `QoS 93.75% (15/16)`, `Wrst 1.0030x`, `V=996`, `O=465,597`.
- `Mix 1` (lighter): Host IPC `39.2928` (`SD 19.53%`, `WstCore 71.82%`), `ModePRA 44,554`, `QoS 100.00% (11/11)`, `Wrst 0.9974x`, `V=945`, `O=218,005`.
