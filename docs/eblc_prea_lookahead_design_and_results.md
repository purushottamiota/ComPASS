# E-BLC Config F (`eblc_prea_look`): PREA Lookahead Design, Hardware Cost, Ablations & Step 4 Verification

> **Scope:** Config F (`eblc_prea_look`) in [Controller.h](../ramulator/src/Controller.h) and [evaluate_policies.py](../ramulator/evaluate_policies.py) at current `main` (`5b85ec80` / `f3b3f47`), incorporating JESD209-5C Table 339 timings (`b7e6fda`), the `2c65a85` `qos_at_risk` override over PREA-lookahead overlap, the `5b85ec80` `L2682–2684` `turn_base_N` update (`enable_qos`), per-rank `rank_last_prea_clk[rk]` observational stall tracking, and decoupled `base_N` lending (`eblc_decouple_base_n`).
> **Canonical Evaluated Config:** `LPDDR5_8Gb_x16 @ LPDDR5_6400` (`nCL=68`, `nRCD=60`, `nRPpb=60`, `nRPab=68`, `nCWL=36`, `nRAS=136`, `nRC=196`, `nWR=112`, full sibling-rank turnarounds), `4 ch x 2 ranks x 16 banks`, `3:4` clock ratio (`2.40 GHz` CPU / `3.20 GHz` DRAM, `tCK = 0.3125 ns`), `pim_work = 65536/ch`. Canonical target reference for **all** policies (including `--pim-scope eblc_rank` and the `AT-BLC (rank)` control) is channel-scope **`PIM-Only = 709,928` ticks** (`Target = 887,410 / 1,064,892 / 1,242,374 / 1,526,345 / 2,129,784` at `1.25x / 1.50x / 1.75x / 2.15x / 3.00x`).
> **Unified Dataset:** [canonical_709928_summary.csv](../ramulator/results/eblc/canonical_709928_5b85ec80/canonical_709928_summary.csv) (`102` verified `PIM-Only = 709,928` rows combining fresh `5b85ec80` runs in [canonical_709928_5b85ec80](../ramulator/results/eblc/canonical_709928_5b85ec80/), [eblc_blp](../ramulator/results/eblc/eblc_blp/), [jedec_blp_and_coupled_lending_ablation](../ramulator/results/eblc/jedec_blp_and_coupled_lending_ablation/) valid `*_off` rows, and [decoupled_and_tight_qos](../ramulator/results/eblc/decoupled_and_tight_qos/)). Historical pre-JESD209-5C design iterations remain in §4 below for provenance.

---

## 1. Architecture & Sub-Mechanisms (`Config F = E_BLC + eblc_prea_look`)

All Config F logic in [Controller.h](../ramulator/src/Controller.h) is strictly gated on `policy_type == PolicyType::E_BLC && eblc_prea_look && !configs.is_pim_only()`. When `eblc_prea_look = off`, zero scheduling decisions or stats change.

**Default Active vs. Disabled Sub-Mechanisms (Post-`2c65a85` / `5b85ec80`):** Under default Config F settings on current `main`, **two** mechanisms are active: (a) pre-`PREA` `tRAS`-wait `nRAS` drain **gated on `!(enable_qos && qos_at_risk)`** (`2c65a85`), and (b) bounded `Host->PIM` open-hit veto (`prea_look_max_pim_veto = 2`, active when `!qos_at_risk`). The prior `qos_at_risk` bubble-aware Host BLP overlap branch (`compute_pim_cas_floor_clk()`) was **removed by `2c65a85` and deleted as dead code in `5b85ec80`**, so `qos_at_risk` unconditionally gates Host BLP bypasses (`eblc_qos_blocked_blp_cycles`). Three lookahead-deferral/cooling mechanisms remain **disabled by default** (`prea_look_max_age = 1`, `prea_look_min_dwell = 0`, `prea_look_cool_win = 0`): sibling-deferral veto, tail `ACT` cooling, and early tail yield.

1. **Per-Rank / Per-Bank / Per-BG Pending-Work Tracking ($O(1)$ bitmaps & counters):**
   - Updated incrementally on `enqueue()`, `actq` promotion, and `queue->q.erase()` via `prea_bmp_add_host()` and `prea_bmp_remove_host()`:
     - `prea_host_bank_bmp[rk]` (16-bit bank occupancy bitmap), `prea_host_bg_bmp[rk]` (4-bit bank-group bitmap)
     - `prea_host_bank_cnt[rk][bk]`, `prea_host_rd_rank_cnt[rk]`, `prea_host_wr_rank_cnt[rk]`, `prea_host_actq_cnt[rk]`
     - `prea_rank_last_host_act_clk[rk]` (last Host `ACT` timestamp for mandatory `tRAS` pre-`PREA` window calculation)
   - Both these pending-work bitmaps/counters and `get_pim_lookahead_rank()` (which identifies `pim_next_r` from `pim_q.q.front()` or `pim_gen.current_rank`) are $O(1)$ lookups without scanning `readq`/`writeq`/`actq`. `has_same_mode_hit_in_q()` scans its target queue, and the dormant sibling-defer age check (when `prea_look_max_age > 1`) scans `hostq->q`.
2. **`qos_at_risk` Override Over PREA-Lookahead Overlap (`2c65a85` / `5b85ec80`):**
   - Prior to `2c65a85`, Config F attempted bubble-safe Host `RD`/`PRE`/`ACT` overlap during `tb_pim_turn && qos_at_risk` using `compute_pim_cas_floor_clk()` (`clk + nBL + nRTRS <= pim_cas_floor`).
   - In `2c65a85`, that `enable_prea_look` bubble-overlap branch inside `if (enable_qos && qos_at_risk)` was removed so `qos_at_risk` strictly protects PIM deadline recovery (`++eblc_qos_blocked_blp_cycles; dbg_qos_blp_gated = true;`). `5b85ec80` deleted the unused `compute_pim_cas_floor_clk()` helper and also added `max(compute_host_base_quota(), min(consecutive_host + count_host_in_flight(), N_max))` to `turn_base_N` (`L2682–2684`, active whenever `enable_qos` is on).
3. **Pre-`PREA` `tRAS` Drain & Bounded `Host->PIM` Open-Hit Veto:**
   - During a `tb_pim_turn` transition on rank `prk`, when `!(enable_qos && qos_at_risk)` (`2c65a85` guard), if a prior Host `ACT` holds `PREA` back until `last_host_act + nRAS` (`nRAS = 136` under JESD209-5C), ready Host `RD` hits (`readq`, `clk + nRTP <= ras_done`) drain for free (`eblc_prea_overlap_reqs`).
   - Additionally, when `!qos_at_risk`, up to `prea_look_max_pim_veto` (`2` default) ready open-row Host `RD` hits on `prk` drain before issuing `Host->PIM` `Mode_PREA` (`eblc_prea_vetoes`, `eblc_prea_delayed_cycles`).
4. **Host-Turn Lookahead Deferral & Tail `ACT` Cooling (Configurable, Ablated Off by Default):**
   - `find_best_req()` accepts `cool_new_act_rank_mask` (with `out_cooled_act`) and `pref_same` is decoupled into soft preference (`eff_pref_same = (enable_prea_look && prea_look_max_age > 1) ? !pim_idle : pref_same`) vs. mode-switch lockout (`allow_sw_hostq`, preserved at `rem_host <= 4`).
   - Bounded sibling deferral (`prea_look_max_age`), minimum dwell (`prea_look_min_dwell`), and tail `ACT` cooling (`prea_look_cool_win`) remain exposed as `.cfg` parameters for ablation; `PIM_BLP` bypasses during active deferral are blocked via `!deferring_now` and `avoid_mask |= block_pim_mask | cool_pim_mask`.

---

## 2. Telemetry & Hardware Implementation Cost

Four `ScalarStat` counters are exported per channel in [Controller.h](../ramulator/src/Controller.h) and aggregated in [evaluate_policies.py](../ramulator/evaluate_policies.py) (`[E-BLC Counters]` banner + `compass_evaluation_metrics.csv`):

- `eblc_prea_vetoes` (`PREA_Vetoes`) — `Host->PIM` open-hit veto transitions + `sibling_defer_veto` episodes
- `eblc_prea_cooled_acts` (`PREA_Cooled_ACTs`) — tail-window cold Host `ACT` suppressions (active when `cool_win > 0`)
- `eblc_prea_delayed_cycles` (`PREA_Delayed_Cycles`) — `Mode_PREA` veto/deferral event count (`1` per `Host->PIM` open-hit veto or `sibling_defer_veto` cycle; under default `max_age = 1`, `sibling_defer_veto` is off, so only the `Host->PIM` open-hit veto path triggers and increments `PREA_Vetoes` and `PREA_Delayed_Cycles` 1:1)
- `eblc_prea_overlap_reqs` (`PREA_Overlap_Reqs`) — overlapped DRAM commands (`PRE`, `ACT`, and `RD`/`WR`) unlocked by `eblc_prea_look` (`tRAS`-window drain + `qos_at_risk` bubble overlap + tail overlap; baseline `!qos_at_risk` BLP bypasses already present in Config E are excluded). Because a single bypassed row-conflict request can issue multiple commands (e.g., `PRE` + `ACT` + `RD`) while `EBLC_BLP_Bypasses` increments only once per unique request (`if (req->is_first_command)`), `PREA_Overlap_Reqs` can exceed `EBLC_BLP_Bypasses` (e.g., `573,694` overlapped commands vs. `461,535` unique bypassed requests on `SPEC2006 1.25x`).

**Per-Channel Hardware Storage Estimate (`R = 2` ranks, `B = 16` banks, `4` BGs/rank, `readq.max = writeq.max = 64`):**

| Structure | Per-Channel Sizing | Bits / Ch | Purpose |
| :--- | :--- | :---: | :--- |
| `prea_host_bank_bmp` | `R x 16` bits | `32` | `O(1)` rank/bank Host-pending check |
| `prea_host_bg_bmp` | `R x 4` bits | `8` | `O(1)` bank-group Host-pending check |
| `prea_host_{rd,wr,actq}_cnt` | `3 x R x 7`-bit counters (`0..64` queue depth) | `42` | Rank Host queue/in-flight depth |
| `prea_host_bank_cnt` | `R x B x 8`-bit refcounts (`readq+writeq` max `128`) | `256` | Exact bitmap clear without queue scan |
| `prea_rank_last_host_act_clk` | `R x 8`-bit relative timer (`nRAS = 134` legacy; `136` JESD209-5C, both fit in 8b) | `16` | `tRAS` pre-`PREA` drain window |
| Veto / deferral / state regs | `max_pim_veto` (2b), `defer_active` (1b), `defer_start` (16b) | `19` | Bounded veto/escape tracking |
| **Total Lookahead Logic State** | *(excl. `Stats` & existing `bank_pim_cas_ready`)* | **`373 bits`** | **~`46.6 B` per channel (<`0.19 KB` across 4 ch)** |

The pending-work bitmap/counter checks (`prea_host_bank_bmp[rk] != 0`, `prea_host_{rd,wr,actq}_cnt`, `get_pim_lookahead_rank()`) and cycle bounds (`clk + nRTP <= last_act + nRAS`) are fixed-width bitwise tests and integer comparisons that avoid scanning Host `readq`/`writeq` on the bitmap path itself; separately, `has_same_mode_hit_in_q()` scans queues, and the dormant sibling-defer age check (`prea_look_max_age > 1`) scans `hostq->q`. (Note: `compute_pim_cas_floor_clk()`, which previously scanned `actq.q` and `pim_q.q`, was deleted in `5b85ec80` after `2c65a85` removed its only call site.)

---

## 3. Parity, Invariants & `evaluate_policies.py` Verification

| Check | Command / Scope | Observed Result |
| :--- | :--- | :--- |
| **JESD209-5C `channel` parity (`595049a`)** | `parity_gates/channel_2.15` (`all_flags_off`, `max_epoch_lend=0` vs. `AT-BLC`) | **`0` diffs**, **`IPC 9.5241 == 9.5241`**, `overflow = 0` (**PASS**) |
| **JESD209-5C `rank` parity (`595049a`)** | `parity_gates/rank_2.15` (`all_flags_off`, `max_epoch_lend=0` vs. `AT-BLC (rank)`) | **`0` diffs**, **`IPC 9.3803 == 9.3803`**, `overflow = 0` (**PASS**) |
| **JESD209-5C `canonical_709928_summary.csv` invariants** | All `102/102` rows (`PIM-Only == 709,928`, exact `Target`) | **`Addr_Overflow = 0`** everywhere; **`Useless_ACTs = 0`** and **`MaxUtil = 1.0000`** on every `BLP`-enabled E-BLC run |
| **`5b85ec80` vs. `595049a` non-QoS parity (`SPEC2006 1.25x`)** | `AT-BLC (rank)` and `BLP (lend=off)` `.stats` + 8 timeline/job CSVs | **`0` byte diffs** on timelines/jobs, **`0` scheduling/IPC/QoS diffs**; only read-only `rank_last_prea_clk` stall shift (`~0.01–0.03%`) and `+400` `win_chk_host_bytes > 3M` keys |
| **`5b85ec80` `L2682–2684` check (`lending=off`)** | `blp_qos_off` / `full_off` vs. `jedec_blp_and_coupled_lending_ablation/` | `blp_qos_off` **10/10 exact**, `full_off` **9/10 exact** (`s26 1.75x`: `39.8763 → 39.8761`, same `100%` QoS / `0.9735x`) |
| *Historical pre-JESD209-5C:* `PREA` trace accounting (`warmup_insts=0`) | `record_cmd_trace=on`, `expected_limit_insts=200000` across 8 traces | **`TRACE_PREA = 7,176 == mode(6,446) + row(4) + ref(726) = 7,176`** |
| *Historical pre-JESD209-5C:* `L3022`-only parity suite | `11` Config F runs vs. `99b7ea8`, `Config E` vs. `1ec2414`, `all_flags_off` vs. `AT-BLC (ch)` | **`13/13` checks passed (`stat_diffs=0`, `tl_diffs=0`, `jl_diffs=0`)** |

---

## 4. Pre-JESD209-5C Sub-Mechanism Ablation & Negative Result Record (Why Defaults Are `max_age=1, cool_win=0, min_dwell=0, max_pim_veto=2`)

> **Historical Context:** The numbers in §4 were collected on the **pre-JESD209-5C** timing preset (`PIM-Only = 700,102`, `1ec2414`/`99b7ea8`, prior to `b7e6fda` and `2c65a85`) and are retained here strictly to document why `Config F` freezes `max_age=1, cool_win=0, min_dwell=0, max_pim_veto=2` and omits the reverted `ActGate`/`pboost_carry` heuristics. Do **not** compare §4 raw numbers against the JESD209-5C `709,928` tables in §5.

We tested three iterative design hypotheses before freezing `Config F` defaults:

1. **Locking `allow_sw_hostq = false` for the full Host turn regresses `SPEC2006`:**
   - Setting `pref_same = !pim_idle` for both soft preference *and* `allow_sw_hostq = !(pref_same && has_pending_same_mode_host(...))` prevented mode switching whenever unready same-mode misses sat in `hostq`/`actq`. Host stalled into `65,984` uncounted `PIM_BLP` bypasses (`v2 bubble_only`), dropping `SPEC2006 2.15x` IPC from `11.1601` to `9.8621` and inflating `RowPRA` from `118` to `1,475`. Keeping `allow_sw` at `rem_host <= 4` while using `!pim_idle` only as a soft preference (`eff_pref_same`), plus blocking `PIM_BLP` during active deferral, eliminated the regression.
2. **`sibling_defer_veto` (`max_age >= 8`) and tail `ACT` cooling (`cool_win > 0`) hurt borderline `SPEC2006 1.50x` QoS:**
   - On `SPEC2006 1.50x` (`1,050,153` ticks, `100%` QoS target with very tight `0.9976x` margin under Config E):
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

   - Both `ActGate` (blocking non-PIM-rank pre-opens hurt subsequent turns and pushed `Wrst/Tgt` from `0.9997 -> 1.0005` on `SPEC2006 1.50x` and `1.0030 -> 1.0155` on `SPEC2026 1.25x`) and `pboost_carry` (cost an extra `-7.15 pp` and `-6.88 pp` QoS) regressed deadline compliance without recovering `SPEC2006 1.25x` (`1.0198`). We therefore reverted both heuristics and retained `99b7ea8` scheduling (keeping only the `L3022` `(eblc_blp || eblc_prea_look)` `epoch_host_served++` hygiene guard, which preserves `0-diff` parity across all `11/11` Config F runs).

---

## 5. Canonical JESD209-5C `709,928` Results (`5b85ec80` / `f3b3f47`, Anchored to `AT-BLC (rank)`)

All rows below share the canonical channel-scope reference **`PIM-Only = 709,928` ticks** (`Target = 887,410 / 1,064,892 / 1,242,374 / 1,526,345 / 2,129,784`) and are exported in [canonical_709928_summary.csv](../ramulator/results/eblc/canonical_709928_5b85ec80/canonical_709928_summary.csv). `Mode/J`, `Row/J`, and `Stall/J` are normalized by each policy's own `Fj = PIM_Requests / (4 x 65536)`. Reused pre-`5b85ec80` `.stats` (`adp` = `jedec_blp_and_coupled_lending_ablation/*/blp_off`, `ebl` = `eblc_blp/*_blp_only`) carry only the `~0.01–0.03%` read-only `rank_last_prea_clk` `StallCyc` shift (zero scheduling diff).

### A. `AT-BLC (rank)`-Anchored Matrix (`SPEC2006` & `SPEC2026`, `1.25x–3.00x`)

*(Sources: `new` = fresh `canonical_709928_5b85ec80/`; `ebl` = `eblc_blp/*_blp_only`; `adp` = `jedec_blp_and_coupled_lending_ablation/*/blp_off`; `dtq` = `decoupled_and_tight_qos/`. `Addr_Overflow = 0` everywhere; `Useless_ACTs = 0` and `MaxUtil = 1.0000` on every `BLP`-enabled E-BLC run.)*

```text
Suite    Tgt   Variant      Src      IPC  dIPC%   QoS%   Wrst    Fj  Mode/J   Row/J  Stall/J   Usl Ovf MaxUtil Adapt0/32/64
---------------------------------------------------------------------------------------------------------------------------
SPEC2006 1.25x AT-BLC(rk)   new   5.2572  +0.00   0.00 1.1972 34.23  6825.0   506.9 817003.9  2728   0  1.0208            -
SPEC2006 1.25x BLP(off)     adp   6.4787 +23.23   0.00 1.9800 25.49  7437.4   209.4 878215.6     0   0  1.0000            -
SPEC2006 1.25x QoS(off)     new   5.2267  -0.58  76.92 1.0078 26.38  3747.8  2019.8 595310.1 22537   0  1.0000            -
SPEC2006 1.25x BLP+QoS      new   5.2444  -0.24  65.38 1.0065 26.00  3678.7  2055.5 595810.0     0   0  1.0000            -
SPEC2006 1.25x Full(off)    new   5.2042  -1.01  73.08 1.0080 26.00  3655.2  2068.4 593665.8     0   0  1.0000            -
SPEC2006 1.25x Full(s32)    new   5.2042  -1.01  73.08 1.0080 26.00  3655.2  2068.4 593665.8     0   0  1.0000            -
SPEC2006 1.25x Full(s64)    new   5.2042  -1.01  73.08 1.0080 26.00  3655.2  2068.4 593665.8     0   0  1.0000            -
SPEC2006 1.25x Full(adp)    new   5.2042  -1.01  73.08 1.0080 26.00  3655.2  2068.4 593665.8     0   0  1.0000     7288/0/0
SPEC2006 1.25x Full(wP256)  dtq   5.2380  -0.37  92.31 1.0023 26.00  3594.0  2097.7 593349.0     0   0  1.0000            -

SPEC2006 1.5x  AT-BLC(rk)   new   6.8958  +0.00  94.12 1.0003 17.30  6835.0   500.8 815364.1 18502   0  1.0408            -
SPEC2006 1.5x  BLP(off)     adp   7.8358 +13.63   0.00 1.0326 15.56  7446.8   207.4 864725.4     0   0  1.0000            -
SPEC2006 1.5x  QoS(off)     new   6.8831  -0.18 100.00 0.9946 17.20  6788.4   523.6 809094.3 18704   0  1.0000            -
SPEC2006 1.5x  BLP+QoS      new   7.0515  +2.26  94.12 1.0010 17.00  6773.5   529.1 816063.5     0   0  1.0000            -
SPEC2006 1.5x  Full(off)    new   7.1596  +3.83 100.00 0.9989 17.00  6748.1   540.6 817872.1     0   0  1.0000            -
SPEC2006 1.5x  Full(s32)    dtq   7.1596  +3.83 100.00 0.9989 17.00  6748.1   540.6 817872.1     0   0  1.0000            -
SPEC2006 1.5x  Full(s64)    new   7.1596  +3.83 100.00 0.9989 17.00  6748.1   540.6 817872.1     0   0  1.0000            -
SPEC2006 1.5x  Full(adp)    dtq   7.1596  +3.83 100.00 0.9989 17.00  6748.1   540.6 817872.1     0   0  1.0000     5691/0/0

SPEC2006 1.75x AT-BLC(rk)   new   8.0183  +0.00 100.00 0.9082 12.05  6854.4   492.3 824834.2 22020   0  1.0096            -
SPEC2006 1.75x BLP(off)     adp   8.6795  +8.25 100.00 0.9086 11.00  7485.5   183.8 876079.1     0   0  1.0000            -
SPEC2006 1.75x QoS(off)     new   8.0889  +0.88 100.00 0.9705 12.00  7464.1   194.5 846809.6 16463   0  1.0000            -
SPEC2006 1.75x BLP+QoS      new   8.8188  +9.98 100.00 0.9692 11.07  7514.6   168.0 877631.2     0   0  1.0000            -
SPEC2006 1.75x Full(off)    new   9.0127 +12.40 100.00 0.9689 11.01  7496.1   177.7 882900.0     0   0  1.0000            -
SPEC2006 1.75x Full(s32)    dtq   9.0111 +12.38 100.00 0.9716 11.18  7534.4   159.4 884946.8     0   0  1.0000            -
SPEC2006 1.75x Full(s64)    new   9.0079 +12.34 100.00 0.9720 11.00  7485.9   184.9 878158.1     0   0  1.0000            -
SPEC2006 1.75x Full(adp)    dtq   9.0163 +12.45 100.00 0.9724 11.09  7532.0   162.6 882247.4     0   0  1.0000     4211/1/4

SPEC2006 2.15x AT-BLC(rk)   ebl   9.3803  +0.00 100.00 0.9114  8.00  7357.0   248.4 886386.2 21429   0  1.0045            -
SPEC2006 2.15x BLP(off)     adp  10.3564 +10.41 100.00 0.9121  7.57  7655.8   100.0 897850.6     0   0  1.0000            -
SPEC2006 2.15x QoS(off)     new   9.6600  +2.98 100.00 0.9696  8.00  7787.1    36.4 921129.1 19782   0  1.0000            -
SPEC2006 2.15x BLP+QoS      new  10.7181 +14.26 100.00 0.9701  7.00  7809.4    14.3 898205.7     0   0  1.0000            -
SPEC2006 2.15x Full(off)    new  10.7551 +14.66 100.00 0.9690  7.00  7811.6    11.6 912557.1     0   0  1.0000            -
SPEC2006 2.15x Full(s32)    dtq  10.6592 +13.63 100.00 0.9683  7.02  7817.8    14.0 905130.0     0   0  1.0000            -
SPEC2006 2.15x Full(s64)    new  10.6057 +13.06 100.00 0.9627  7.03  7803.5    20.2 906120.7     0   0  1.0000            -
SPEC2006 2.15x Full(adp)    dtq  10.8008 +15.14 100.00 0.9685  7.05  7792.6    22.1 907906.8     0   0  1.0000     3256/5/6

SPEC2006 3.0x  AT-BLC(rk)   ebl  10.9606  +0.00 100.00 0.9084  5.00  7733.0    49.2 947992.4 24377   0  1.0045            -
SPEC2006 3.0x  BLP(off)     adp  11.5607  +5.48 100.00 0.9097  4.39  7784.0    20.7 914465.9     0   0  1.0000            -
SPEC2006 3.0x  QoS(off)     new  10.9655  +0.04 100.00 0.9713  4.92  7774.6    22.0 970740.4 24747   0  1.0000            -
SPEC2006 3.0x  BLP+QoS      new  11.8097  +7.75 100.00 0.9678  4.21  7810.6     6.4 917427.1     0   0  1.0000            -
SPEC2006 3.0x  Full(off)    new  11.8267  +7.90 100.00 0.9681  4.19  7794.1     9.5 946637.4     0   0  1.0000            -
SPEC2006 3.0x  Full(s32)    dtq  11.7705  +7.39 100.00 0.9794  4.32  7755.7    26.6 941827.6     0   0  1.0000            -
SPEC2006 3.0x  Full(s64)    new  11.7527  +7.23 100.00 0.9782  4.25  7778.2    15.8 942750.1     0   0  1.0000            -
SPEC2006 3.0x  Full(adp)    dtq  11.8089  +7.74 100.00 0.9722  4.20  7786.4    10.2 938814.8     0   0  1.0000   2691/12/24

SPEC2026 1.25x AT-BLC(rk)   new  33.7677  +0.00   0.00 1.2052 23.40  7333.2   256.1 857097.0   920   0  1.0156            -
SPEC2026 1.25x BLP(off)     adp  36.9878  +9.54   0.00 1.3908 21.02  7444.5   207.3 908795.1     0   0  1.0000            -
SPEC2026 1.25x QoS(off)     new  31.4830  -6.77  65.71 1.0196 17.50  4334.5  1735.0 623212.0  2226   0  1.0000            -
SPEC2026 1.25x BLP+QoS      new  31.9414  -5.41  65.71 1.0199 17.50  4314.3  1742.8 625401.7     0   0  1.0000            -
SPEC2026 1.25x Full(off)    new  31.8503  -5.68  65.71 1.0195 17.50  4328.7  1738.9 631049.5     0   0  1.0000            -
SPEC2026 1.25x Full(s32)    new  31.8503  -5.68  65.71 1.0195 17.50  4328.7  1738.9 631049.5     0   0  1.0000            -
SPEC2026 1.25x Full(s64)    new  31.8503  -5.68  65.71 1.0195 17.50  4328.7  1738.9 631049.5     0   0  1.0000            -
SPEC2026 1.25x Full(adp)    new  31.8503  -5.68  65.71 1.0195 17.50  4328.7  1738.9 631049.5     0   0  1.0000     4893/0/0
SPEC2026 1.25x Full(wP256)  dtq  31.8693  -5.62  79.41 1.0044 17.07  4150.3  1825.7 619564.3     0   0  1.0000            -

SPEC2026 1.5x  AT-BLC(rk)   new  34.9699  +0.00 100.00 0.9873 11.05  7359.8   244.2 841993.1  2056   0  1.0104            -
SPEC2026 1.5x  BLP(off)     adp  37.7120  +7.84  45.00 1.0223 10.39  7506.5   176.5 906627.2     0   0  1.0000            -
SPEC2026 1.5x  QoS(off)     new  36.4998  +4.37 100.00 0.9982 11.00  7314.3   269.0 841498.5  1923   0  1.0000            -
SPEC2026 1.5x  BLP+QoS      new  37.5243  +7.30 100.00 0.9954 10.92  7394.5   232.0 872687.0     0   0  1.0000            -
SPEC2026 1.5x  Full(off)    new  37.6567  +7.68 100.00 0.9992 10.99  7274.2   288.1 893220.5     0   0  1.0000            -
SPEC2026 1.5x  Full(s32)    dtq  37.6569  +7.68 100.00 0.9992 10.98  7278.6   285.5 892448.3     0   0  1.0000            -
SPEC2026 1.5x  Full(s64)    new  37.6571  +7.68 100.00 0.9992 10.97  7277.1   286.7 892401.3     0   0  1.0000            -
SPEC2026 1.5x  Full(adp)    dtq  37.6567  +7.68 100.00 0.9992 10.99  7274.2   288.1 893220.5     0   0  1.0000     3648/0/0

SPEC2026 1.75x AT-BLC(rk)   ebl  38.7112  +0.00 100.00 0.9100  7.62  7130.2   362.9 842529.7  2220   0  1.0052            -
SPEC2026 1.75x BLP(off)     adp  39.6222  +2.35 100.00 0.9110  7.50  7391.5   237.6 884626.7     0   0  1.0000            -
SPEC2026 1.75x QoS(off)     new  38.8569  +0.38 100.00 0.9696  7.84  7302.9   277.3 858589.7  1938   0  1.0000            -
SPEC2026 1.75x BLP+QoS      new  40.0990  +3.59 100.00 0.9686  7.43  7443.8   210.1 897515.1     0   0  1.0000            -
SPEC2026 1.75x Full(off)    new  39.8761  +3.01 100.00 0.9735  7.32  7415.8   221.0 925948.5     0   0  1.0000            -
SPEC2026 1.75x Full(s32)    dtq  40.0225  +3.39 100.00 0.9714  7.36  7420.4   219.1 926416.7     0   0  1.0000            -
SPEC2026 1.75x Full(s64)    new  40.0240  +3.39 100.00 0.9714  7.32  7411.6   222.4 925898.5     0   0  1.0000            -
SPEC2026 1.75x Full(adp)    dtq  39.9424  +3.18 100.00 0.9719  7.32  7440.3   208.4 928399.7     0   0  1.0000   2699/21/10

SPEC2026 2.15x AT-BLC(rk)   ebl  39.9113  +0.00 100.00 0.9129  5.00  7384.8   239.6 894334.8  2396   0  1.0025            -
SPEC2026 2.15x BLP(off)     adp  40.6768  +1.92 100.00 0.9126  4.95  7487.2   185.1 911651.4     0   0  1.0000            -
SPEC2026 2.15x QoS(off)     new  39.8174  -0.24 100.00 0.9686  5.00  7616.4   123.2 918480.0  2334   0  1.0000            -
SPEC2026 2.15x BLP+QoS      new  40.6085  +1.75 100.00 0.9716  4.85  7615.4   121.0 922025.0     0   0  1.0000            -
SPEC2026 2.15x Full(off)    new  40.5095  +1.50 100.00 0.9676  4.82  7626.6   114.9 967042.8     0   0  1.0000            -
SPEC2026 2.15x Full(s32)    dtq  40.6181  +1.77 100.00 0.9725  4.84  7643.6   108.7 965977.4     0   0  1.0000            -
SPEC2026 2.15x Full(s64)    new  40.5808  +1.68 100.00 0.9757  4.87  7615.7   120.8 957422.0     0   0  1.0000            -
SPEC2026 2.15x Full(adp)    dtq  40.6788  +1.92 100.00 0.9712  4.84  7632.7   112.9 959640.7     0   0  1.0000   2032/86/16

SPEC2026 3.0x  AT-BLC(rk)   new  40.1064  +0.00 100.00 0.9048  3.03  7630.9   117.0 861788.4  2500   0  1.0015            -
SPEC2026 3.0x  BLP(off)     adp  40.8411  +1.83 100.00 0.9103  2.74  7710.5    80.4 862961.6     0   0  1.0000            -
SPEC2026 3.0x  QoS(off)     new  39.9144  -0.48 100.00 0.9666  3.06  7600.0   132.1 851711.6  2590   0  1.0000            -
SPEC2026 3.0x  BLP+QoS      new  40.7843  +1.69 100.00 0.9676  2.69  7715.2    76.0 862477.9     0   0  1.0000            -
SPEC2026 3.0x  Full(off)    new  40.7876  +1.70 100.00 0.9617  2.74  7705.2    75.3 896527.1     0   0  1.0000            -
SPEC2026 3.0x  Full(s32)    dtq  40.7882  +1.70 100.00 0.9743  2.71  7716.4    73.2 890908.6     0   0  1.0000            -
SPEC2026 3.0x  Full(s64)    new  40.7937  +1.71 100.00 0.9751  2.69  7709.4    77.3 897012.2     0   0  1.0000            -
SPEC2026 3.0x  Full(adp)    dtq  40.7950  +1.72 100.00 0.9783  2.75  7699.4    84.7 888068.5     0   0  1.0000  1272/130/72
```

### B. `BLP+QoS` vs. `Full (lending = off)` Delta After `2c65a85` (`5b85ec80`, `709,928`)

```text
Suite    Tgt    BQ_IPC  FL_IPC  dIPC% BQ_QoS FL_QoS BQ_Wrst FL_Wrst dMode/J%  dRow/J% dStll/J%   Veto   Ovlp
------------------------------------------------------------------------------------------------------------
SPEC2006 1.25x  5.2444  5.2042  -0.77  65.38  73.08  1.0065  1.0080    -0.64    +0.63    -0.36    261    541
SPEC2006 1.5x   7.0515  7.1596  +1.53  94.12 100.00  1.0010  0.9989    -0.37    +2.19    +0.22    798   1621
SPEC2006 1.75x  8.8188  9.0127  +2.20 100.00 100.00  0.9692  0.9689    -0.25    +5.77    +0.60   4254   8221
SPEC2006 2.15x 10.7181 10.7551  +0.35 100.00 100.00  0.9701  0.9690    +0.03   -19.00    +1.60   4360   4331
SPEC2006 3.0x  11.8097 11.8267  +0.14 100.00 100.00  0.9678  0.9681    -0.21   +48.81    +3.18   3324   2020
SPEC2026 1.25x 31.9414 31.8503  -0.29  65.71  65.71  1.0199  1.0195    +0.33    -0.22    +0.90   1704   2204
SPEC2026 1.5x  37.5243 37.6567  +0.35 100.00 100.00  0.9954  0.9992    -1.63   +24.22    +2.35  13030  17756
SPEC2026 1.75x 40.0990 39.8761  -0.56 100.00 100.00  0.9686  0.9735    -0.38    +5.15    +3.17  10754  11338
SPEC2026 2.15x 40.6085 40.5095  -0.24 100.00 100.00  0.9716  0.9676    +0.15    -5.03    +4.88   7704   4432
SPEC2026 3.0x  40.7843 40.7876  +0.01 100.00 100.00  0.9676  0.9617    -0.13    -0.92    +3.95   3251   1306
```

- Because `2c65a85` suppresses `nRAS`-wait drain and removes bubble-overlap bypass under `qos_at_risk`, `Full(off)` tracks `BLP+QoS(off)` tightly on `1.25x` (`-0.77%` / `-0.29%` IPC), while still lifting `SPEC2006 1.5x` from `94.12%` → **`100.00%` QoS** (`+1.53%` IPC) and `SPEC2006 1.75x` by **`+2.20%` IPC** at `100.00%` QoS.

### C. Decoupled-`base_N` Lending (`Full`: `off` vs. `s32` vs. `s64` vs. `adp`) & `1.25x` Tight-QoS

```text
Suite    Tgt   Off_IPC s32_IPC   d32% s64_IPC   d64% adp_IPC  dadp%      QoS(o/32/64/a)             Wrst(o/32/64/a)   Adp0/32/64     QL(32/64/a)
------------------------------------------------------------------------------------------------------------------------------------------------
SPEC2006 1.25x  5.2042  5.2042  +0.00  5.2042  +0.00  5.2042  +0.00         73/73/73/73     1.008/1.008/1.008/1.008     7288/0/0           0/0/0
SPEC2006 1.5x   7.1596  7.1596  +0.00  7.1596  +0.00  7.1596  +0.00     100/100/100/100     0.999/0.999/0.999/0.999     5691/0/0           0/0/0
SPEC2006 1.75x  9.0127  9.0111  -0.02  9.0079  -0.05  9.0163  +0.04     100/100/100/100     0.969/0.972/0.972/0.972     4211/1/4      240/455/81
SPEC2006 2.15x 10.7551 10.6592  -0.89 10.6057  -1.39 10.8008  +0.42     100/100/100/100     0.969/0.968/0.963/0.969     3256/5/6     351/486/250
SPEC2006 3.0x  11.8267 11.7705  -0.48 11.7527  -0.63 11.8089  -0.15     100/100/100/100     0.968/0.979/0.978/0.972   2691/12/24   1773/1570/718
SPEC2026 1.25x 31.8503 31.8503  +0.00 31.8503  +0.00 31.8503  +0.00         66/66/66/66     1.020/1.020/1.020/1.020     4893/0/0           0/0/0
SPEC2026 1.5x  37.6567 37.6569  +0.00 37.6571  +0.00 37.6567  +0.00     100/100/100/100     0.999/0.999/0.999/0.999     3648/0/0          8/16/0
SPEC2026 1.75x 39.8761 40.0225  +0.37 40.0240  +0.37 39.9424  +0.17     100/100/100/100     0.974/0.971/0.971/0.972   2699/21/10     243/297/204
SPEC2026 2.15x 40.5095 40.6181  +0.27 40.5808  +0.18 40.6788  +0.42     100/100/100/100     0.968/0.973/0.976/0.971   2032/86/16    868/1235/460
SPEC2026 3.0x  40.7876 40.7882  +0.00 40.7937  +0.01 40.7950  +0.02     100/100/100/100     0.962/0.974/0.975/0.978  1272/130/72  1112/2072/2404
```

- **`1.25x` Tight-QoS (`P128` cold vs. `P256` warm from `decoupled_and_tight_qos/`):**
  - `SPEC2006 1.25x`: `P128` cold `IPC=5.2042, QoS=73.08%, Wrst=1.0080` → `P256` warm `IPC=5.2380 (+0.65%), QoS=92.31%, Wrst=1.0023`.
  - `SPEC2026 1.25x`: `P128` cold `IPC=31.8503, QoS=65.71%, Wrst=1.0195` → `P256` warm `IPC=31.8693 (+0.06%), QoS=79.41%, Wrst=1.0044`.
- *(Note: Under default `max_age = 1`, `sibling_defer_veto` is inactive, so only the `Host->PIM` open-hit veto path fires and `PREA_Vetoes == PREA_Delayed_Cycles` 1:1. `PREA_Overlap_Reqs` excludes baseline `!qos_at_risk` BLP bypasses and counts overlapped DRAM commands (`PRE`/`ACT`/`RD`) rather than unique requests.)*
