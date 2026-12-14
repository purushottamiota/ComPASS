# ComPASS Host Workload Mixes (`Task W2-11`)

Nine 16-core host workload mixes (`LOW-1..3`, `MED-1..3`, `HI-1..3`) constructed from the alone-run trace classifications in [`../trace_classification_spec2026.csv`](../trace_classification_spec2026.csv) and [`../trace_classification_spec2006.csv`](../trace_classification_spec2006.csv).

Each `.cfg` file uses strict `key = value` two-token entries (`mix_id`, `intensity`, `suite_scope`, `base_cfg`, `core_0`..`core_15`) and can be launched directly via:
```bash
python3 experiment/run_experiment.py --mix LOW-1 --policy AT_BLC --log
python3 experiment/run_experiment.py --mix ALL --policy BASELINE
```

## Measured Host-Only (`BASELINE`, `pim = false`) Baseline Profile (`LPDDR5-PIM.cfg`)

| Mix ID | Intensity | Suite Scope | Unique Traces | Host IPC | Alone-Run BW (GB/s) | Queue Util (%) | Avg Q Len (/512) | DRAM Cycles |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `LOW-1` | Low | `spec2026` | 16 / 16 | `50.4209` | `9.826` | `2.43%` | `12.45` | `907,187` |
| `LOW-2` | Low | `spec2026` | 16 / 16 | `54.0601` | `8.965` | `2.02%` | `10.32` | `787,663` |
| `LOW-3` | Low | `mixed` | 16 / 16 | `44.5122` | `13.691` | `3.90%` | `19.99` | `1,019,006` |
| `MED-1` | Medium | `spec2026` | 16 / 16 | `42.9458` | `28.660` | `16.02%` | `82.04` | `2,879,167` |
| `MED-2` | Medium | `mixed` | 9 / 16 | `19.2887` | `31.269` | `30.75%` | `157.45` | `5,117,997` |
| `MED-3` | Medium | `mixed` | 16 / 16 | `21.0648` | `30.896` | `34.02%` | `174.19` | `6,826,763` |
| `HI-1` | High | `spec2026` | 11 / 16 | `17.5106` | `41.872` | `60.45%` | `309.49` | `17,042,815` |
| `HI-2` | High | `mixed` | 13 / 16 | `3.4846` | `41.502` | `62.03%` | `317.60` | `20,058,735` |
| `HI-3` | High | `spec2006` | 10 / 16 | `5.4475` | `36.232` | `42.26%` | `216.39` | `8,675,814` |

> **Note on `GRAPH-1` (PrIM BFS baseline):** Deferred / left undefined (`Pending professor/TA approval` per Week 2 task `W2-11`).
