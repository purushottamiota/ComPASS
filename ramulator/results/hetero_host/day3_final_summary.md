# Track B (`hetero-host`) — Day 3 EOD Final Summary & Figures Package

**Status:** **Day 1–Day 3 Complete (`13/13` Schedule Tasks Done | `171/171` Runs Verified | `INV-1..INV-8` PASS | `0` Cross-Audit Discrepancies)**  
**Headline Policy:** `E-BLC` 3-mechanism cold-start no-lending (`warm_off`, `gb02`, `P <= 256`, `eblc_lending=off`) vs. `AT-BLC (0.90T)` and `AT-BLC (0.98T)` on LPDDR5-6400 (`4ch x 2R x 16B`, `8 GiB`, `2.40 GHz` CPU) across deterministic seeds `{0, 1, 2}`.

---

## 1. Headline Findings Ready for Manuscript Integration

1. **Full Heterogeneous Host Throughput (`H1`):**
   - E-BLC beats both `AT-BLC (0.90T)` and `AT-BLC (0.98T)` on 3-seed mean `WS_tot` across **`11/11` conditions** (`5` mixes × `2` targets + `S26_8H_8L + dyn_pim`), while cutting `Mode_PREA` by **`36.3%–44.1%`** with **`0` `Useless_ACTs`**.
   - Run-level exact Wilcoxon (`n = 30`, `Holm m = 44`): `WS_tot` (`+0.387`, `d_z = +1.07`, `Holm p = 8.20e-8` vs `0.90T`; `+0.293`, `d_z = +0.92`, `Holm p = 4.00e-6` vs `0.98T`) and `agg_ipc` (`+1.244`, `Holm p = 8.20e-8` vs `0.90T`; `+0.867`, `Holm p = 2.63e-5` vs `0.98T`).
2. **L-Core Anti-Starvation & Row-Buffer Locality (`H2`):**
   - Worst-core slowdown vs 16-core standalone (`WstCore`) improves across all regimes (`-3.76 pp`, `Holm p = 1.45e-6` vs `0.90T`; `-4.88 pp`, `Holm p = 1.56e-7` vs `0.98T`), reaching `-7.3 pp` to `-8.4 pp` at `2.15x` (`47.2%–48.4%` vs `51.9%–57.6%`).
   - Low-intensity core speedup (`WS_L`) improves significantly vs both baselines (`Holm p = 1.86e-6` vs `0.90T`; `Holm p = 0.0481` vs `0.98T`) with zero starvation even under `S26_12H_4L` (`WS_tot` rises `+53.2%` from `2.39` to `3.67` at `1.50x`).
   - On opposing locality (`S26_8H_hi_8L_lo`), E-BLC preserves H-core row-buffer hit rate (`+6.35 pp` vs `0.90T`, `+6.75 pp` vs `0.98T`, `d_z = +2.91` / `+3.37`, `6/6` runs win).
3. **Cross-Product Stress & Micron Y4BM Energy/EDP (`H6` + `B3.1`):**
   - Under joint `S26_8H_8L + dyn_pim` (`{0.5x, 1.0x, 1.5x} x {1.50x, 2.15x}` GEMV), E-BLC achieves **`100.00%` PIM Job QoS** across all `3/3` seeds (`Wrst/T <= 0.9881x` vs `98.6%` on `0.90T` and `95.1%` on `0.98T`), `WS_tot = 9.72 +/- 0.21`, `-39.8%` `Mode_PREA`, and `0` `Useless_ACTs`.
   - Across all `11/11` Track B conditions, E-BLC reduces `E/burst` (`-0.45%` to `-3.31%` vs `0.90T`) and `EDP_host` (`-2.43%` to `-40.09%`), achieving a global 3-seed geometric-mean **`-9.42%` `EDP_host`** (`80.1%` IPC / `19.9%` E/B) vs `0.90T` (`-7.62%`, `71.9%` / `28.1%` vs `0.98T`), and **`-4.29%` `EDP_host`** (`48.7%` IPC / `51.3%` E/B) on `H6`.

---

## 2. Deliverable Artifact Index

| Deliverable | File Path (relative to `ComPASS/`) | Verification |
|---|---|---|
| `B3.1` 171-Run Invariant Audit | `ramulator/results/hetero_host/b31_invariant_pass_log.md` (+ `b31_invariant_audit.csv`) | `171/171` PASS (`INV-1..INV-8`, `CFG-LOCK`) |
| `B3.1` Energy & Sensitivity Report | `ramulator/results/hetero_host/b31_energy_edp_report.md` (+ `frozen_3seed/trackB_energy_edp_3seed.csv`) | Exact Y4BM `k_PREA={1,4,16}`, `tRFCab={210,280}` |
| `B3.2` Frozen 4-CSV Bundle | `ramulator/results/hetero_host/frozen_3seed/{standalone_trace_profile,trackB_per_core_metrics,trackB_run_summary,trackB_energy_edp}.csv` | `42 / 1,584 / 99 / 99` rows, `FROZEN_MANIFEST.json` |
| `B3.2` Day 3 Midday Handoff Check | `ramulator/results/hetero_host/frozen_3seed/b32_handoff_check.md` | `a33_full_h1_h6_stats.py` clean ingestion |
| `B3.3` Publication Vector Figures | `ramulator/results/hetero_host/frozen_3seed/figures/fig{A_host_hetero,A2_locality_qos,B_dyn_pim,C_size_cross,D_energy_edp}_3seed.{pdf,png}` | TrueType (`pdf.fonttype=42`), visually inspected |
| `B3.4` Joint `H1–H6` & Track B LaTeX | `ramulator/results/hetero_merged/{h1_h6_full_stats.csv,h1_h6_latex_tables.tex,h1_h6_full_report.md}` + `frozen_3seed/trackB_latex_tables.tex` | `44` Wilcoxon + `4` McNemar + `2` Track B tables |
| `B3.4` Signed-Off Cross-Audit | `ramulator/results/hetero_host/day3_cross_audit_checklist.md` | `0` discrepancies across Track A & Track B |
