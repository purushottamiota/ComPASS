# Section 4.3 (`eblc_prea_look`, Config F) — Step 1 Verification & Step 2 `PREA` Root-Cause Audit

**Baseline commit verified:** `ef74348` (`main == origin/main`)  
**Scope:** Rebuilt `ramulator` at `ef74348`, verified baseline parity and live `SPEC CPU2026` execution (`E-BLC Full`), audited all `PREA` / stall / `Wasted_ACT` paths in [`ramulator/src/Controller.h`](../ramulator/src/Controller.h) and [`ramulator/src/LPDDR5.cpp`](../ramulator/src/LPDDR5.cpp), and profiled exact `Mode_PREA` / `PIM_Row_PREA` / `PREA_Stall_Cycles` causes using an isolated read-only diagnostic build (`diag_ramulator`, zero behavioral perturbation verified against unmodified runs).

---

## 1. Step 1: Clean Rebuild, Parity, and Live `SPEC CPU2026` Verification

### 1.1 Parity & Reference Checks (`ef74348`)

- **Clean WSL rebuild (`make clean && make -j4`):** Exited with code `0`; `ramulator/cputraces/spec2026_traces/spec2026_traces/*.trace` (`26` traces) and `ramulator/cputraces/16core_traces/*.trace` (`16` traces) intact; `eblc_prea_look` in `Controller.h:362, 1433` confirmed as an unimplemented `false`/`off` placeholder.
- **`PIM-Only` reference (`idle_host.trace`):** `700,102` ticks (`dram_cycles = 700,103`), `PIM-ACT = 4,096` (`1,024/ch`), `Mode_PREA = 0`, `PIM_Row_PREA = 3,892` (`973/ch`), `Ref_PREA = 200` (`50/ch`), `PREA_Stall_Cycles = 339,052` (`84,763/ch`, ~`48.4%` of `PIM-Only` execution).
- **Backward-compatibility parity gates (`[PARITY-PASS]`):**
  - `SPEC2006 2.15x` `E-BLC (all_flags_off)` vs. `AT-BLC (ch)`: exact match (`IPC = 10.227524`, `dram_cyc = 13,437,209`, 0 diffs in all 16 core cycles, DRAM commands, and 4-ch `N_timeline` CSVs).
  - `SPEC2006 2.15x` `E-BLC (lending=on, max_epoch_lend=0)` vs. `AT-BLC (ch)`: exact match.
  - `SPEC2026 2.15x Mix 0` `E-BLC (all_flags_off)` vs. `AT-BLC (ch)`: exact match (`IPC = 36.956230`, `dram_cyc = 10,553,938`, 0 diffs).
  - `SPEC2006 2.15x` `E-BLC (BLP)` (`IPC = 10.9340`, `ModePRA = 53,546`, `Uslss = 0`) and `E-BLC (Full)` (`2.15x / 1.50x / 1.25x`) match the committed `blp_verification_report.md` and `qos_verification_report.md` (`step5`) numbers.

### 1.2 Verified `SPEC CPU2006` & Live `SPEC CPU2026` Metrics (`2.40 GHz / 3:4`)

*(Note: `Step 5` previously omitted live `SPEC2026` execution due to missing traces locally; the rows below supply the first live `SPEC2026` verification for `E-BLC Full = lending+blp+qos` across all four target multipliers `2.15x`, `1.75x`, `1.50x`, `1.25x`, averaged over `Mix 0 + Mix 1`, with `addr_overflow_requests = 0` on every run.)*

| Suite & Config | Target (ticks) | Host IPC (`Slowdown`) | `WstCore` | `ModePRA` | `RowPRA` | `RefPRA` | `StallCyc` | `ACT/HLine` | `WstACT/Sw` | `UslssACT` | `BLP / P_BLP` | `BlkL / BlkB` | `MeanT (H/P)` | `QoS %` (`Wrst/Tgt`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`SPEC2006` Host-Only** | — | `16.7262` (`0.00%`) | `0.00%` | `0` | `0` | `4,344` | `0` | `0.928` | `0.00` | `14,984` | `0 / 0` | `0 / 0` | — | — |
| `SPEC2006` `AT-BLC (ch)` `2.15x` | `1,505,219` | `10.2275` (`38.85%`) | `53.25%` | `86,190` | `837` | `6,527` | `7,492,381` | `0.965` | `0.47` | `10,377` | `0 / 0` | `0 / 0` | `39.9 / 64.0` | `100.0%` (`0.9180x`) |
| `SPEC2006` `AT-BLC (rank)` `2.15x` | `1,505,219` | `10.0761` (`39.76%`) | `52.79%` | `57,646` | `2,226` | `8,599` | `5,816,877` | `0.945` | `0.33` | `11,050` | `0 / 0` | `0 / 0` | `38.5 / 64.0` | `100.0%` (`0.9127x`) |
| `SPEC2006` `E-BLC (BLP)` `2.15x` | `1,505,219` | `10.9340` (`34.63%`) | `50.46%` | `53,546` | `705` | `7,740` | `5,218,012` | `0.946` | `0.37` | `0` | `221,687 / 2,112` | `0 / 0` | `35.6 / 64.0` | `100.0%` (`0.9101x`) |
| `SPEC2006` `E-BLC (Full)` `2.15x` | `1,505,219` | `11.1601` (`33.28%`) | `47.07%` | `54,685` | `118` | `7,602` | `5,252,604` | `0.954` | `0.52` | `0` | `259,127 / 384` | `15,262 / 64,950` | `42.7 / 64.0` | `100.0%` (`0.9673x`) |
| `SPEC2006` `E-BLC (Full)` `1.50x` | `1,050,153` | `7.8145` (`53.28%`) | `66.50%` | `109,070` | `5,394` | `11,716` | `11,188,075` | `0.932` | `0.04` | `0` | `273,175 / 12,992` | `24,962 / 7,141,164` | `15.8 / 64.1` | `100.0%` (`0.9967x`) |
| `SPEC2006` `E-BLC (Full)` `1.25x` | `875,128` | `5.5987` (`66.53%`) | `76.43%` | `136,462` | `37,237` | `17,192` | `16,478,621` | `0.934` | `0.05` | `0` | `17,288 / 22,912` | `23,204 / 48,640,840` | `15.4 / 86.2` | **`0.0%`** (`1.0616x`) |
| **`SPEC2026` Host-Only** | — | `45.5088` (`0.00%`) | `0.00%` | `0.0` | `0.0` | `2,572.0` | `0.0` | `0.133` | `0.00` | `1,766.5` | `0 / 0` | `0 / 0` | — | — |
| `SPEC2026` `AT-BLC (ch)` `2.15x` | `1,505,219` | `39.7954` (`12.54%`) | `54.89%` | `56,872.5` | `356.5` | `4,104.5` | `4,932,963.5` | `0.237` | `1.55` | `2,002.0` | `0 / 0` | `0 / 0` | `43.2 / 64.0` | `100.0%` (`0.9206x`) |
| `SPEC2026` `E-BLC (Full)` `2.15x` | `1,505,219` | **`40.8575`** (**`10.20%`**) | `50.07%` | `35,141.0` | `562.5` | `4,899.0` | `3,491,845.0` | `0.200` | **`1.61`** | `0.0` | `114,846 / 1,920` | `10,064.5 / 20,846.5` | `48.3 / 64.0` | `100.0%` (`0.9688x`) |
| `SPEC2026` `E-BLC (Full)` `1.75x` | `1,225,178` | **`40.1259`** (**`11.89%`**) | `59.66%` | `49,584.0` | `1,304.0` | `5,960.5` | `5,090,432.5` | `0.219` | **`1.50`** | `0.0` | `152,558.5 / 3,168` | `15,808.5 / 68,038` | `30.5 / 64.0` | `100.0%` (`0.9741x`) |
| `SPEC2026` `E-BLC (Full)` `1.50x` | `1,050,153` | **`38.0486`** (**`16.55%`**) | `68.25%` | `74,897.0` | `1,903.0` | `7,549.5` | `7,823,433.0` | `0.252` | **`1.42`** | `0.0` | `240,197 / 5,408` | `33,058.5 / 216,093.5` | `16.7 / 64.0` | `100.0%` (`0.9883x`) |
| `SPEC2026` `E-BLC (Full)` `1.25x` | `875,128` | `33.4195` (`26.92%`) | `80.34%` | `111,219.0` | `17,986.0` | `11,957.5` | `12,596,667.0` | `0.290` | **`1.32`** | `0.0` | `12,386.5 / 12,704` | `47,468 / 23,451,526.5` | `15.1 / 78.0` | **`0.0%`** (`1.0612x`) |

Key Step 1 takeaways:
1. Live `SPEC2026` confirms `E-BLC (Full)` strongly outperforms `AT-BLC (ch)` across all feasible targets (`-2.34 pp` slowdown at `2.15x`, `-4.20 pp` vs. published `16.09%` at `1.75x`, `-4.71 pp` vs. `21.26%` at `1.50x`) with `100.0%` QoS and `0` `UselessACT`.
2. Both `SPEC2006 1.25x` (`1.0616x`) and `SPEC2026 1.25x` (`1.0612x`) fail deadline by only **`~6.1%`** (`~53K` ticks/job), while spending **`12.6M–16.5M` cycles** (`ModePRA = 111K–136K`, `RowPRA = 18K–37K`) on `PREA` turnaround stalls.
3. In high-locality `SPEC2026` (`93.5%` baseline row-hit rate, `ACT/HLine = 0.133`), `WstACT/Sw` remains **`1.32–1.61` extra host ACTs per Mode PREA**.

---

## 2. Step 2: Code & Quantitative Audit of `PREA` and Stalls

### 2.1 Code Path Inventory (`Controller.h` & `LPDDR5.cpp`)

1. **`PREA` issuance paths (`Controller.h`):**
   - **Auto-refresh `PREA` (`refresh_prea_count`):** `otherq` head calls `LPDDR5::prereq[Rank][REF]`, issuing `Command::PREA` if any bank is `Opened` (`Controller.h:2069-2078, 2566-2568`, `LPDDR5.cpp:117-123`).
   - **Host <-> PIM Mode Switch `PREA` (`prea_count`):** `get_mode_aware_cmd()` calls `needs_mode_switch_prea(*it)` (`rank_in_pim_mode[rank_id] != r.is_pim_req()`, `Controller.h:531-538, 620-627`). When `rank_has_open_bank(rank_id)` is true and `!rank_has_actq(rank_id)`, it schedules rank-level `PREA` (`LPDDR5.cpp:192-196`), resetting `rank_active_pim_row[rank_id] = -1` (`Controller.h:2830-2845`). BLP bypasses never issue `PREA` (`assert(!(is_blp_bypass_cmd && cmd == PREA))` at `Controller.h:2449`).
   - **PIM Row Boundary `PREA` (`pim_row_prea_count`):** `needs_pim_row_switch_prea(*it)` fires when `r.is_pim_req()`, `rank_in_pim_mode[rank_id]` is true, and `row_id != rank_active_pim_row[rank_id] && rank_has_open_bank(rank_id)` (`Controller.h:540-549`). Because `PIMRequestGenerator` sweeps 16 banks x 64 cols (`1,024` bursts) on `Rank 0` then `Rank 1` with `next_row++` per macro (`Controller.h:268-290`), every adjacent macro touches a *different* bank and a *different* row, closing the prior bank via rank-wide `PREA`.
2. **DRAM turnaround penalties (`LPDDR5.h:195`, `LPDDR5.cpp:270-278`, `Controller.h:57, 63`):**
   - `RD -> PREA = nRTP (24)` cycles; `WR -> PREA = nCWL + nBL + nWR (30 + 8 + 60 = 98)` cycles; `ACT -> PREA = nRAS (134)` cycles.
   - `PREA -> ACT = nRPab (64)` cycles (`get_prea_turnaround_ticks<LPDDR5>`), plus `get_pim_rcd_ticks<LPDDR5> = nRCD + 4 = 62` cycles before a PIM `RD`.
3. **Host turn preference blind spot (`Controller.h:2391-2413`):**
   - `pref_same = (!pim_idle && rem_host <= 4)` sets `prefer_same_mode = false` for the bulk of every Host turn (`rem_host > 4`). Whenever the Host-mode rank is momentarily unready (`tCCD`/`tBL`/`tRCD`/`tRPpb`), `find_best_req()` (`Controller.h:747-757`) immediately chooses `best_switch` (`Mode_PREA` on the PIM-mode rank) rather than preferring or briefly waiting on same-mode Host work.
   - At `rem_host <= 4`, `allow_sw_hostq` only blocks a switch if `has_pending_same_mode_host(hostq)` is true; when `hostq` lacks a same-mode entry, Host can still fire a late `Mode_PREA` right before yielding to `tb_pim_turn`.

### 2.2 Quantitative Cause Breakdown (`diag_ramulator`, Unmodified Behavior)

Re-running all key regimes with `diag_ramulator` produced **identical** `dram_cycles`, `prea_count`, `pim_row_prea_count`, and `prea_stall_cycles` vs. unmodified `ef74348`:

| Metric / Cause Breakdown (4-ch sum) | `s06_blp_215` | `s06_full_215` | `s06_full_150` | `s06_full_125` | `s26_full_215_m0` | `s26_full_215_m1` | `s26_full_125_m0` | `s26_full_125_m1` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Mode_PREA` (`Host` / `PIM`)** | `53,546` (`26,477 / 27,069`) | `54,685` (`27,111 / 27,574`) | `109,070` (`53,868 / 55,202`) | `136,462` (`67,418 / 69,044`) | `40,696` (`20,092 / 20,604`) | `29,586` (`14,560 / 15,026`) | `137,156` (`67,905 / 69,251`) | `85,282` (`42,094 / 43,188`) |
| **Host `Mode_PREA` hitting `next_pim_rank`** | `24,766` (**`93.5%`**) | `25,402` (**`93.7%`**) | `50,158` (**`93.1%`**) | `61,071` (**`90.6%`**) | `18,829` (**`93.7%`**) | `13,591` (**`93.3%`**) | `62,425` (**`91.9%`**) | `38,648` (**`91.8%`**) |
| **Host `Mode_PREA` while other (Host) rank has reqs** | `25,552` (**`96.5%`**) | `26,832` (**`99.0%`**) | `50,952` (**`94.6%`**) | `63,130` (**`93.6%`**) | `18,403` (**`91.6%`**) | `10,761` (**`73.9%`**) | `60,981` (**`89.8%`**) | `33,557` (**`79.7%`**) |
| **Host `Mode_PREA` while other rank has ROW HITS** | `22,098` (**`83.5%`**) | `23,943` (**`88.3%`**) | `37,291` (**`69.2%`**) | `39,146` (**`58.1%`**) | `17,343` (**`86.3%`**) | `10,177` (**`69.9%`**) | `51,142` (**`75.3%`**) | `28,247` (**`67.1%`**) |
| **Host `Mode_PREA` at `rem_host <= 8` (`<= 4`)** | `419` (`90`) | `56` (`16`) | `11,574` (`3,117`) | `31,619` (`8,506`) | `62` (`17`) | `33` (`10`) | `12,015` (`905`) | `4,501` (`605`) |
| **Ping-pong: Host dwell `<= 8` (`<= 4`) bursts** | `2,512` (`1,004`) | `382` (`138`) | `23,185` (`7,732`) | **`40,476`** (`16,116`) | `1,393` (`656`) | `3,097` (`1,985`) | **`40,980`** (`26,917`) | `22,658` (`15,036`) |
| **Host banks wiped by `Host->PIM PREA` (`/sw`)** | `215,397` (`7.96`) | `247,567` (`8.98`) | `267,662` (`4.85`) | `290,412` (`4.21`) | `89,955` (`4.37`) | `47,934` (`3.19`) | `185,438` (`2.68`) | `101,611` (`2.35`) |
| **Queued host hits wiped by `Host->PIM PREA` (`/sw`)** | `29,430` (`1.09`) | `34,065` (`1.24`) | `44,300` (`0.80`) | `36,915` (`0.53`) | **`172,299` (`8.36`)** | **`66,440` (`4.42`)** | **`523,416` (`7.56`)** | **`249,338` (`5.77`)** |
| **`PIM_Row_PREA` (`within_turn` / `cross_turn`)** | `705` (`15 / 690`) | `118` (`3 / 115`) | `5,394` (`206 / 5,188`) | **`37,237`** (`25,501 / 11,736`) | `179` (`4 / 175`) | `946` (`7 / 939`) | **`21,455`** (`16,095 / 5,360`) | **`14,517`** (`8,738 / 5,779`) |
| **`PIM_Row_PREA` cross-bank / same-bank** | `705 / 0` | `118 / 0` | `5,394 / 0` | **`37,237 / 0`** | `179 / 0` | `946 / 0` | **`21,455 / 0`** | **`14,517 / 0`** |
| **Stalls: `pre_pim` (`Host->PIM` wait)** | `1,767,238` (`33.9%`) | `1,848,811` (`35.2%`) | `3,517,903` (`31.4%`) | `5,026,485` (`30.5%`) | `1,214,675` (`30.7%`) | `851,911` (`28.2%`) | `4,747,921` (`30.9%`) | `2,884,078` (`29.4%`) |
| **Stalls: `post_mode` (`nRPab` after `ModePREA`)** | `3,155,097` (`60.5%`) | `3,194,736` (`60.8%`) | `6,572,591` (`58.7%`) | `8,287,949` (`50.3%`) | `2,431,578` (`61.4%`) | `1,797,548` (`59.4%`) | `8,311,580` (`54.0%`) | `5,205,278` (`53.1%`) |
| **Stalls: `pre_host` / `post_row`** | `251,938` / `43,739` | `201,688` / `7,369` | `762,814` / `334,767` | `818,707` / **`2,345,480`** | `301,257` / `11,015` | `316,802` / `58,904` | `970,563` / **`1,351,474`** | `808,184` / **`914,256`** |

### 2.3 Exact Root Causes Established by Measurement

1. **Primary `Mode_PREA` Driver — Host Switches `next_pim_rank` Almost Every Turn (`91–94%`):**
   - `Host->PIM` and `PIM->Host` `Mode_PREA`s split ~`49.4% / 50.6%` (`27,111 + 27,574` in `s06_full_215`).
   - `90.6%–93.7%` of all Host `Mode_PREA`s target `next_pim_rank`, even though **`93.6%–99.0%` (`SPEC2006`) and `73.9%–91.6%` (`SPEC2026`)** occur while the **other rank (already in Host mode) has pending Host requests**, and **`58.1%–88.3%`** occur while that other Host-mode rank has **queued open-row hits** temporarily unready on that exact cycle (`Controller.h:2392`).
2. **Symmetric Collateral Damage — Wiped Host Row-Hits and `nRAS = 134` `pre_pim` Stalls:**
   - Every unnecessary `PIM -> Host` `Mode_PREA` is immediately followed by a `Host -> PIM` `Mode_PREA` at the next PIM turn, wiping **`4.21–8.98` open host banks/switch (`SPEC2006`)** and **`5.77–8.36` queued host row hits/switch (`SPEC2026`)** — directly causing `SPEC2026`'s `WstACT/Sw = 1.32–1.61`.
   - Moreover, `pre_pim` stalls (waiting for newly activated host `tRAS = 134` / `tWR = 98` on `next_pim_rank` before `PREA`) account for **`28.2%–35.2%` of ALL `PREA` stall cycles** (`1.85M–5.03M` cycles), while `post_mode` (`nRPab = 64`) accounts for **`50.3%–61.4%`**. Combining `pre_pim + post_mode` accounts for **`81%–96%` of all turnaround stalls**.
3. **Sub-Amortized Ping-Pong at Tight Deadlines (`1.50x` / `1.25x`, `N_limit = 16`):**
   - At `1.25x`, **`40,476` of `69,044` (`58.6%`, `SPEC2006`)** and **`40,980` of `69,251` (`59.2%`, `SPEC2026 Mix 0`)** `Host -> PIM` switches follow a Host dwell of `<= 8` bursts (`<= 4` cache lines) on that rank (`16,116` and `26,917` with `<= 4` bursts!).
4. **`PIM_Row_PREA` Explosion Under `P = 128` (`1.25x`):**
   - `100.0%` of `PIM_Row_PREA`s across all 8 runs (`same_bank = 0`) occur at **cross-bank macro boundaries** (`Bank b0 -> Bank b1`), jumping from `118` (`P = 64` at `2.15x`) to **`37,237`** (`25,501` within-turn at `P = 128`, `1.25x` `SPEC2006`) and **`21,455` + `14,517`** (`SPEC2026 1.25x`), adding `2.35M` `post_row` cycles in `SPEC2006 1.25x`. Because `PIMAct / ideal_macros = 1.00x` (`110,593` vs. `110,592`) and `ModePRA_pim + RowPRA + RefPRA_pim ≈ PIMAct`, each 64-col PIM macro triggers one `PREA` under ComPASS's single-PIM-row-per-rank constraint — making `Host Mode_PREA` suppression + overlap critical.
5. **Over-Aggressive `eblc_qos` BLP Suppression During Turnaround Stalls:**
   - At `1.25x`, `qos_at_risk` blocks **`48.64M` (`SPEC2006`) and `46.90M` (`SPEC2026 Mix0+1`)** safe Host-BLP cycles on the **non-PIM rank**, even during `PREA + PIM-ACT` bubbles (`64 + 62` cycles) when the PIM rank cannot issue `RD` onto the DQ bus.

---

## 3. Concrete Hardware-Simple `eblc_prea_look` (`Config F`) Design Directions (Step 3 Next)

Grounded in these measurements and Week 2 `W2-23` (*pending-work bitmap, update/clear rules, state bits per rank, scan cost, critical-path argument*):

1. **Per-Rank Pending-Work & Lookahead Bitmap (Low Hardware State: 4 bits/rank):**
   - Track per rank `r ∈ {0, 1}`: `host_req_bmp[r]`, `host_hit_bmp[r]` (maintained from `readq`/`writeq`/`actq`), `pim_next_rank` (`1`-bit lookahead from `pim_q` head or `pim_gen.macro_buffer[macro_head]`), and short `pim_rank_protect` / `host_age_expired` state.
2. **Same-Mode Rank Preference + Anti-Ping-Pong Guard (`Host` Turn):**
   - Set `prefer_same_mode = true` whenever `!pim_idle`, and if the Host-mode rank (`rank_in_pim_mode[r] == false`) has pending work (`host_req_bmp[r]`), defer `Mode_PREA` onto `pim_next_rank` (with an explicit anti-starvation age/fullness escape so `pim_next_rank` host requests never deadlock).
   - Guard `rem_host <= min_dwell` (e.g., `8` bursts) from initiating new `Mode_PREA` switches onto `pim_next_rank` when the Host-mode rank is empty, preventing sub-amortized `<= 8`-burst ping-pongs (`40K+` at `1.25x`).
3. **Hit-Preserving Pre-Switch Guard (`rem_host <= K_cool`):**
   - Near turn end when `pim_next_rank` is currently in Host mode, prefer draining already-open Host row hits on `pim_next_rank` while blocking fresh `ACT`s on `pim_next_rank` in the tail window so `tb_pim_turn` does not inherit an active `nRAS = 134` `pre_pim` stall trap and `8.36` wiped hits (`SPEC2026`).
4. **Bubble-Aware Host BLP Overlap (`tb_pim_turn` + `qos_at_risk`):**
   - Instead of unconditionally blocking all non-`PREA` Host BLP on the idle rank (`BlkB = 48.6M` cycles), allow safe Host `PRE`/`ACT`/`RD` on the non-PIM rank during `PREA` / `PIM-ACT` turnaround bubbles (`bank_pim_cas_ready` / `prea_stall` guarantees DQ bus is free), recovering Host IPC at `1.50x`/`1.25x` with zero PIM `RD` delay.
