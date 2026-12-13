# Trace Memory-Intensity Classification (`spec2026`)

## Methodology (Alone-Run Host-Only Profiling)
- **Simulator & Config:** Ramulator (`LPDDR5-PIM.cfg`, `pim = false`, `scheduling_policy = FR-FCFS`, 1 core per run, `warmup_insts = 200000`, `expected_limit_insts = 2000000`).
- **Alone-Run Bandwidth (`GB/s`):** `(sum_ch(read_transaction_bytes + write_transaction_bytes) / dram_cycles) * f_mem_GHz` (peak = `51.2 GB/s` across 4 LPDDR5-6400 channels).
- **Queue Utilization (`%`):** `in_queue_req_num_avg / 512 * 100` (`readq.max=64 + writeq.max=64 = 128` entries/channel across 4 channels = `512` slots).
- **MPKI (64B LLC Misses / 1K Insts):** `((read_requests + write_requests) / host_line_bursts) / (instructions / 1000)` for L3-filtered traces (`cache = no`, `host_line_bursts = 2`).

## Classification Rules
Each dimension is scored as **Low (0)**, **Medium (1)**, or **High (2)**, summed into `intensity_score` (`0..6`):

| Metric | Low (`0`) | Medium (`1`) | High (`2`) |
| :--- | :---: | :---: | :---: |
| **Alone-Run Bandwidth (GB/s)** | `< 2.00` | `2.00 – 7.49` | `>= 7.50` |
| **Queue Utilization (%)** | `< 0.50%` | `0.50% – 1.99%` | `>= 2.00%` |
| **Total MPKI (64B R+W)** | `< 5.00` | `5.00 – 19.99` | `>= 20.00` |

- **Overall Class:** `Low` (`score <= 1`), `Medium` (`2 <= score <= 4`), `High` (`score >= 5`).

## Per-Trace Results

| Trace | Class | Score | Alone BW (GB/s) | BW Util | Avg Q Len | Queue Util | Total MPKI | Read MPKI | IPC | Row Hit Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `736.ocio_r` | **High** | 6/6 | 32.251 | 62.99% | 102.03 | 19.93% | 275.58 | 188.36 | 0.571 | 95.8% |
| `782.lbm_r` | **High** | 6/6 | 29.312 | 57.25% | 92.37 | 18.04% | 251.89 | 167.87 | 0.568 | 95.3% |
| `722.palm_r` | **High** | 6/6 | 21.723 | 42.43% | 57.06 | 11.14% | 105.46 | 84.40 | 1.006 | 93.8% |
| `767.nest_r` | **Medium** | 3/6 | 4.405 | 8.60% | 3.34 | 0.65% | 7.59 | 7.59 | 2.833 | 97.6% |
| `735.gem5_r` | **Low** | 1/6 | 2.798 | 5.47% | 2.40 | 0.47% | 4.92 | 4.92 | 2.776 | 95.9% |
| `734.vpr_r` | **Low** | 0/6 | 1.674 | 3.27% | 1.54 | 0.30% | 2.77 | 2.77 | 2.952 | 94.0% |
| `727.cppcheck_r` | **Low** | 0/6 | 1.376 | 2.69% | 1.58 | 0.31% | 2.29 | 2.29 | 2.939 | 89.8% |
| `710.omnetpp_r` | **Low** | 0/6 | 1.129 | 2.20% | 0.96 | 0.19% | 1.80 | 1.80 | 3.067 | 91.7% |
| `753.ns3_r` | **Low** | 0/6 | 0.998 | 1.95% | 0.85 | 0.17% | 1.54 | 1.54 | 3.174 | 88.2% |
| `714.cpython_r` | **Low** | 0/6 | 0.947 | 1.85% | 0.95 | 0.18% | 1.62 | 1.62 | 2.853 | 77.4% |
| `766.femflow_r` | **Low** | 0/6 | 0.947 | 1.85% | 0.90 | 0.18% | 1.40 | 1.40 | 3.306 | 94.4% |
| `723.llvm_r` | **Low** | 0/6 | 0.675 | 1.32% | 0.64 | 0.13% | 0.98 | 0.98 | 3.356 | 82.4% |
| `731.astcenc_r` | **Low** | 0/6 | 0.663 | 1.30% | 0.75 | 0.15% | 0.90 | 0.90 | 3.597 | 91.3% |
| `748.flightdm_r` | **Low** | 0/6 | 0.649 | 1.27% | 0.66 | 0.13% | 0.89 | 0.89 | 3.551 | 91.7% |
| `777.zstd_r` | **Low** | 0/6 | 0.380 | 0.74% | 0.36 | 0.07% | 0.54 | 0.54 | 3.454 | 90.3% |
| `737.gmsh_r` | **Low** | 0/6 | 0.343 | 0.67% | 0.29 | 0.06% | 0.45 | 0.45 | 3.757 | 94.0% |
| `772.marian_r` | **Low** | 0/6 | 0.262 | 0.51% | 0.27 | 0.05% | 0.34 | 0.34 | 3.720 | 82.7% |
| `709.cactus_r` | **Low** | 0/6 | 0.183 | 0.36% | 0.18 | 0.03% | 0.24 | 0.24 | 3.731 | 80.8% |
| `708.sqlite_r` | **Low** | 0/6 | 0.168 | 0.33% | 0.18 | 0.03% | 0.21 | 0.21 | 3.979 | 95.6% |
| `707.ntest_r` | **Low** | 0/6 | 0.142 | 0.28% | 0.14 | 0.03% | 0.18 | 0.18 | 3.750 | 75.8% |
| `721.gcc_r` | **Low** | 0/6 | 0.100 | 0.20% | 0.13 | 0.03% | 0.12 | 0.12 | 3.945 | 84.9% |
| `729.abc_r` | **Low** | 0/6 | 0.067 | 0.13% | 0.08 | 0.02% | 0.08 | 0.08 | 3.913 | 59.8% |
| `749.fotonik3d_r` | **Low** | 0/6 | 0.012 | 0.02% | 0.01 | 0.00% | 0.01 | 0.01 | 3.976 | 50.0% |
| `765.roms_r` | **Low** | 0/6 | 0.003 | 0.01% | 0.00 | 0.00% | 0.00 | 0.00 | 3.994 | 50.0% |
| `750.sealcrypto_r` | **Low** | 0/6 | 0.001 | 0.00% | 0.00 | 0.00% | 0.00 | 0.00 | 3.998 | 50.0% |
| `706.stockfish_r` | **Low** | 0/6 | 0.000 | 0.00% | 0.00 | 0.00% | 0.00 | 0.00 | 4.000 | 0.0% |

## Tier Breakdown
- **High (3):** `736.ocio_r`, `782.lbm_r`, `722.palm_r`
- **Medium (1):** `767.nest_r`
- **Low (22):** `735.gem5_r`, `734.vpr_r`, `727.cppcheck_r`, `710.omnetpp_r`, `753.ns3_r`, `714.cpython_r`, `766.femflow_r`, `723.llvm_r`, `731.astcenc_r`, `748.flightdm_r`, `777.zstd_r`, `737.gmsh_r`, `772.marian_r`, `709.cactus_r`, `708.sqlite_r`, `707.ntest_r`, `721.gcc_r`, `729.abc_r`, `749.fotonik3d_r`, `765.roms_r`, `750.sealcrypto_r`, `706.stockfish_r`
