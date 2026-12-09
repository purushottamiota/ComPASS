# Trace Memory-Intensity Classification (`spec2006`)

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
| `core2_milc` | **High** | 6/6 | 10.737 | 20.97% | 11.17 | 2.18% | 47.60 | 30.91 | 1.101 | 90.9% |
| `core1_lbm` | **High** | 6/6 | 9.448 | 18.45% | 15.18 | 2.97% | 45.21 | 26.26 | 1.020 | 81.6% |
| `core9_zeusmp` | **High** | 6/6 | 9.361 | 18.28% | 12.05 | 2.35% | 50.57 | 25.29 | 0.904 | 84.1% |
| `core0_mcf` | **High** | 6/6 | 9.164 | 17.90% | 19.75 | 3.86% | 54.60 | 50.19 | 0.820 | 50.3% |
| `core7_omnetpp` | **High** | 6/6 | 7.655 | 14.95% | 11.17 | 2.18% | 30.67 | 30.47 | 1.218 | 60.9% |
| `core6_libquantum` | **High** | 5/6 | 9.052 | 17.68% | 6.83 | 1.33% | 25.00 | 25.00 | 1.768 | 98.1% |
| `core4_soplex` | **Medium** | 4/6 | 6.392 | 12.48% | 8.90 | 1.74% | 33.04 | 23.77 | 0.945 | 70.4% |
| `core3_leslie3d` | **Medium** | 4/6 | 6.311 | 12.33% | 7.69 | 1.50% | 25.00 | 16.89 | 1.232 | 76.8% |
| `core11_cactusadm` | **Medium** | 4/6 | 2.662 | 5.20% | 20.11 | 3.93% | 16.64 | 13.10 | 0.781 | 52.1% |
| `core15_xalancbmk` | **Medium** | 3/6 | 5.407 | 10.56% | 6.75 | 1.32% | 18.35 | 17.98 | 1.438 | 68.7% |
| `core5_gemsfdtd` | **Medium** | 3/6 | 2.249 | 4.39% | 3.13 | 0.61% | 8.80 | 8.80 | 1.247 | 50.0% |
| `core12_hmmer` | **Low** | 0/6 | 1.742 | 3.40% | 1.74 | 0.34% | 3.02 | 3.02 | 2.813 | 89.8% |
| `core8_bzip2` | **Low** | 0/6 | 1.320 | 2.58% | 1.45 | 0.28% | 2.12 | 2.12 | 3.036 | 73.0% |
| `core10_gromacs` | **Low** | 0/6 | 0.859 | 1.68% | 0.96 | 0.19% | 1.70 | 1.70 | 2.465 | 57.6% |
| `core14_h264ref` | **Low** | 0/6 | 0.517 | 1.01% | 0.53 | 0.10% | 0.79 | 0.79 | 3.206 | 66.1% |
| `core13_sjeng` | **Low** | 0/6 | 0.339 | 0.66% | 0.40 | 0.08% | 0.47 | 0.47 | 3.514 | 52.5% |

## Tier Breakdown
- **High (6):** `core2_milc`, `core1_lbm`, `core9_zeusmp`, `core0_mcf`, `core7_omnetpp`, `core6_libquantum`
- **Medium (5):** `core4_soplex`, `core3_leslie3d`, `core11_cactusadm`, `core15_xalancbmk`, `core5_gemsfdtd`
- **Low (5):** `core12_hmmer`, `core8_bzip2`, `core10_gromacs`, `core14_h264ref`, `core13_sjeng`
