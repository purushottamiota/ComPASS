# E-BLC Config F (`eblc_prea_look`): PREA Lookahead Design, Hardware Cost, Ablations & Step 4 Verification

> **Scope:** Config F implementation in [Controller.h](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/src/Controller.h) and [evaluate_policies.py](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/evaluate_policies.py), built on top of Step 1/2 audit commit `6aaff48` ([prea_lookahead_audit_step2.md](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/docs/prea_lookahead_audit_step2.md)) and reference Config E baseline `ef74348`.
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
   - `find_best_req()` accepts `cool_new_act_rank_mask` (with `out_cooled_act`) and `pref_same` is decoupled into soft preference (`eff_pref_same = !pim_idle`) vs. mode-switch lockout (`allow_sw_hostq`, preserved at `rem_host <= 4`).
   - Bounded sibling deferral (`prea_look_max_age`), minimum dwell (`prea_look_min_dwell`), and tail `ACT` cooling (`prea_look_cool_win`) remain exposed as `.cfg` parameters for ablation; `PIM_BLP` bypasses during active deferral are blocked via `!deferring_now` and `avoid_mask |= block_pim_mask | cool_pim_mask`.

---

## 2. Telemetry & Hardware Implementation Cost (Section 8 / Acceptance Criterion 7)

Four `ScalarStat` counters are exported per channel in [Controller.h](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/src/Controller.h) and aggregated in [evaluate_policies.py](file:///c:/Users/Ruchi/OneDrive/Desktop/CS5290-Paper/ComPASS/ramulator/evaluate_policies.py) (`[E-BLC Counters]` banner + `compass_evaluation_metrics.csv`):

- `eblc_prea_vetoes` (`PREA_Vetoes`) — `Host->PIM` open-hit veto transitions + `sibling_defer_veto` episodes
- `eblc_prea_cooled_acts` (`PREA_Cooled_ACTs`) — tail-window cold Host `ACT` suppressions (active when `cool_win > 0`)
- `eblc_prea_delayed_cycles` (`PREA_Delayed_Cycles`) — cycles spent delaying `Mode_PREA` (under default `max_age = 1`, `sibling_defer_veto` is off, so only the `Host->PIM` open-hit veto path triggers and increments `PREA_Vetoes` and `PREA_Delayed_Cycles` 1:1)
- `eblc_prea_overlap_reqs` (`PREA_Overlap_Reqs`) — strictly net-new requests unlocked by `eblc_prea_look` (`tRAS`-window drain + `qos_at_risk` bubble overlap + tail overlap; baseline `!qos_at_risk` BLP bypasses already present in Config E are excluded)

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
| **All-off vs `AT-BLC` (`SPEC2006 2.15x`)** | `E_BLC` (`eblc_*=off`, `scope=channel`) vs `ef74348` `s06_atblc_ch` | **`IPC 10.227524 == 10.227524`**, `diffs = 0` |
| **PREA-look off vs `Config E` (`SPEC2006 2.15x`)** | `E_BLC` (`prea_look=off`, `scope=eblc_rank`) vs `ef74348` `s06_eblc_full_215` | **`IPC 11.160113 == 11.160113`**, `diffs = 0` |
| **All-off vs `AT-BLC` (`SPEC2026 Mix0`)** | `E_BLC` (`eblc_*=off`, `scope=channel`) vs `ef74348` `s26_atblc_m0` | **`IPC 36.956230 == 36.956230`**, `diffs = 0` |
| **`PREA` trace accounting (`warmup_insts=0`)** | `record_cmd_trace=on`, `expected_limit_insts=200000` across 8 trace files | **`TRACE_PREA = 7,110 == mode(6,389) + row(5) + ref(716) = 7,110`** |
| **Address balance across final matrix** | All 11 Config F runs (`SPEC2006` + `SPEC2026`) | **`addr_overflow = 0`**, Host Rank CV `0.07%–2.49%`, BG CV `1.48%–3.26%` |
| **`evaluate_policies.py --reparse` smoke** | `spec2006 2.15x`, cached `baseline_stats.tar.gz` + fresh Config F | Exit `0`; `[E-BLC Counters]` prints `prea_vetoes=5079, prea_cooled_acts=0, prea_delayed_cycles=5079, prea_overlap_reqs=5543`; CSVs written cleanly |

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
3. **Why `1.25x` (`875,128` ticks) remains at `~1.062x` even with `-15.5%` to `-22.8% ModePRA`:**
   - Under `E-BLC`, `compute_pim_turn_quota()` only escalates `P` from `64` to `128` when `last_qos_slack_ratio < -0.06`. Every cycle reclaimed from `Mode_PREA` reduction (`-15.5%` `SPEC2006`, `-22.8%` `SPEC2026 Mix0`) and bubble overlap lifts PIM slack toward `-0.05`, causing the closed-loop QoS controller to turn `P_boost` off earlier and convert all reclaimed DRAM bandwidth into **Host performance** (`+25.6%` IPC on `SPEC2006 1.25x`, `+12.9%` on `SPEC2026 1.25x Mix0`) rather than pushing `Wrst` below `1.06x` without modifying Config E's `-0.06` threshold.

---

## 5. Final Verified Evaluation Results (`Config E` vs. Final Rebuilt `Config F`)

### A. SPEC CPU2006 (`16-core`, `2.40 GHz`, `--pim-scope eblc_rank`)

| Target | Config | Host IPC | Host SD | WstCore SD | ModePRA | RowPRA | StallCyc | QoS% (Met/Tot) | Wrst/Tgt | BLP | Veto / Delay / Overlap |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`2.15x`** | `Config E` | `11.1601` | `33.28%` | `47.07%` | `54,685` | `118` | `5,252,604` | **`100.0%` (`7/7`)** | `0.9673` | `259,127` | `0 / 0 / 0` |
| **`2.15x`** | **`Config F`** | `11.1394` | `33.40%` | **`46.27%`** | `54,781` | **`76`** (`-35.6%`) | `5,334,706` | **`100.0%` (`7/7`)** | `0.9701` | **`275,745`** | `5,079 / 5,079 / 5,543` |
| **`1.50x`** | `Config E` | `7.8145` | `53.28%` | `66.50%` | `109,070` | `5,394` | `11,188,075` | **`100.0%` (`15/15`)** | `0.9967` | `273,175` | `0 / 0 / 0` |
| **`1.50x`** | **`Config F`** | **`8.1913`** (`+4.8%`) | **`51.03%`** | **`64.66%`** | `109,780` | **`2,933`** (`-45.6%`) | **`10,723,768`** | **`100.0%` (`14/14`)** | `0.9996` | **`371,913`** | `380 / 380 / 484,922` |
| **`1.25x`** | `Config E` | `5.5987` | `66.53%` | `76.43%` | `136,462` | `37,237` | `16,478,621` | `0.0%` (`0/27`) | `1.0616` | `17,288` | `0 / 0 / 0` |
| **`1.25x`** | **`Config F`** | **`7.0344`** (`+25.6%`) | **`57.94%`** | **`73.23%`** | **`115,253`** (`-15.5%`) | **`33,380`** (`-10.4%`) | **`13,984,037`** (`-15.1%`) | `0.0%` (`0/23`) | `1.0624` | **`520,703`** (`30.1x`) | `259 / 259 / 660,252` |

### B. SPEC CPU2026 (`26-benchmark` `2 x 16-core` Mixes, Mix-Averaged)

| Target | Config | Host IPC | Host SD | WstCore SD | ModePRA | RowPRA | StallCyc | QoS% (Met/Tot) | Wrst/Tgt | BLP | Veto / Delay / Overlap |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`2.15x`** | `Config E` | `40.8575` | `10.20%` | `49.65%` | `35,141` | `562` | `3,491,845` | **`100.0%` (`9/9`)** | `0.9688` | `114,846` | `0 / 0 / 0` |
| **`2.15x`** | **`Config F`** | `40.8420` | `10.21%` | **`49.15%`** | **`34,565`** (`-1.6%`) | `578` | `3,588,382` | **`100.0%` (`9/9`)** | **`0.9635`** | **`131,976`** | `6,772 / 6,772 / 5,173` |
| **`1.75x`** | `Config E` | `40.1259` | `11.89%` | `58.52%` | `49,584` | `1,304` | `5,090,432` | **`100.0%` (`13/13`)** | `0.9741` | `152,558` | `0 / 0 / 0` |
| **`1.75x`** | **`Config F`** | **`40.2306`** | **`11.64%`** | **`57.80%`** | **`49,252`** | **`1,102`** (`-15.5%`) | `5,251,008` | **`100.0%` (`13/13`)** | **`0.9714`** | **`192,414`** | `10,140 / 10,140 / 12,444` |
| **`1.50x`** | `Config E` | `38.0486` | `16.55%` | `67.66%` | `74,897` | `1,903` | `7,823,433` | **`100.0%` (`20/20`)** | `0.9883` | `240,197` | `0 / 0 / 0` |
| **`1.50x`** | **`Config F`** | **`38.1130`** | **`16.36%`** | **`66.78%`** | **`72,802`** (`-2.8%`) | **`1,770`** | `8,019,004` | **`100.0%` (`18/18`)** | `0.9946` | **`304,788`** | `18,006 / 18,006 / 70,522` |
| **`1.25x`** | `Config E` | `33.4195` | `26.92%` | `79.52%` | `111,219` | `17,986` | `12,596,667` | `0.0%` (`0/37`) | `1.0612` | `12,386` | `0 / 0 / 0` |
| **`1.25x`** | **`Config F`** | **`36.4246`** (`+9.0%`) | **`20.17%`** (`-6.75pp`) | **`75.01%`** (`-4.51pp`) | **`86,444`** (`-22.3%`) | **`17,063`** (`-5.1%`) | **`10,248,376`** (`-18.6%`) | `0.0%` (`0/30`) | `1.0621` | **`381,398`** (`30.8x`) | `853 / 853 / 392,803` |

*(Note: Under default `max_age = 1`, `sibling_defer_veto` is inactive, so only the `Host->PIM` open-hit veto path fires and `PREA_Vetoes == PREA_Delayed_Cycles` 1:1. `PREA_Overlap_Reqs` excludes baseline `!qos_at_risk` BLP bypasses.)*

*Per-mix SPEC CPU2026 breakdown (`Mix 0` memory-heavier / `Mix 1` lighter):*
- `1.25x Mix 0`: Host IPC **`28.7787 -> 32.4796 (+12.86%)`**, Slowdown **`31.79% -> 23.02% (-8.77 pp)`**, ModePRA **`137,156 -> 105,826 (-22.8%)`**, Stall **`15.38M -> 12.49M (-18.8%)`**, BLP **`17,873 -> 513,724`**.
- `1.25x Mix 1`: Host IPC **`38.0604 -> 40.3695 (+6.07%)`**, Slowdown **`22.05% -> 17.32% (-4.73 pp)`**, ModePRA **`85,282 -> 67,063 (-21.4%)`**, Stall **`9.81M -> 8.00M (-18.4%)`**, BLP **`6,900 -> 249,071`**.
