#include "Processor.h"
#include "Config.h"
#include "Controller.h"
#include "SpeedyController.h"
#include "Memory.h"
#include "DRAM.h"
#include "Statistics.h"
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <stdlib.h>
#include <functional>
#include <map>
#include <memory>

/* Standards */
#include "Gem5Wrapper.h"
#include "DDR3.h"
#include "DDR4.h"
#include "DSARP.h"
#include "GDDR5.h"
#include "LPDDR3.h"
#include "LPDDR4.h"
#include "LPDDR5.h"
#include "WideIO.h"
#include "WideIO2.h"
#include "HBM.h"
#include "SALP.h"
#include "ALDRAM.h"
#include "TLDRAM.h"
#include "STTMRAM.h"
#include "PCM.h"

using namespace std;
using namespace ramulator;

static long parse_cli_long(const std::string& s, const char* label) {
    if (s.empty() || std::isspace(static_cast<unsigned char>(s[0])) || s[0] == '+') {
        fprintf(stderr, "Error: Invalid integer '%s' for %s (empty, leading space, or '+').\n", s.c_str(), label);
        exit(1);
    }
    size_t pos = 0;
    long val = 0;
    try {
        val = std::stol(s, &pos, 10);
    } catch (...) {
        fprintf(stderr, "Error: Invalid integer '%s' for %s.\n", s.c_str(), label);
        exit(1);
    }
    if (pos != s.size()) {
        fprintf(stderr, "Error: Trailing garbage in integer '%s' for %s.\n", s.c_str(), label);
        exit(1);
    }
    return val;
}

bool ramulator::warmup_complete = false;

template<typename T>
void run_dramtrace(const Config& configs, Memory<T, Controller>& memory, const char* tracename) {

    /* initialize DRAM trace */
    Trace trace(tracename);

    /* run simulation */
    bool stall = false, end = false;
    int reads = 0, writes = 0, clks = 0;
    long addr = 0;
    Request::Type type = Request::Type::READ;
    map<int, int> latencies;
    auto read_complete = [&latencies](Request& r){latencies[r.depart - r.arrive]++;};

    Request req(addr, type, read_complete);

    while (!end || memory.pending_requests()){
        if (!end && !stall){
            end = !trace.get_dramtrace_request(addr, type);
        }

        if (!end){
            req.addr = addr;
            req.type = type;
            stall = !memory.send(req);
            if (!stall){
                if (type == Request::Type::READ) reads++;
                else if (type == Request::Type::WRITE) writes++;
            }
        }
        else {
            memory.set_high_writeq_watermark(0.0f); // make sure that all write requests in the
                                                    // write queue are drained
        }

        memory.tick();
        clks ++;
        Stats::curTick++; // memory clock, global, for Statistics
    }
    // This a workaround for statistics set only initially lost in the end
    memory.finish();
    Stats::statlist.printall();

}

template <typename T>
void run_cputrace(const Config& configs, Memory<T, Controller>& memory, const std::vector<const char *>& files)
{
    int cpu_tick = configs.get_cpu_tick();
    int mem_tick = configs.get_mem_tick();
    auto send = bind(&Memory<T, Controller>::send, &memory, placeholders::_1);
    Processor proc(configs, files, send, memory);

    ScalarStat pim_win_cpu_cycles;
    ScalarStat pim_win_dram_cycles;
    ScalarStat pim_win_total_insts;
    ScalarStat pim_steady_win_cpu_cycles;
    ScalarStat pim_steady_win_dram_cycles;
    ScalarStat pim_steady_win_insts;
    ScalarStat iso_tgt_cpu_cycles;
    ScalarStat iso_tgt_dram_cycles;
    ScalarStat iso_tgt_total_insts;
    ScalarStat all_cores_active_dram_cycles;
    ScalarStat capped_host_instructions;
    pim_win_cpu_cycles.name("pim_win_cpu_cycles").desc("CPU cycles elapsed at PIM completion").precision(0);
    pim_win_dram_cycles.name("pim_win_dram_cycles").desc("DRAM cycles elapsed at PIM completion").precision(0);
    pim_win_total_insts.name("pim_win_total_insts").desc("Aggregate CPU instructions retired at PIM completion").precision(0);
    pim_steady_win_cpu_cycles.name("pim_steady_win_cpu_cycles").desc("Active steady-state PIM (jobs >= 1) CPU cycles").precision(0);
    pim_steady_win_dram_cycles.name("pim_steady_win_dram_cycles").desc("Active steady-state PIM (jobs >= 1) DRAM cycles").precision(0);
    pim_steady_win_insts.name("pim_steady_win_insts").desc("Active steady-state PIM (jobs >= 1) capped host instructions").precision(0);
    iso_tgt_cpu_cycles.name("iso_tgt_cpu_cycles").desc("CPU cycles elapsed at iso-target cycle").precision(0);
    iso_tgt_dram_cycles.name("iso_tgt_dram_cycles").desc("DRAM cycles elapsed at iso-target cycle").precision(0);
    iso_tgt_total_insts.name("iso_tgt_total_insts").desc("Aggregate CPU instructions retired at iso-target cycle").precision(0);
    all_cores_active_dram_cycles.name("all_cores_active_dram_cycles").desc("Last post-warmup DRAM cycle where all cores remained below expected_limit_insts").precision(0);
    capped_host_instructions.name("capped_host_instructions").desc("Total host instructions capped at expected_limit_insts per core").precision(0);
    std::vector<std::unique_ptr<ScalarStat>> pim_win_insts_core;
    std::vector<std::unique_ptr<ScalarStat>> iso_tgt_insts_core;
    for (unsigned int c = 0; c < proc.cores.size(); c++) {
        std::unique_ptr<ScalarStat> pws(new ScalarStat());
        pws->name("pim_win_insts_core_" + std::to_string(c)).desc("Core instructions at PIM completion").precision(0);
        pim_win_insts_core.push_back(std::move(pws));
        std::unique_ptr<ScalarStat> its(new ScalarStat());
        its->name("iso_tgt_insts_core_" + std::to_string(c)).desc("Core instructions at iso-target cycle").precision(0);
        iso_tgt_insts_core.push_back(std::move(its));
    }
    const int WIN_JOBS = 16;
    std::vector<std::unique_ptr<ScalarStat>> win_job_start_dcyc;
    std::vector<std::unique_ptr<ScalarStat>> win_job_end_dcyc;
    std::vector<std::unique_ptr<ScalarStat>> win_job_insts;
    std::vector<std::unique_ptr<ScalarStat>> win_job_cpu_cycles;
    for (int j = 0; j < WIN_JOBS; j++) {
        std::unique_ptr<ScalarStat> js(new ScalarStat());
        js->name("win_job_start_dcyc_" + std::to_string(j)).desc("Start DRAM cycle of PIM job").precision(0);
        win_job_start_dcyc.push_back(std::move(js));
        std::unique_ptr<ScalarStat> je(new ScalarStat());
        je->name("win_job_end_dcyc_" + std::to_string(j)).desc("End DRAM cycle of PIM job").precision(0);
        win_job_end_dcyc.push_back(std::move(je));
        std::unique_ptr<ScalarStat> ji(new ScalarStat());
        ji->name("win_job_insts_" + std::to_string(j)).desc("Host instructions retired during PIM job").precision(0);
        win_job_insts.push_back(std::move(ji));
        std::unique_ptr<ScalarStat> jc(new ScalarStat());
        jc->name("win_job_cpu_cycles_" + std::to_string(j)).desc("CPU cycles elapsed during PIM job").precision(0);
        win_job_cpu_cycles.push_back(std::move(jc));
    }
    std::vector<std::unique_ptr<ScalarStat>> win_chk_insts;
    std::vector<std::unique_ptr<ScalarStat>> win_chk_cpu_cycles;
    for (long t = 50000; t <= 8000000; t += 50000) {
        std::unique_ptr<ScalarStat> wis(new ScalarStat());
        wis->name("win_chk_insts_" + std::to_string(t)).desc("Aggregate instructions at DRAM checkpoint").precision(0);
        win_chk_insts.push_back(std::move(wis));
        std::unique_ptr<ScalarStat> wcs(new ScalarStat());
        wcs->name("win_chk_cpu_cycles_" + std::to_string(t)).desc("CPU cycles at DRAM checkpoint").precision(0);
        win_chk_cpu_cycles.push_back(std::move(wcs));
    }

    long warmup_insts = configs.get_warmup_insts();
    bool is_warming_up = (warmup_insts != 0);

    for(long i = 0; is_warming_up; i++){
        proc.tick();
        Stats::curTick++;
        if (i % cpu_tick == (cpu_tick - 1))
            for (int j = 0; j < mem_tick; j++)
                memory.tick();

        is_warming_up = false;
        for(int c = 0; c < proc.cores.size(); c++){
            if(proc.cores[c]->get_insts() < warmup_insts)
                is_warming_up = true;
        }

        if (is_warming_up && proc.has_reached_limit()) {
            printf("WARNING: The end of the input trace file was reached during warmup. "
                    "Consider changing warmup_insts in the config file. \n");
            break;
        }

    }

    warmup_complete = true;
    printf("Warmup complete! Resetting stats...\n");
    Stats::reset_stats();
    proc.reset_stats();
    assert(proc.get_insts() == 0);

    printf("Starting the simulation...\n");

    int tick_mult = cpu_tick * mem_tick;
    bool pim_only = configs.is_pim_only();
    bool pim_active = !pim_only && memory.is_pim_enabled();
    long target_time_T = memory.pim_target_time();
    bool pim_win_captured = false;
    bool iso_tgt_captured = false;
    long host_splice_epoch = -1;
    long host_splice_job = 0;
    bool host_splice_done = false;
    std::vector<std::string> host_splice_paths;
    if (configs["host_splice_epoch"] != "") {
        host_splice_epoch = parse_cli_long(configs["host_splice_epoch"], "host_splice_epoch");
        if (host_splice_epoch < 0) {
            fprintf(stderr, "Error: Invalid host_splice_epoch %ld (must be >= 0).\n", host_splice_epoch);
            exit(1);
        }
    }
    if (configs["host_splice_job"] != "") {
        host_splice_job = parse_cli_long(configs["host_splice_job"], "host_splice_job");
        if (host_splice_job < 0) {
            fprintf(stderr, "Error: Invalid host_splice_job %ld (must be >= 0).\n", host_splice_job);
            exit(1);
        }
    }
    if (configs["host_splice_traces"] != "") {
        std::string s = configs["host_splice_traces"];
        size_t pos = 0;
        while (pos <= s.size()) {
            size_t comma = s.find(',', pos);
            std::string item = (comma == std::string::npos) ? s.substr(pos) : s.substr(pos, comma - pos);
            if (item.empty()) {
                fprintf(stderr, "Error: Empty trace entry in host_splice_traces '%s'.\n", s.c_str());
                exit(1);
            }
            host_splice_paths.push_back(item);
            if (comma == std::string::npos) break;
            pos = comma + 1;
        }
    }
    long last_chk_dcyc = 0;
    long prev_capped_insts = 0;
    long prev_cpu_cyc = 0;
    bool in_job_win = false;
    long job_win_id = 0;
    long job_win_start_dcyc = 0;
    long job_win_insts = 0;
    long job_win_ccyc = 0;
    long steady_win_insts_acc = 0;
    long steady_win_ccyc_acc = 0;
    long steady_win_dcyc_acc = 0;
    for (long i = 0; ; i++) {
        bool exited = false;
        if (((i % tick_mult) % mem_tick) == 0) { // When the CPU is ticked cpu_tick times,
                                                 // the memory controller should be ticked mem_tick times
            proc.tick();
            Stats::curTick++; // processor clock, global, for Statistics

            if (pim_only) {
                if (memory.pim_all_done()) {
                    exited = true;
                }
            } else if (configs.calc_weighted_speedup()) {
                if (proc.has_reached_limit()) {
                    exited = true;
                }
            } else {
                if (configs.is_early_exit()) {
                    if (proc.finished())
                    exited = true;
                } else {
                if (proc.finished() && (memory.pending_requests() == 0))
                    exited = true;
                }
            }
        }

        if (((i % tick_mult) % cpu_tick) == 0) // TODO_hasan: Better if the processor ticks the memory controller
            memory.tick();

        if (pim_active && host_splice_epoch > 0 && !host_splice_done && !host_splice_paths.empty()) {
            long ep = memory.active_pim_job_epoch(host_splice_job);
            if (ep >= host_splice_epoch) {
                proc.splice_traces(host_splice_paths);
                host_splice_done = true;
                printf("[HOST-SPLICE] dram_cycle=%ld job=%ld epoch=%ld traces=%zu\n",
                       memory.dram_cycles(), host_splice_job, ep, host_splice_paths.size());
            }
        }

        auto sum_capped_insts = [&]() -> long {
            long total = 0;
            for (unsigned int c = 0; c < proc.cores.size(); c++) {
                long ci = proc.cores[c]->get_insts();
                long lim = proc.cores[c]->expected_limit_insts;
                total += (lim > 0 && ci > lim) ? lim : ci;
            }
            return total;
        };
        auto capped_core_insts = [&](unsigned int c) -> long {
            long ci = proc.cores[c]->get_insts();
            long lim = proc.cores[c]->expected_limit_insts;
            return (lim > 0 && ci > lim) ? lim : ci;
        };

        long dcyc = memory.dram_cycles();
        long cur_insts = sum_capped_insts();
        long cur_ccyc = (long)proc.cpu_cycles.value();
        long d_insts = cur_insts - prev_capped_insts;
        long d_ccyc = cur_ccyc - prev_cpu_cyc;
        prev_capped_insts = cur_insts;
        prev_cpu_cyc = cur_ccyc;

        bool all_below_limit = true;
        for (unsigned int c = 0; c < proc.cores.size(); c++) {
            long lim = proc.cores[c]->expected_limit_insts;
            if (lim > 0 && proc.cores[c]->get_insts() >= lim) {
                all_below_limit = false;
                break;
            }
        }
        if (all_below_limit) {
            all_cores_active_dram_cycles = dcyc;
        }
        capped_host_instructions = cur_insts;

        if (pim_active) {
            bool active_now = memory.pim_any_active_job();
            long min_done = memory.min_pim_jobs_done();
            if (in_job_win) {
                job_win_insts += d_insts;
                job_win_ccyc += d_ccyc;
                if (min_done > job_win_id || !active_now) {
                    if (job_win_id >= 0 && job_win_id < WIN_JOBS) {
                        *(win_job_start_dcyc[job_win_id]) = job_win_start_dcyc;
                        *(win_job_end_dcyc[job_win_id]) = dcyc;
                        *(win_job_insts[job_win_id]) = job_win_insts;
                        *(win_job_cpu_cycles[job_win_id]) = job_win_ccyc;
                    }
                    if (job_win_id >= 1) {
                        steady_win_insts_acc += job_win_insts;
                        steady_win_ccyc_acc += job_win_ccyc;
                        steady_win_dcyc_acc += (dcyc - job_win_start_dcyc);
                        pim_steady_win_insts = steady_win_insts_acc;
                        pim_steady_win_cpu_cycles = steady_win_ccyc_acc;
                        pim_steady_win_dram_cycles = steady_win_dcyc_acc;
                    }
                    in_job_win = false;
                }
            }
            if (!in_job_win && active_now) {
                in_job_win = true;
                job_win_id = min_done;
                job_win_start_dcyc = dcyc;
                job_win_insts = 0;
                job_win_ccyc = 0;
            }
        }

        if (pim_active && !pim_win_captured && memory.pim_all_done()) {
            pim_win_captured = true;
            pim_win_cpu_cycles = proc.cpu_cycles.value();
            pim_win_dram_cycles = dcyc;
            pim_win_total_insts = cur_insts;
            for (unsigned int c = 0; c < proc.cores.size(); c++) {
                *(pim_win_insts_core[c]) = capped_core_insts(c);
            }
        }
        if (target_time_T > 0 && !iso_tgt_captured && dcyc >= target_time_T) {
            iso_tgt_captured = true;
            iso_tgt_cpu_cycles = proc.cpu_cycles.value();
            iso_tgt_dram_cycles = dcyc;
            iso_tgt_total_insts = cur_insts;
            for (unsigned int c = 0; c < proc.cores.size(); c++) {
                *(iso_tgt_insts_core[c]) = capped_core_insts(c);
            }
        }
        if (dcyc > last_chk_dcyc && dcyc <= 8000000 && (dcyc % 50000) == 0) {
            last_chk_dcyc = dcyc;
            size_t idx = (size_t)(dcyc / 50000) - 1;
            if (idx < win_chk_insts.size()) {
                *(win_chk_insts[idx]) = cur_insts;
                *(win_chk_cpu_cycles[idx]) = cur_ccyc;
            }
        }

        if (exited) {
            break;
        }
    }
    if (pim_active && !pim_win_captured) {
        pim_win_captured = true;
        pim_win_cpu_cycles = proc.cpu_cycles.value();
        pim_win_dram_cycles = memory.dram_cycles();
        long total = 0;
        for (unsigned int c = 0; c < proc.cores.size(); c++) {
            long ci = proc.cores[c]->get_insts();
            long lim = proc.cores[c]->expected_limit_insts;
            long cap_ci = (lim > 0 && ci > lim) ? lim : ci;
            *(pim_win_insts_core[c]) = cap_ci;
            total += cap_ci;
        }
        pim_win_total_insts = total;
    }
    // This a workaround for statistics set only initially lost in the end
    memory.finish();
    Stats::statlist.printall();
}

template<typename T>
void start_run(const Config& configs, T* spec, const vector<const char*>& files) {
  // initiate controller and memory
  int C = configs.get_channels(), R = configs.get_ranks();
  // Check and Set channel, rank number
  spec->set_channel_number(C);
  spec->set_rank_number(R);
  std::vector<Controller<T>*> ctrls;
  for (int c = 0 ; c < C ; c++) {
    DRAM<T>* channel = new DRAM<T>(spec, T::Level::Channel);
    channel->id = c;
    channel->regStats("");
    Controller<T>* ctrl = new Controller<T>(configs, channel);
    ctrls.push_back(ctrl);
  }
  Memory<T, Controller> memory(configs, ctrls);

  assert(files.size() != 0);
  if (configs["trace_type"] == "CPU") {
    run_cputrace(configs, memory, files);
  } else if (configs["trace_type"] == "DRAM") {
    run_dramtrace(configs, memory, files[0]);
  }
}

int main(int argc, const char *argv[])
{
    if (argc < 2) {
        printf("Usage: %s <configs-file> --mode=cpu,dram [--stats <filename>] <trace-filename1> <trace-filename2>\n"
            "Example: %s ramulator-configs.cfg --mode=cpu cpu.trace cpu.trace\n", argv[0], argv[0]);
        return 0;
    }

    Config configs(argv[1]);

    const std::string& standard = configs["standard"];
    assert(standard != "" || "DRAM standard should be specified.");

    const char *trace_type = strstr(argv[2], "=");
    trace_type++;
    if (strcmp(trace_type, "cpu") == 0) {
      configs.add("trace_type", "CPU");
    } else if (strcmp(trace_type, "dram") == 0) {
      configs.add("trace_type", "DRAM");
    } else {
      printf("invalid trace type: %s\n", trace_type);
      assert(false);
    }

    int trace_start = 3;
    string stats_out;
    if (trace_start + 1 < argc && strcmp(argv[trace_start], "--stats") == 0) {
      Stats::statlist.output(argv[trace_start+1]);
      stats_out = argv[trace_start+1];
      trace_start += 2;
    } else {
      Stats::statlist.output(standard+".stats");
      stats_out = standard + string(".stats");
    }

    // Optional overrides and mapping before trace paths.
    bool has_mapping = false;
    while (trace_start + 1 < argc && strncmp(argv[trace_start], "--", 2) == 0) {
      const char* flag = argv[trace_start];
      const char* val = argv[trace_start + 1];
      if (strcmp(flag, "--mapping") == 0) {
        configs.set("mapping", val);
        has_mapping = true;
      } else if (strcmp(flag, "--n-limit") == 0) {
        configs.set("n_limit", val);
      } else if (strcmp(flag, "--p-limit") == 0) {
        configs.set("p_limit", val);
      } else if (strcmp(flag, "--n-min") == 0) {
        configs.set("n_min", val);
      } else if (strcmp(flag, "--n-max") == 0) {
        configs.set("n_max", val);
      } else if (strcmp(flag, "--blc-step") == 0) {
        configs.set("blc_step", val);
      } else if (strcmp(flag, "--blc-lambda") == 0) {
        configs.set("blc_lambda", val);
      } else if (strcmp(flag, "--blc-target-margin") == 0) {
        configs.set("blc_target_margin", val);
      } else if (strcmp(flag, "--pim-readq-cap") == 0) {
        configs.set("pim_readq_cap", val);
      } else if (strcmp(flag, "--target-time") == 0) {
        configs.set("pim_target_time", val);
      } else if (strcmp(flag, "--cpu-tick") == 0) {
        configs.set("cpu_tick", val);
      } else if (strcmp(flag, "--mem-tick") == 0) {
        configs.set("mem_tick", val);
      } else if (strcmp(flag, "--pim-scope") == 0) {
        configs.set("pim_scope", val);
      } else if (strcmp(flag, "--random-seed") == 0) {
        configs.set("random_seed", val);
      } else if (strcmp(flag, "--eblc-lending") == 0) {
        configs.set("eblc_lending", val);
      } else if (strcmp(flag, "--eblc-adaptive-lending") == 0) {
        configs.set("eblc_adaptive_lending", val);
      } else if (strcmp(flag, "--eblc-decouple-base-n") == 0) {
        configs.set("eblc_decouple_base_n", val);
      } else if (strcmp(flag, "--eblc-blp") == 0) {
        configs.set("eblc_blp", val);
      } else if (strcmp(flag, "--eblc-qos") == 0) {
        configs.set("eblc_qos", val);
      } else if (strcmp(flag, "--eblc-qos-warm-start") == 0) {
        configs.set("eblc_qos_warm_start", val);
      } else if (strcmp(flag, "--eblc-qos-max-p-mult") == 0) {
        configs.set("eblc_qos_max_p_mult", val);
      } else if (strcmp(flag, "--eblc-prea-look") == 0) {
        configs.set("eblc_prea_look", val);
      } else if (strcmp(flag, "--pim-work") == 0) {
        configs.set("pim_work", val);
      } else if (strcmp(flag, "--pim-job-seq") == 0) {
        configs.set("pim_job_seq", val);
      } else if (strcmp(flag, "--pim-job-order-seed") == 0) {
        configs.set("pim_job_order_seed", val);
      } else if (strcmp(flag, "--pim-job-repeat-mode") == 0) {
        configs.set("pim_job_repeat_mode", val);
      } else if (strcmp(flag, "--pim-kernel") == 0) {
        configs.set("pim_kernel", val);
      } else if (strcmp(flag, "--pim-hetero-log") == 0) {
        configs.set("pim_hetero_log", val);
      } else if (strcmp(flag, "--results-dir") == 0) {
        configs.set("results_dir", val);
      } else if (strcmp(flag, "--host-splice-epoch") == 0) {
        configs.set("host_splice_epoch", val);
      } else if (strcmp(flag, "--host-splice-job") == 0) {
        configs.set("host_splice_job", val);
      } else if (strcmp(flag, "--host-splice-traces") == 0) {
        configs.set("host_splice_traces", val);
      } else {
        fprintf(stderr, "Unknown CLI option: %s\n", flag);
        return -1;
      }
      trace_start += 2;
    }
    if (trace_start >= argc) {
      fprintf(stderr, "Error: No trace files specified.\n");
      return -1;
    }
    if (!has_mapping) {
      configs.add("mapping", "defaultmapping");
    }

    std::vector<const char*> files(&argv[trace_start], &argv[argc]);
    configs.set_core_num(argc - trace_start);

    if (standard == "DDR3") {
      DDR3* ddr3 = new DDR3(configs["org"], configs["speed"]);
      start_run(configs, ddr3, files);
    } else if (standard == "DDR4") {
      DDR4* ddr4 = new DDR4(configs["org"], configs["speed"]);
      start_run(configs, ddr4, files);
    } else if (standard == "SALP-MASA") {
      SALP* salp8 = new SALP(configs["org"], configs["speed"], "SALP-MASA", configs.get_subarrays());
      start_run(configs, salp8, files);
    } else if (standard == "LPDDR3") {
      LPDDR3* lpddr3 = new LPDDR3(configs["org"], configs["speed"]);
      start_run(configs, lpddr3, files);
    } else if (standard == "LPDDR4") {
      // total cap: 2GB, 1/2 of others
      LPDDR4* lpddr4 = new LPDDR4(configs["org"], configs["speed"]);
      start_run(configs, lpddr4, files);
    } else if (standard == "LPDDR5") {
      LPDDR5* lpddr5 = new LPDDR5(configs["org"], configs["speed"]);
      start_run(configs, lpddr5, files);
    } else if (standard == "GDDR5") {
      GDDR5* gddr5 = new GDDR5(configs["org"], configs["speed"]);
      start_run(configs, gddr5, files);
    } else if (standard == "HBM") {
      HBM* hbm = new HBM(configs["org"], configs["speed"]);
      start_run(configs, hbm, files);
    } else if (standard == "WideIO") {
      // total cap: 1GB, 1/4 of others
      WideIO* wio = new WideIO(configs["org"], configs["speed"]);
      start_run(configs, wio, files);
    } else if (standard == "WideIO2") {
      // total cap: 2GB, 1/2 of others
      WideIO2* wio2 = new WideIO2(configs["org"], configs["speed"], configs.get_channels());
      wio2->channel_width *= 2;
      start_run(configs, wio2, files);
    } else if (standard == "STTMRAM") {
      STTMRAM* sttmram = new STTMRAM(configs["org"], configs["speed"]);
      start_run(configs, sttmram, files);
    } else if (standard == "PCM") {
      PCM* pcm = new PCM(configs["org"], configs["speed"]);
      start_run(configs, pcm, files);
    }
    // Various refresh mechanisms
      else if (standard == "DSARP") {
      DSARP* dsddr3_dsarp = new DSARP(configs["org"], configs["speed"], DSARP::Type::DSARP, configs.get_subarrays());
      start_run(configs, dsddr3_dsarp, files);
    } else if (standard == "ALDRAM") {
      ALDRAM* aldram = new ALDRAM(configs["org"], configs["speed"]);
      start_run(configs, aldram, files);
    } else if (standard == "TLDRAM") {
      TLDRAM* tldram = new TLDRAM(configs["org"], configs["speed"], configs.get_subarrays());
      start_run(configs, tldram, files);
    }

    printf("Simulation done. Statistics written to %s\n", stats_out.c_str());

    return 0;
}
