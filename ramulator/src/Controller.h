#ifndef __CONTROLLER_H
#define __CONTROLLER_H

#include <algorithm>
#include <array>
#include <cassert>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <list>
#include <memory>
#include <random>
#include <sstream>
#include <string>
#include <vector>

#include "Config.h"
#include "DRAM.h"
#include "Refresh.h"
#include "Request.h"
#include "Scheduler.h"
#include "Statistics.h"

#include "ALDRAM.h"
#include "LPDDR3.h"
#include "LPDDR5.h"
#include "SALP.h"
#include "TLDRAM.h"
#include "WideIO.h"
#include "WideIO2.h"

using namespace std;

namespace ramulator
{

    extern bool warmup_complete;

    template <typename D>
    inline typename D::Command get_prea_cmd() { return D::Command::PREA; }

    template <>
    inline LPDDR3::Command get_prea_cmd<LPDDR3>() { return LPDDR3::Command::PRA; }

    template <>
    inline SALP::Command get_prea_cmd<SALP>() { return SALP::Command::PRER; }

    template <>
    inline WideIO::Command get_prea_cmd<WideIO>() { return WideIO::Command::PRA; }

    template <>
    inline WideIO2::Command get_prea_cmd<WideIO2>() { return WideIO2::Command::PRA; }

    template <typename D>
    inline int get_pim_rcd_ticks(const D* spec) { (void)spec; return 0; }

    template <>
    inline int get_pim_rcd_ticks<LPDDR5>(const LPDDR5* spec) { return spec->speed_entry.nRCD + 4; }

    template <typename D>
    inline int get_prea_turnaround_ticks(const D* spec) { (void)spec; return 100; }

    template <>
    inline int get_prea_turnaround_ticks<LPDDR5>(const LPDDR5* spec) { return spec->speed_entry.nRPab; }

    template <typename D>
    inline int get_interrank_cas_gap(const D* spec) { (void)spec; return 16; }

    template <>
    inline int get_interrank_cas_gap<LPDDR5>(const LPDDR5* spec) {
        return spec->speed_entry.nBL + spec->speed_entry.nRTRS;
    }

    template <typename D>
    inline int get_ras_ticks(const D* spec) { (void)spec; return 134; }

    template <>
    inline int get_ras_ticks<LPDDR5>(const LPDDR5* spec) { return spec->speed_entry.nRAS; }

    template <typename D>
    inline int get_rd_prea_ticks(const D* spec) { (void)spec; return 24; }

    template <>
    inline int get_rd_prea_ticks<LPDDR5>(const LPDDR5* spec) { return spec->speed_entry.nRTP; }

template <typename T>
class Controller
{
protected:
    // For counting bandwidth
    ScalarStat read_transaction_bytes;
    ScalarStat write_transaction_bytes;

    ScalarStat row_hits;
    ScalarStat row_misses;
    ScalarStat row_conflicts;
    VectorStat read_row_hits;
    VectorStat read_row_misses;
    VectorStat read_row_conflicts;
    VectorStat write_row_hits;
    VectorStat write_row_misses;
    VectorStat write_row_conflicts;
    ScalarStat useless_activates;

    ScalarStat read_latency_avg;
    ScalarStat read_latency_sum;
    ScalarStat pim_latency_sum;   // [latency patch] PIM read latency kept separate from host reads
    ScalarStat pim_latency_avg;
    ScalarStat pim_exec_latency_sum; // PIM execution latency from first DRAM command (excludes queue admission wait)
    ScalarStat pim_exec_latency_avg;
    ScalarStat host_lat_cnt;      // ScalarStat so Stats::reset_stats() resets warmup counts too
    ScalarStat pim_lat_cnt;

    ScalarStat req_queue_length_avg;
    ScalarStat req_queue_length_sum;
    ScalarStat read_req_queue_length_avg;
    ScalarStat read_req_queue_length_sum;
    ScalarStat write_req_queue_length_avg;
    ScalarStat write_req_queue_length_sum;

    ScalarStat pim_requests_served;
    ScalarStat pim_transaction_bytes;
    ScalarStat pim_row_hits;
    ScalarStat pim_row_misses;
    ScalarStat pim_row_conflicts;
    ScalarStat host_requests_served;
    ScalarStat pim_win_host_requests;
    ScalarStat pim_win_host_read_bytes;
    ScalarStat pim_win_host_write_bytes;
    ScalarStat pim_win_prea_count;
    ScalarStat pim_win_refresh_prea_count;
    ScalarStat pim_win_done_dram_cycles;
    ScalarStat pim_steady_win_host_requests;
    ScalarStat pim_steady_win_host_read_bytes;
    ScalarStat pim_steady_win_host_write_bytes;
    ScalarStat pim_steady_win_dram_cycles;
    ScalarStat iso_tgt_host_read_bytes;
    ScalarStat iso_tgt_host_write_bytes;
    ScalarStat iso_tgt_host_requests;
    ScalarStat iso_tgt_prea_count;
    vector<unique_ptr<ScalarStat>> win_chk_host_bytes;

#ifndef INTEGRATED_WITH_GEM5
    VectorStat record_read_hits;
    VectorStat record_read_misses;
    VectorStat record_read_conflicts;
    VectorStat record_write_hits;
    VectorStat record_write_misses;
    VectorStat record_write_conflicts;
#endif

public:
    /* Member Variables */
    long clk = 0;
    DRAM<T>* channel;

    Scheduler<T>* scheduler;  // determines the highest priority request whose commands will be issued
    RowPolicy<T>* rowpolicy;  // determines the row-policy (e.g., closed-row vs. open-row)
    RowTable<T>* rowtable;  // tracks metadata about rows (e.g., which are open and for how long)
    Refresh<T>* refresh;

    struct Queue {
        list<Request> q;
        unsigned int max = 32;
        unsigned int size() {return q.size();}
    };

    Queue readq;  // queue for read requests
    Queue writeq;  // queue for write requests
    Queue actq; // read and write requests for which activate was issued are moved to 
                   // actq, which has higher priority than readq and writeq.
                   // This is an optimization
                   // for avoiding useless activations (i.e., PRECHARGE
                   // after ACTIVATE w/o READ of WRITE command)
    Queue otherq;  // queue for all "other" requests (e.g., refresh)
    Queue pim_q;   // separate 2-entry PIM request queue

    enum class PolicyType {
        FR_FCFS,
        BATCH,
        ST_BLC,
        AT_BLC,
        E_BLC
    } policy_type = PolicyType::FR_FCFS;


    struct PIMMacroRequest {
        long id = 0;
        long row_idx = 0;
        int cols_remaining = 0;
        bool completed = false;
    };

    struct PIMRequestGenerator {
        static const int MACRO_BUFFER_SIZE = 32;
        static const int DATA_BUFFER_SIZE = 4096; // 4 KB data buffer

        enum class PimKernelType {
            GEMV = 0,
            ADD  = 1,
            MUL  = 2,
            RELU = 3
        };

        vector<PIMMacroRequest> macro_buffer;
        int macro_head = 0;
        int macro_tail = 0;
        int macro_count = 0;

        long total_pim_work = 0;
        long pim_work_generated = 0;
        long pim_work_completed = 0;
        long current_macro_id = 0;
        long next_row = 0;
        int next_col = 0;
        int cols_per_row = 64; // 2KB row / 32B = 64 columns
        PimKernelType kernel_type = PimKernelType::GEMV;
        long kernel_req_idx = 0;
        int channel_id = 0;
        int rank_count = 2;
        int bank_count = 16;
        int max_rows = 65536;
        bool streaming = false;
        int current_rank = 0;
        int current_bank = 0;
        int current_bank_idx = 0;

        uint8_t data_buffer[DATA_BUFFER_SIZE];

        static PimKernelType parse_kernel_strict(const string& raw) {
            string s = raw;
            for (char& ch : s) ch = (char)toupper((unsigned char)ch);
            if (s == "GEMV") return PimKernelType::GEMV;
            if (s == "ADD")  return PimKernelType::ADD;
            if (s == "MUL")  return PimKernelType::MUL;
            if (s == "RELU") return PimKernelType::RELU;
            fprintf(stderr, "Error: Unknown PIM kernel '%s' (expected GEMV, ADD, MUL, or RELU).\n", raw.c_str());
            exit(1);
        }

        static PimKernelType parse_kernel(const string& raw) {
            return parse_kernel_strict(raw);
        }

        static const char* kernel_name(PimKernelType k) {
            switch (k) {
                case PimKernelType::ADD:  return "ADD";
                case PimKernelType::MUL:  return "MUL";
                case PimKernelType::RELU: return "ReLU";
                default:                  return "GEMV";
            }
        }

        static int default_cols_for_kernel(PimKernelType k) {
            // Matched to Day 1 A1.1 PIMSimulator calibration:
            // GEMV -> 64 bursts/row (98.44% RBHR); ADD/MUL/ReLU -> 8 bursts/row (87.50% RBHR).
            switch (k) {
                case PimKernelType::ADD:
                case PimKernelType::MUL:
                case PimKernelType::RELU:
                    return 8;
                default:
                    return 64;
            }
        }

        void init(int chan_id, int ranks, int banks, int cols, long total_work, int num_rows = 65536, bool stream = false) {
            channel_id = chan_id;
            rank_count = ranks > 0 ? ranks : 1;
            bank_count = banks > 0 ? banks : 1;
            cols_per_row = cols > 0 ? cols : 64;
            max_rows = num_rows > 0 ? num_rows : 65536;
            streaming = stream;
            total_pim_work = total_work;
            pim_work_generated = 0;
            pim_work_completed = 0;
            current_macro_id = 0;
            next_row = 0;
            next_col = 0;
            kernel_type = PimKernelType::GEMV;
            kernel_req_idx = 0;
            current_rank = 0;
            current_bank = 0;
            current_bank_idx = 0;
            macro_count = 0;
            macro_head = 0;
            macro_tail = 0;
            macro_buffer.resize(MACRO_BUFFER_SIZE);
            memset(data_buffer, 0x5A, DATA_BUFFER_SIZE);
            refill_macro_buffer();
        }

        void configure_next_job(long total_work, int cols, PimKernelType ktype) {
            total_pim_work = total_work;
            cols_per_row = cols > 0 ? cols : 64;
            kernel_type = ktype;
            kernel_req_idx = 0;
            pim_work_generated = 0;
            pim_work_completed = 0;
            // Flush unissued speculative future macros so the new job starts cleanly with its kernel/cols.
            macro_head = 0;
            macro_tail = 0;
            macro_count = 0;
            next_col = 0;
            refill_macro_buffer();
        }

        long get_buffered_work() const {
            long work = 0;
            for (int i = 0; i < macro_count; i++) {
                int idx = (macro_head + i) % MACRO_BUFFER_SIZE;
                work += macro_buffer[idx].cols_remaining;
            }
            return work;
        }

        void refill_macro_buffer() {
            while (macro_count < MACRO_BUFFER_SIZE && (streaming || (pim_work_generated + get_buffered_work()) < total_pim_work)) {
                macro_buffer[macro_tail].id = current_macro_id++;
                macro_buffer[macro_tail].row_idx = next_row % max_rows;
                long remaining = streaming ? cols_per_row : (total_pim_work - (pim_work_generated + get_buffered_work()));
                int cols = (remaining > cols_per_row) ? cols_per_row : remaining;
                macro_buffer[macro_tail].cols_remaining = cols;
                macro_buffer[macro_tail].completed = false;
                macro_tail = (macro_tail + 1) % MACRO_BUFFER_SIZE;
                macro_count++;
                next_row = (next_row + 1) % max_rows;
            }
        }

        bool has_work() const {
            return (macro_count > 0 || pim_work_generated < total_pim_work);
        }

        bool can_issue_micro() const {
            return (macro_count > 0 && macro_buffer[macro_head].cols_remaining > 0);
        }

        Request generate_micro_request(long clk) {
            assert(can_issue_micro());
            PIMMacroRequest& mreq = macro_buffer[macro_head];

            // Match Samsung PIMKernel.cpp 8-burst GRF tile granularity (num_grf = 8):
            // - GEMV: read-dominant 64-burst rows (100% PIM_READ, 98.44% RBHR)
            // - ADD / MUL: 8x READ (in0) + 8x READ (in1) + 8x WRITE (out) = 2:1 RD:WR, 8-burst rows (87.50% RBHR)
            // - ReLU:      8x READ (in0) + 8x WRITE (out)                = 1:1 RD:WR, 8-burst rows (87.50% RBHR)
            Request::Type rtype = Request::Type::PIM_READ;
            if (kernel_type == PimKernelType::ADD || kernel_type == PimKernelType::MUL) {
                long tile = kernel_req_idx / 8L;
                rtype = ((tile % 3L) == 2L) ? Request::Type::PIM_WRITE : Request::Type::PIM_READ;
            } else if (kernel_type == PimKernelType::RELU) {
                long tile = kernel_req_idx / 8L;
                rtype = ((tile % 2L) == 1L) ? Request::Type::PIM_WRITE : Request::Type::PIM_READ;
            }
            kernel_req_idx++;

            Request req(0, rtype, [](Request& r){});
            req.is_pim = true;
            req.optype = (rtype == Request::Type::PIM_WRITE) ? 2 : 1;
            req.coreid = -1;
            req.arrive = clk;
            req.depart = 0;

            req.addr_vec.resize(int(T::Level::MAX));
            req.addr_vec[int(T::Level::Channel)] = channel_id;
            req.addr_vec[int(T::Level::Rank)] = current_rank;
            req.addr_vec[int(T::Level::Bank)] = current_bank;
            req.addr_vec[int(T::Level::Row)] = mreq.row_idx;
            req.addr_vec[int(T::Level::Column)] = next_col;

            next_col++;
            mreq.cols_remaining--;
            pim_work_generated++;

            if (mreq.cols_remaining == 0) {
                mreq.completed = true;
                macro_head = (macro_head + 1) % MACRO_BUFFER_SIZE;
                macro_count--;
                next_col = 0;
                // Bank-group aware interleaving (HetMap & OptiPIM)
                current_bank_idx = (current_bank_idx + 1) % bank_count;
                int num_bg = 4;
                current_bank = (current_bank_idx % num_bg) * (bank_count / num_bg) + (current_bank_idx / num_bg);
                if (current_bank_idx == 0) {
                    current_rank = (current_rank + 1) % rank_count;
                }
                refill_macro_buffer();
            }
            return req;
        }
    };

    PIMRequestGenerator pim_gen;
    bool pim_enabled = false;
    bool pim_streaming = false;

    // Batch scheduling state (PAR-BS)
    int batch_size = 64;
    int current_batch_id = 0;
    int batch_remaining = 0;



    ScalarStat act_count;
    ScalarStat pim_act_count;
    ScalarStat pre_count;
    ScalarStat prea_count;
    ScalarStat pim_row_prea_count;
    ScalarStat refresh_prea_count;
    ScalarStat rd_count;
    ScalarStat wr_count;
    ScalarStat prea_stall_cycles;
    ScalarStat stall_refresh, stall_prea_rpab, stall_tras_drain;
    ScalarStat stall_qos_blp_gated, stall_turn_drain, stall_bank_timing, stall_idle;
    ScalarStat pim_start_ticks, pim_done_ticks, pim_completed, pim_jobs_done;
    ScalarStat pim_max_job_ticks, pim_steady_mean_ticks, pim_missed_jobs;
    ScalarStat eblc_blp_bypasses, eblc_pim_blp_bypasses, eblc_quota_lends;
    ScalarStat eblc_lent_granted_bursts, eblc_lent_consumed_bursts;
    ScalarStat eblc_adapt_lend_0_epochs, eblc_adapt_lend_32_epochs, eblc_adapt_lend_64_epochs;
    ScalarStat eblc_qos_at_risk_epochs, eblc_qos_blocked_lends, eblc_qos_blocked_blp_cycles, eblc_qos_pim_boosted_turns;
    ScalarStat eblc_prea_vetoes, eblc_prea_cooled_acts, eblc_prea_delayed_cycles, eblc_prea_overlap_reqs;
    ScalarStat host_turns_count, pim_turns_count;
    ScalarStat host_turn_bursts_sum, host_turn_lines_sum, pim_turn_reqs_sum;
    VectorStat host_turn_len_hist, pim_turn_len_hist;
    vector<bool> rank_in_pim_mode;
    vector<bool> bg_in_pim_mode; // 4 BGs/rank mode-tracking interface (ComPASS Sec 4.5)
    vector<long> rank_active_pim_row;
    bool channel_in_pim_mode = false;
    long channel_active_pim_row = -1;
    bool pim_scope_per_rank = false;
    bool channel_switch_in_progress = false;
    bool channel_switch_target_pim = false;
    vector<vector<long>> bank_pim_cas_ready;
    long max_job_ticks_val = 0;
    long pim_steady_ticks_sum = 0;
    long pim_steady_jobs_cnt = 0;
    long last_mode_or_pim_prea_clk = -10000;
    vector<long> rank_last_prea_clk;
    bool post_warmup_reset_done = false;
    long post_warmup_start_clk = 0;
    bool pim_win_channel_captured = false;
    bool iso_tgt_channel_captured = false;
    long epoch_host_served = 0;
    long epoch_host_budget = 0;
    long epoch_pim_served = 0;
    long job_lent_ticks = 0;
    long epoch_lent_ticks = 0;
    double pim_duty_cycle = 0.83;
    long pim_job_work_completed = 0;
    long pim_job_work_generated = 0;
    long pim_job_work_issued = 0;
    long pim_job_start_clk = -1;
    long pim_job_first_sched_clk = -1;
    long pim_job_sched_start_clk = -1;
    long prev_epoch_clk = -1;
    long prev_epoch_pim_issued = 0;
    long next_pim_job_release_clk = 0;
    bool pim_job_paused = false;
    bool pim_resume_pending = false;
    vector<pair<int, long>> turn_started_host_lines;
    double last_epoch_delta = 0.0;
    double blc_lambda = 0.01;
    double blc_target_margin = 0.90;
    double pim_readq_cap = 0.50;
    bool eblc_lending = false;
    bool eblc_adaptive_lending = false;
    bool eblc_decouple_base_n = false;
    bool eblc_blp = false;
    bool eblc_qos = false;
    bool eblc_qos_warm_start = false;
    int eblc_qos_max_p_mult = 2; // 2 -> max 128 (default), 4 -> max 256
    bool eblc_prea_look = false;
    bool cfg_protect_actq_banks = false;
    // E-BLC PREA-lookahead O(1) pending-work bitmap & bounded deferral state
    long prea_look_max_age = 1;
    int prea_look_min_dwell = 0;
    int prea_look_cool_win = 0;
    int prea_look_max_pim_veto = 2;
    int prea_pim_turn_veto_bursts = 0;
    long prea_host_defer_start_clk = -1;
    bool prea_host_defer_active = false;
    vector<int> prea_host_rd_rank_cnt;
    vector<int> prea_host_wr_rank_cnt;
    vector<int> prea_host_actq_cnt;
    vector<vector<int>> prea_host_bank_cnt;
    vector<unsigned int> prea_host_bank_bmp;
    vector<unsigned int> prea_host_bg_bmp;
    vector<long> prea_rank_last_host_act_clk;
    // Hardware-simple QoS/slack predictor state (active only when E_BLC && eblc_qos)
    double qos_smoothed_rate = 0.0;
    bool qos_rate_valid = false;
    int qos_epoch_cnt = 0;
    double last_qos_slack = 0.0;
    double last_qos_slack_ratio = 0.0;
    int qos_slack_tier = 0;       // 1 = large slack, 0 = moderate slack, -1 = deadline at risk
    bool qos_at_risk = false;
    bool qos_p_boost_active = false;
    int qos_p_boost_mult = 1;
    bool cur_job_p_boosted = false;
    bool prev_job_p_boosted = false;
    int prev_job_boost_mult = 1;
    double qos_thresh_high = 0.06;
    double qos_thresh_high_exit = 0.04;
    double qos_thresh_low = 0.00;
    double qos_thresh_recover = 0.03;
    double qos_ema_alpha = 0.25;
    double prev_base_slack_ratio = 0.0;
    double base_qos_smoothed_rate = 0.0;
    bool base_qos_rate_valid = false;
    struct TimelineSample {
        long cycle;
        int base_N;
        int lent_quota;
        int effective_N;
        double delta;
        double host_util;
        long pim_issued;
        long pim_remaining;
        long elapsed;
        double recent_rate;
        double slack;
        double qos_rate;
        double qos_slack_ratio;
        int qos_tier;
        int qos_at_risk;
        long job_id;
        int epoch_idx;
        long job_size;
        long job_target_T;
        int kernel_id;
        double ema_rate;
        double cum_rate;
        int turn_P;
        int prev_p_boosted;
        int min_epochs;
    };
    struct PimJobSpec {
        long size;
        long target_T;
        typename PIMRequestGenerator::PimKernelType kernel;
        PimJobSpec() : size(65536), target_T(1501700), kernel(PIMRequestGenerator::PimKernelType::GEMV) {}
        PimJobSpec(long s, long t, typename PIMRequestGenerator::PimKernelType k)
            : size(s), target_T(t), kernel(k) {}
    };
    struct PimJobMeta {
        long job_id;
        long job_size;
        long target_T;
        int kernel_id;
        long entry_base_N;
        int prev_p_boosted_entry;
        int min_epochs_entry;
        int p_boost_onset_ep;
        int max_P_used;
        PimJobMeta()
            : job_id(0), job_size(65536), target_T(1501700), kernel_id(0),
              entry_base_N(64), prev_p_boosted_entry(0), min_epochs_entry(0),
              p_boost_onset_ep(-1), max_P_used(64) {}
        PimJobMeta(long id, long sz, long tgt, int kid, long eb, int ppb, int me, int pbo, int mp)
            : job_id(id), job_size(sz), target_T(tgt), kernel_id(kid),
              entry_base_N(eb), prev_p_boosted_entry(ppb), min_epochs_entry(me),
              p_boost_onset_ep(pbo), max_P_used(mp) {}
    };
    vector<PimJobSpec> pim_job_seq;
    bool pim_job_seq_cycle = false;
    long pim_job_order_seed = -1;
    bool pim_hetero_log = false;
    int pim_job_epoch_cnt = 0;
    long cur_job_entry_base_N = 64;
    int cur_job_prev_p_boosted = 0;
    int cur_job_min_epochs = 0;
    int cur_job_p_boost_onset_ep = -1;
    int cur_job_max_P_used = 64;
    int cur_job_kernel_id = 0;
    string pim_results_dir = "results";
    vector<PimJobMeta> pim_job_meta_log;
    vector<TimelineSample> N_timeline;
    // {job_id, completed(1/0), actual_start_clk, actual_dur, sched_start_clk, end_clk, sched_dur}
    vector<array<long, 7>> pim_job_log;
    int eblc_elastic_quota = 0;
    int eblc_max_turn_lend = 16;
    int eblc_max_epoch_lend = 32;
    int adaptive_epoch_lend = 0;
    int lend_cooldown_epochs = 0;
    double prev_epoch_delta_lend = 0.0;
    int epoch_lent_bursts = 0;
    int turn_lent_consumed = 0;
    int turn_base_N = 64;
    int turn_P_limit = 64;
    int cur_host_turn_bursts = 0;
    int cur_host_turn_lines = 0;
    int cur_pim_turn_reqs = 0;

    bool tb_pim_turn = true;
    int consecutive_pim = 0;
    int consecutive_host = 0;
    int P_limit = 64;
    int N_limit = 64;
    int N_min = 16;
    int N_max = 128;
    int blc_step = 8;
    long target_time_T = 100000;
    long effective_target_T = 90000; // 0.90 * T
    long total_pim_work = 65536;
    long last_ref_epoch = 0;
    long ref_interval = 12480; // tREFI
    long pim_start_clk = -1;
    long pim_t0 = -1;



    int turn_hist_bin(int len) const {
        if (len <= 16) return 0;
        if (len <= 32) return 1;
        if (len <= 64) return 2;
        if (len <= 96) return 3;
        if (len <= 128) return 4;
        return 5;
    }

    bool is_blc_policy() const {
        return policy_type == PolicyType::ST_BLC || policy_type == PolicyType::AT_BLC || policy_type == PolicyType::E_BLC;
    }

    void record_host_turn_end() {
        if (!is_blc_policy()) {
            cur_host_turn_bursts = 0;
            cur_host_turn_lines = 0;
            return;
        }
        if (cur_host_turn_bursts > 0) {
            ++host_turns_count;
            host_turn_bursts_sum += cur_host_turn_bursts;
            host_turn_lines_sum += cur_host_turn_lines;
            ++host_turn_len_hist[turn_hist_bin(cur_host_turn_bursts)];
            cur_host_turn_bursts = 0;
            cur_host_turn_lines = 0;
        }
    }

    void record_pim_turn_end() {
        if (!is_blc_policy()) {
            cur_pim_turn_reqs = 0;
            return;
        }
        if (cur_pim_turn_reqs > 0) {
            if (policy_type == PolicyType::E_BLC && eblc_qos && cur_pim_turn_reqs > P_limit) {
                ++eblc_qos_pim_boosted_turns;
                cur_job_p_boosted = true;
            }
            ++pim_turns_count;
            pim_turn_reqs_sum += cur_pim_turn_reqs;
            ++pim_turn_len_hist[turn_hist_bin(cur_pim_turn_reqs)];
            cur_pim_turn_reqs = 0;
        }
    }

    void reset_qos_slack_state() {
        qos_smoothed_rate = 0.0;
        qos_rate_valid = false;
        qos_epoch_cnt = 0;
        last_qos_slack = 0.0;
        last_qos_slack_ratio = 0.0;
        qos_slack_tier = 0;
        qos_at_risk = false;
        qos_p_boost_active = false;
        qos_p_boost_mult = 1;
        prev_base_slack_ratio = 0.0;
        base_qos_smoothed_rate = 0.0;
        base_qos_rate_valid = false;
        epoch_lent_ticks = 0;
        adaptive_epoch_lend = 0;
        lend_cooldown_epochs = 0;
        prev_epoch_delta_lend = 0.0;
    }

    int compute_host_base_quota() const {
        if (policy_type == PolicyType::E_BLC && eblc_qos && qos_at_risk) {
            return N_min;
        }
        return min(N_max, N_limit);
    }

    // Single host-quota decision entry point
    int compute_host_turn_quota() const {
        if (policy_type == PolicyType::E_BLC && eblc_qos && qos_at_risk) {
            return N_min;
        }
        int lent = (policy_type == PolicyType::E_BLC && eblc_lending) ? eblc_elastic_quota : 0;
        return min(N_max, N_limit + lent);
    }

    int compute_pim_turn_quota() const {
        // Keep PIM turn quota row-aligned (multiples of P_limit=64) and hold 2x (or opt-in 4x)
        // boost with hysteresis until slack recovers (!qos_at_risk).
        if (policy_type == PolicyType::E_BLC && eblc_qos && qos_p_boost_active) {
            int mult = (eblc_qos_max_p_mult >= 4 && qos_p_boost_mult >= 4) ? 4 : 2;
            return min(256, max(P_limit, P_limit * mult));
        }
        return P_limit;
    }

    int bg_index(int rank_id, int bank_id) const {
        int banks = channel->spec->org_entry.count[int(T::Level::Bank)];
        int per_bg = max(1, banks / 4);
        int bg = max(0, min(3, bank_id / per_bg));
        return max(0, rank_id) * 4 + bg;
    }

    bool channel_has_open_bank() const {
        return node_has_open_bank(channel);
    }

    bool channel_has_actq() const {
        return !actq.q.empty();
    }

    bool needs_mode_switch_prea(const Request& r) const {
        if (pim_scope_per_rank) {
            int rank_id = r.addr_vec[int(T::Level::Rank)];
            if (rank_id < 0 || rank_id >= (int)rank_in_pim_mode.size()) return false;
            return rank_in_pim_mode[rank_id] != r.is_pim_req();
        }
        return channel_in_pim_mode != r.is_pim_req();
    }

    bool needs_pim_row_switch_prea(const Request& r) const {
        if (!r.is_pim_req()) return false;
        if (pim_scope_per_rank) {
            int rank_id = r.addr_vec[int(T::Level::Rank)];
            if (rank_id < 0 || rank_id >= (int)rank_in_pim_mode.size()) return false;
            if (!rank_in_pim_mode[rank_id]) return false;
            if (rank_id >= (int)rank_active_pim_row.size() || rank_active_pim_row[rank_id] < 0) return false;
            long row_id = r.addr_vec[int(T::Level::Row)];
            return (row_id != rank_active_pim_row[rank_id]) && rank_has_open_bank(rank_id);
        }
        if (!channel_in_pim_mode || channel_active_pim_row < 0) return false;
        long row_id = r.addr_vec[int(T::Level::Row)];
        return (row_id != channel_active_pim_row) && channel_has_open_bank();
    }

    bool node_has_open_bank(const DRAM<T>* node) const {
        if (!node) return false;
        if (node->level == T::Level::Bank) {
            return node->state == T::State::Opened;
        }
        for (const auto* child : node->children) {
            if (node_has_open_bank(child)) return true;
        }
        return false;
    }

    bool rank_has_open_bank(int rank_id) const {
        if (rank_id < 0 || rank_id >= (int)channel->children.size()) return false;
        return node_has_open_bank(channel->children[rank_id]);
    }

    bool has_ready_same_mode_hit(Queue* queue) {
        if (!queue || queue->q.empty()) return false;
        for (auto it = queue->q.begin(); it != queue->q.end(); ++it) {
            if (needs_mode_switch_prea(*it) || needs_pim_row_switch_prea(*it)) continue;
            typename T::Command c = get_first_cmd(it);
            if (is_row_hit(it) && is_ready(c, it->addr_vec)) return true;
        }
        return false;
    }

    bool rank_has_actq(int rank_id) const {
        for (const auto& r : actq.q) {
            if (r.addr_vec[int(T::Level::Rank)] == rank_id) return true;
        }
        return false;
    }

    bool bank_has_actq(int rank_id, int bank_id) const {
        for (const auto& r : actq.q) {
            if (r.addr_vec[int(T::Level::Rank)] == rank_id &&
                r.addr_vec[int(T::Level::Bank)] == bank_id) return true;
        }
        return false;
    }

    bool pick_channel_prea_addr(const Request& r, vector<int>& out_vec) {
        int num_ranks = (int)channel->children.size();
        int pref_r = r.addr_vec[int(T::Level::Rank)];
        vector<int> cand_ranks;
        if (pref_r >= 0 && pref_r < num_ranks) cand_ranks.push_back(pref_r);
        for (int rank_idx = 0; rank_idx < num_ranks; ++rank_idx) {
            if (rank_idx != pref_r) cand_ranks.push_back(rank_idx);
        }
        for (int rank_idx : cand_ranks) {
            if (!rank_has_open_bank(rank_idx)) continue;
            vector<int> test_vec = r.addr_vec;
            test_vec[int(T::Level::Rank)] = rank_idx;
            if (is_ready(get_prea_cmd<T>(), test_vec)) {
                out_vec = test_vec;
                return true;
            }
        }
        return false;
    }

    bool get_mode_aware_cmd(list<Request>::iterator it, typename T::Command& out_cmd, bool& out_is_hit) {
        if (!pim_scope_per_rank && channel_switch_in_progress && (it->is_pim_req() != channel_switch_target_pim)) {
            return false;
        }
        if (needs_mode_switch_prea(*it) || needs_pim_row_switch_prea(*it)) {
            if (pim_scope_per_rank) {
                int rank_id = it->addr_vec[int(T::Level::Rank)];
                if (rank_has_actq(rank_id)) return false;
                out_cmd = rank_has_open_bank(rank_id) ? get_prea_cmd<T>() : get_first_cmd(it);
                out_is_hit = false;
                return is_ready(out_cmd, it->addr_vec);
            }
            if (channel_has_actq()) return false;
            if (channel_has_open_bank()) {
                vector<int> dummy_vec;
                if (!pick_channel_prea_addr(*it, dummy_vec)) return false;
                out_cmd = get_prea_cmd<T>();
                out_is_hit = false;
                return true;
            }
            out_cmd = get_first_cmd(it);
            out_is_hit = false;
            return is_ready(out_cmd, it->addr_vec);
        }
        out_cmd = get_first_cmd(it);
        out_is_hit = is_row_hit(it);
        return is_ready(out_cmd, it->addr_vec);
    }

    bool has_same_mode_hit_in_q(Queue* queue) {
        if (!queue || queue->q.empty()) return false;
        for (auto it = queue->q.begin(); it != queue->q.end(); ++it) {
            if (!needs_mode_switch_prea(*it) && !needs_pim_row_switch_prea(*it) && is_row_hit(it)) return true;
        }
        return false;
    }

    bool is_started_or_paired(const Request& r) const {
        if (!r.is_first_command || r.first_cmd_clk >= 0) return true;
        if (!r.is_pim_req() && !r.is_line_first_half && !turn_started_host_lines.empty()) {
            int rt = int(r.type);
            long line = r.addr & ~63L;
            for (const auto& entry : turn_started_host_lines) {
                if (entry.first == rt && entry.second == line) return true;
            }
        }
        return false;
    }

    void record_started_host_line(const Request& r) {
        if (r.is_pim_req() || !r.is_line_first_half) return;
        int rt = int(r.type);
        long line = r.addr & ~63L;
        for (const auto& entry : turn_started_host_lines) {
            if (entry.first == rt && entry.second == line) return;
        }
        turn_started_host_lines.push_back(make_pair(rt, line));
    }

    void prune_started_host_lines() {
        if (turn_started_host_lines.empty()) return;
        auto line_in_dram_qs = [&](int rt, long line) {
            for (const auto& r : readq.q) if (!r.is_pim_req() && int(r.type) == rt && (r.addr & ~63L) == line) return true;
            for (const auto& r : writeq.q) if (!r.is_pim_req() && int(r.type) == rt && (r.addr & ~63L) == line) return true;
            for (const auto& r : actq.q) if (!r.is_pim_req() && int(r.type) == rt && (r.addr & ~63L) == line) return true;
            return false;
        };
        for (size_t i = 0; i < turn_started_host_lines.size(); ) {
            if (!line_in_dram_qs(turn_started_host_lines[i].first, turn_started_host_lines[i].second)) {
                turn_started_host_lines[i] = turn_started_host_lines.back();
                turn_started_host_lines.pop_back();
            } else {
                ++i;
            }
        }
    }

    bool find_best_req(Queue* queue, list<Request>::iterator& out_req, typename T::Command& out_cmd, bool prefer_same_mode = true,
                       long starvation_age = -1, unsigned int blocked_rank_mask = 0, bool only_started = false, bool allow_mode_switch = true,
                       bool protect_actq_banks = false, unsigned int cool_new_act_rank_mask = 0, bool* out_cooled_act = nullptr) {
        if (out_cooled_act) *out_cooled_act = false;
        if (!queue || queue->q.empty()) return false;

        // Anti-starvation check (when enabled via starvation_age > 0)
        unsigned int starved_mask = blocked_rank_mask;
        if (starvation_age > 0) {
            list<Request>::iterator oldest_starved = queue->q.end();
            for (auto it = queue->q.begin(); it != queue->q.end(); ++it) {
                if (only_started && !is_started_or_paired(*it)) continue;
                int r_id = it->addr_vec[int(T::Level::Rank)];
                if (r_id >= 0 && r_id < 32 && (blocked_rank_mask & (1u << r_id))) continue;
                if (clk - it->arrive >= starvation_age) {
                    if (oldest_starved == queue->q.end() || it->arrive < oldest_starved->arrive) {
                        oldest_starved = it;
                    }
                }
            }
            if (oldest_starved != queue->q.end()) {
                typename T::Command sc = T::Command::MAX;
                bool shit = false;
                if (get_mode_aware_cmd(oldest_starved, sc, shit)) {
                    out_req = oldest_starved;
                    out_cmd = sc;
                    return true;
                }
                int s_rank = oldest_starved->addr_vec[int(T::Level::Rank)];
                if (s_rank >= 0 && s_rank < 32) {
                    starved_mask |= (1u << s_rank);
                }
            }
        }

        list<Request>::iterator best_hit = queue->q.end();
        list<Request>::iterator best_same_mode = queue->q.end();
        list<Request>::iterator best_switch = queue->q.end();
        typename T::Command best_hit_cmd = T::Command::MAX;
        typename T::Command best_same_cmd = T::Command::MAX;
        typename T::Command best_switch_cmd = T::Command::MAX;

        for (auto it = queue->q.begin(); it != queue->q.end(); ++it) {
            if (only_started && !is_started_or_paired(*it)) continue;
            int r_id = it->addr_vec[int(T::Level::Rank)];
            if (r_id >= 0 && r_id < 32 && (starved_mask & (1u << r_id))) continue;
            typename T::Command c = T::Command::MAX;
            bool hit = false;
            if (get_mode_aware_cmd(it, c, hit)) {
                if (protect_actq_banks && !hit && bank_has_actq(r_id, it->addr_vec[int(T::Level::Bank)])) continue;
                if (cool_new_act_rank_mask && r_id >= 0 && r_id < 32 && (cool_new_act_rank_mask & (1u << r_id)) &&
                    !hit && !is_started_or_paired(*it) && channel->spec->is_opening(c)) {
                    if (out_cooled_act) *out_cooled_act = true;
                    continue;
                }
                if (hit) {
                    if (best_hit == queue->q.end() || it->arrive < best_hit->arrive) {
                        best_hit = it;
                        best_hit_cmd = c;
                    }
                } else if (prefer_same_mode && !needs_mode_switch_prea(*it) && !needs_pim_row_switch_prea(*it)) {
                    if (best_same_mode == queue->q.end() || it->arrive < best_same_mode->arrive) {
                        best_same_mode = it;
                        best_same_cmd = c;
                    }
                } else {
                    if (best_switch == queue->q.end() || it->arrive < best_switch->arrive) {
                        best_switch = it;
                        best_switch_cmd = c;
                    }
                }
            }
        }

        if (best_hit != queue->q.end()) {
            out_req = best_hit;
            out_cmd = best_hit_cmd;
            return true;
        }
        if (best_same_mode != queue->q.end()) {
            out_req = best_same_mode;
            out_cmd = best_same_cmd;
            return true;
        }
        if (best_switch != queue->q.end() && allow_mode_switch) {
            out_req = best_switch;
            out_cmd = best_switch_cmd;
            return true;
        }
        return false;
    }

    bool find_best_pim_req(Queue* queue, list<Request>::iterator& out_req, typename T::Command& out_cmd, unsigned int avoid_rank_mask = 0) {
        if (!queue || queue->q.empty()) return false;
        list<Request>::iterator best_hit = queue->q.end();
        list<Request>::iterator best_other = queue->q.end();
        typename T::Command best_hit_cmd = T::Command::MAX;
        typename T::Command best_other_cmd = T::Command::MAX;
        for (auto it = queue->q.begin(); it != queue->q.end(); ++it) {
            if (!it->is_pim_req()) continue;
            if (!pim_scope_per_rank && channel_switch_in_progress && (it->is_pim_req() != channel_switch_target_pim)) continue;
            int r_id = it->addr_vec[int(T::Level::Rank)];
            if (r_id >= 0 && r_id < 32 && (avoid_rank_mask & (1u << r_id))) continue;
            typename T::Command c = T::Command::MAX;
            bool hit = false;
            if (get_mode_aware_cmd(it, c, hit)) {
                if (hit) {
                    if (best_hit == queue->q.end() || it->arrive < best_hit->arrive) {
                        best_hit = it; best_hit_cmd = c;
                    }
                } else {
                    if (best_other == queue->q.end() || it->arrive < best_other->arrive) {
                        best_other = it; best_other_cmd = c;
                    }
                }
            }
        }
        if (best_hit != queue->q.end()) { out_req = best_hit; out_cmd = best_hit_cmd; return true; }
        if (best_other != queue->q.end()) { out_req = best_other; out_cmd = best_other_cmd; return true; }
        return false;
    }

    unsigned int queue_rank_mask(const Queue* queue) const {
        unsigned int mask = 0;
        if (!queue) return mask;
        for (const auto& r : queue->q) {
            int r_id = r.addr_vec[int(T::Level::Rank)];
            if (r_id >= 0 && r_id < 32) {
                mask |= (1u << r_id);
            }
        }
        return mask;
    }

    unsigned int pim_active_rank_mask() const {
        unsigned int mask = queue_rank_mask(&pim_q);
        for (const auto& r : actq.q) {
            if (r.is_pim_req()) {
                int r_id = r.addr_vec[int(T::Level::Rank)];
                if (r_id >= 0 && r_id < 32) {
                    mask |= (1u << r_id);
                }
            }
        }
        return mask;
    }

    bool find_safe_no_prea_req(Queue* queue, list<Request>::iterator& out_req, typename T::Command& out_cmd,
                               bool require_hit = false, int avoid_bg = -1, unsigned int avoid_rank_mask = 0,
                               bool protect_actq_banks = false, bool allow_accessing = true, unsigned int target_rank_mask = ~0u) {
        if (!queue || queue->q.empty()) return false;
        if (!pim_scope_per_rank && channel_switch_in_progress) return false;

        list<Request>::iterator best_hit = queue->q.end();
        list<Request>::iterator best_other = queue->q.end();
        typename T::Command best_hit_cmd = T::Command::MAX;
        typename T::Command best_other_cmd = T::Command::MAX;

        for (auto it = queue->q.begin(); it != queue->q.end(); ++it) {
            if (needs_mode_switch_prea(*it) || needs_pim_row_switch_prea(*it)) continue;
            int r_id = it->addr_vec[int(T::Level::Rank)];
            if (r_id >= 0 && r_id < 32 && !(target_rank_mask & (1u << r_id))) continue;
            int bg_id = it->addr_vec[int(T::Level::Bank)] / 4;
            bool rank_avoided = (r_id >= 0 && r_id < 32) ? ((avoid_rank_mask & (1u << r_id)) != 0) : false;
            if (rank_avoided && (avoid_bg < 0 || bg_id == avoid_bg)) continue;

            typename T::Command c = get_first_cmd(it);
            if (!allow_accessing && channel->spec->is_accessing(c)) continue;
            if (!is_ready(c, it->addr_vec)) continue;
            bool hit = is_row_hit(it);
            if (protect_actq_banks && !hit && bank_has_actq(r_id, it->addr_vec[int(T::Level::Bank)])) continue;
            if (require_hit && !hit) continue;

            if (hit) {
                if (best_hit == queue->q.end() || it->arrive < best_hit->arrive) {
                    best_hit = it;
                    best_hit_cmd = c;
                }
            } else {
                if (best_other == queue->q.end() || it->arrive < best_other->arrive) {
                    best_other = it;
                    best_other_cmd = c;
                }
            }
        }

        if (best_hit != queue->q.end()) {
            out_req = best_hit;
            out_cmd = best_hit_cmd;
            return true;
        }
        if (best_other != queue->q.end()) {
            out_req = best_other;
            out_cmd = best_other_cmd;
            return true;
        }
        return false;
    }

    deque<Request> pending;  // read requests that are about to receive data from DRAM
    bool write_mode = false;  // whether write requests should be prioritized over reads
    float wr_high_watermark = 0.8f; // threshold for switching to write mode
    float wr_low_watermark = 0.2f; // threshold for switching back to read mode
    //long refreshed = 0;  // last time refresh requests were generated

    /* Command trace for DRAMPower 3.1 */
    string cmd_trace_prefix = "cmd-trace-";
    vector<ofstream> cmd_trace_files;
    bool record_cmd_trace = false;
    /* Commands to stdout */
    bool print_cmd_trace = false;

    /* Constructor */
    Controller(const Config& configs, DRAM<T>* channel) :
        channel(channel),
        scheduler(new Scheduler<T>(this)),
        rowpolicy(new RowPolicy<T>(this)),
        rowtable(new RowTable<T>(this)),
        refresh(new Refresh<T>(this)),
        cmd_trace_files(channel->children.size())
    {
        record_cmd_trace = configs.record_cmd_trace();
        print_cmd_trace = configs.print_cmd_trace();
        if (record_cmd_trace){
            if (configs["cmd_trace_prefix"] != "") {
              cmd_trace_prefix = configs["cmd_trace_prefix"];
            }
            string prefix = cmd_trace_prefix + "chan-" + to_string(channel->id) + "-rank-";
            string suffix = ".cmdtrace";
            for (unsigned int i = 0; i < channel->children.size(); i++)
                cmd_trace_files[i].open(prefix + to_string(i) + suffix);
        }

        // regStats

        row_hits
            .name("row_hits_channel_"+to_string(channel->id) + "_core")
            .desc("Number of row hits per channel per core")
            .precision(0)
            ;
        row_misses
            .name("row_misses_channel_"+to_string(channel->id) + "_core")
            .desc("Number of row misses per channel per core")
            .precision(0)
            ;
        row_conflicts
            .name("row_conflicts_channel_"+to_string(channel->id) + "_core")
            .desc("Number of row conflicts per channel per core")
            .precision(0)
            ;

        read_row_hits
            .init(configs.get_core_num())
            .name("read_row_hits_channel_"+to_string(channel->id) + "_core")
            .desc("Number of row hits for read requests per channel per core")
            .precision(0)
            ;
        read_row_misses
            .init(configs.get_core_num())
            .name("read_row_misses_channel_"+to_string(channel->id) + "_core")
            .desc("Number of row misses for read requests per channel per core")
            .precision(0)
            ;
        read_row_conflicts
            .init(configs.get_core_num())
            .name("read_row_conflicts_channel_"+to_string(channel->id) + "_core")
            .desc("Number of row conflicts for read requests per channel per core")
            .precision(0)
            ;

        write_row_hits
            .init(configs.get_core_num())
            .name("write_row_hits_channel_"+to_string(channel->id) + "_core")
            .desc("Number of row hits for write requests per channel per core")
            .precision(0)
            ;
        write_row_misses
            .init(configs.get_core_num())
            .name("write_row_misses_channel_"+to_string(channel->id) + "_core")
            .desc("Number of row misses for write requests per channel per core")
            .precision(0)
            ;
        write_row_conflicts
            .init(configs.get_core_num())
            .name("write_row_conflicts_channel_"+to_string(channel->id) + "_core")
            .desc("Number of row conflicts for write requests per channel per core")
            .precision(0)
            ;

        useless_activates
            .name("useless_activates_"+to_string(channel->id)+ "_core")
            .desc("Number of useless activations. E.g, ACT -> PRE w/o RD or WR")
            .precision(0)
            ;

        read_transaction_bytes
            .name("read_transaction_bytes_"+to_string(channel->id))
            .desc("The total byte of read transaction per channel")
            .precision(0)
            ;
        write_transaction_bytes
            .name("write_transaction_bytes_"+to_string(channel->id))
            .desc("The total byte of write transaction per channel")
            .precision(0)
            ;

        read_latency_sum
            .name("read_latency_sum_"+to_string(channel->id))
            .desc("The memory latency cycles (in memory time domain) sum for all read requests in this channel")
            .precision(0)
            ;
        read_latency_avg
            .name("read_latency_avg_"+to_string(channel->id))
            .desc("The average memory latency cycles (in memory time domain) per HOST read request in this channel")
            .precision(6)
            ;
        pim_latency_sum
            .name("pim_latency_sum_"+to_string(channel->id))
            .desc("The memory latency cycles (in memory time domain) sum for all PIM read requests in this channel")
            .precision(0)
            ;
        pim_latency_avg
            .name("pim_latency_avg_"+to_string(channel->id))
            .desc("The average memory latency cycles (in memory time domain) per PIM read request in this channel")
            .precision(6)
            ;
        pim_exec_latency_sum
            .name("pim_exec_latency_sum_"+to_string(channel->id))
            .desc("The DRAM execution latency sum (from first issued DRAM command) for PIM read requests per channel")
            .precision(0)
            ;
        pim_exec_latency_avg
            .name("pim_exec_latency_avg_"+to_string(channel->id))
            .desc("The average DRAM execution latency (from first issued DRAM command) per PIM read request per channel")
            .precision(6)
            ;
        host_lat_cnt
            .name("host_read_lat_count_"+to_string(channel->id))
            .desc("Number of host read requests included in read_latency_sum in this channel")
            .precision(0)
            ;
        pim_lat_cnt
            .name("pim_read_lat_count_"+to_string(channel->id))
            .desc("Number of PIM read requests included in pim_latency_sum in this channel")
            .precision(0)
            ;

        req_queue_length_sum
            .name("req_queue_length_sum_"+to_string(channel->id))
            .desc("Sum of read and write queue length per memory cycle per channel.")
            .precision(0)
            ;
        req_queue_length_avg
            .name("req_queue_length_avg_"+to_string(channel->id))
            .desc("Average of read and write queue length per memory cycle per channel.")
            .precision(6)
            ;

        read_req_queue_length_sum
            .name("read_req_queue_length_sum_"+to_string(channel->id))
            .desc("Read queue length sum per memory cycle per channel.")
            .precision(0)
            ;
        read_req_queue_length_avg
            .name("read_req_queue_length_avg_"+to_string(channel->id))
            .desc("Read queue length average per memory cycle per channel.")
            .precision(6)
            ;

        write_req_queue_length_sum
            .name("write_req_queue_length_sum_"+to_string(channel->id))
            .desc("Write queue length sum per memory cycle per channel.")
            .precision(0)
            ;
        write_req_queue_length_avg
            .name("write_req_queue_length_avg_"+to_string(channel->id))
            .desc("Write queue length average per memory cycle per channel.")
            .precision(6)
            ;

#ifndef INTEGRATED_WITH_GEM5
        record_read_hits
            .init(configs.get_core_num())
            .name("record_read_hits")
            .desc("record read hit count for this core when it reaches request limit or to the end")
            ;

        record_read_misses
            .init(configs.get_core_num())
            .name("record_read_misses")
            .desc("record_read_miss count for this core when it reaches request limit or to the end")
            ;

        record_read_conflicts
            .init(configs.get_core_num())
            .name("record_read_conflicts")
            .desc("record read conflict count for this core when it reaches request limit or to the end")
            ;

        record_write_hits
            .init(configs.get_core_num())
            .name("record_write_hits")
            .desc("record write hit count for this core when it reaches request limit or to the end")
            ;

        record_write_misses
            .init(configs.get_core_num())
            .name("record_write_misses")
            .desc("record write miss count for this core when it reaches request limit or to the end")
            ;

        record_write_conflicts
            .init(configs.get_core_num())
            .name("record_write_conflicts")
            .desc("record write conflict for this core when it reaches request limit or to the end")
            ;
#endif

        pim_requests_served
            .name("pim_requests_served_" + to_string(channel->id))
            .desc("Total PIM requests served per channel")
            .precision(0)
            ;
        pim_transaction_bytes
            .name("pim_transaction_bytes_" + to_string(channel->id))
            .desc("Total byte of PIM transactions per channel")
            .precision(0)
            ;
        pim_row_hits
            .name("pim_row_hits_" + to_string(channel->id))
            .desc("Total PIM row hits per channel")
            .precision(0)
            ;
        pim_row_misses
            .name("pim_row_misses_" + to_string(channel->id))
            .desc("Total PIM row misses per channel")
            .precision(0)
            ;
        pim_row_conflicts
            .name("pim_row_conflicts_" + to_string(channel->id))
            .desc("Total PIM row conflicts per channel")
            .precision(0)
            ;
        host_requests_served
            .name("host_requests_served_" + to_string(channel->id))
            .desc("Total host requests served per channel")
            .precision(0)
            ;
        act_count
            .name("act_count_" + to_string(channel->id))
            .desc("Total host ACT commands issued per channel")
            .precision(0)
            ;
        pim_act_count
            .name("pim_act_count_" + to_string(channel->id))
            .desc("Total PIM-ACT commands issued per channel")
            .precision(0)
            ;
        pre_count
            .name("pre_count_" + to_string(channel->id))
            .desc("Total per-bank PRE commands issued per channel")
            .precision(0)
            ;
        prea_count
            .name("prea_count_" + to_string(channel->id))
            .desc("Total Host<->PIM mode-switch PREA commands issued per channel")
            .precision(0)
            ;
        pim_row_prea_count
            .name("pim_row_prea_count_" + to_string(channel->id))
            .desc("Total PIM 64-col row-boundary PREA commands issued per channel")
            .precision(0)
            ;
        refresh_prea_count
            .name("refresh_prea_count_" + to_string(channel->id))
            .desc("Total auto-refresh PREA commands issued via otherq per channel")
            .precision(0)
            ;
        rd_count
            .name("rd_count_" + to_string(channel->id))
            .desc("Total CAS RD/RDA commands issued per channel")
            .precision(0)
            ;
        wr_count
            .name("wr_count_" + to_string(channel->id))
            .desc("Total CAS WR/WRA commands issued per channel")
            .precision(0)
            ;
        prea_stall_cycles
            .name("prea_stall_cycles_" + to_string(channel->id))
            .desc("DRAM cycles stalled on Host<->PIM or PIM-row PREA turnaround")
            .precision(0)
            ;
        stall_refresh
            .name("stall_refresh_" + to_string(channel->id))
            .desc("Post-warmup stall cycles with pending refresh queue entries per channel")
            .precision(0)
            ;
        stall_prea_rpab
            .name("stall_prea_rpab_" + to_string(channel->id))
            .desc("Post-warmup stall cycles inside post-PREA nRPab turnaround window per channel")
            .precision(0)
            ;
        stall_tras_drain
            .name("stall_tras_drain_" + to_string(channel->id))
            .desc("Post-warmup stall cycles waiting on tRAS/tWR/tRTP before PREA per channel")
            .precision(0)
            ;
        stall_qos_blp_gated
            .name("stall_qos_blp_gated_" + to_string(channel->id))
            .desc("Post-warmup stall cycles where QoS gated a ready Host BLP bypass per channel")
            .precision(0)
            ;
        stall_turn_drain
            .name("stall_turn_drain_" + to_string(channel->id))
            .desc("Post-warmup stall cycles draining in-flight requests at BLC turn end per channel")
            .precision(0)
            ;
        stall_bank_timing
            .name("stall_bank_timing_" + to_string(channel->id))
            .desc("Post-warmup stall cycles due to bank/bus timing (tRCD/tRP/tCL/tWTR/tRRD/tFAW) per channel")
            .precision(0)
            ;
        stall_idle
            .name("stall_idle_" + to_string(channel->id))
            .desc("Post-warmup stall cycles with all controller request queues empty per channel")
            .precision(0)
            ;
        pim_start_ticks
            .name("pim_start_ticks_" + to_string(channel->id))
            .desc("DRAM tick when first PIM request was generated per channel")
            .precision(0)
            ;
        pim_done_ticks
            .name("pim_done_ticks_" + to_string(channel->id))
            .desc("DRAM ticks elapsed from first PIM request to completion per channel")
            .precision(0)
            ;
        pim_completed
            .name("pim_completed_" + to_string(channel->id))
            .desc("Whether channel completed Job 0 SLA PIM work (1=yes, 0=no)")
            .precision(0)
            ;
        pim_jobs_done
            .name("pim_jobs_done_" + to_string(channel->id))
            .desc("Total PIM jobs completed per channel")
            .precision(0)
            ;
        pim_max_job_ticks
            .name("pim_max_job_ticks_" + to_string(channel->id))
            .desc("Maximum duration (DRAM ticks) across streamed PIM jobs per channel")
            .precision(0)
            ;
        pim_steady_mean_ticks
            .name("pim_steady_mean_ticks_" + to_string(channel->id))
            .desc("Mean duration (DRAM ticks) across steady-state PIM jobs (jobs >= 1; falls back to Job 0 if single-job)")
            .precision(0)
            ;
        pim_missed_jobs
            .name("pim_missed_jobs_" + to_string(channel->id))
            .desc("Number of streamed PIM jobs exceeding pim_target_time per channel")
            .precision(0)
            ;
        eblc_blp_bypasses
            .name("eblc_blp_bypasses_" + to_string(channel->id))
            .desc("E-BLC non-PREA BLP host bypasses during PIM turns")
            .precision(0)
            ;
        eblc_pim_blp_bypasses
            .name("eblc_pim_blp_bypasses_" + to_string(channel->id))
            .desc("E-BLC non-PREA BLP PIM bypasses during host turns")
            .precision(0)
            ;
        eblc_quota_lends
            .name("eblc_quota_lends_" + to_string(channel->id))
            .desc("E-BLC turn yields or extensions with elastic quota lending")
            .precision(0)
            ;
        eblc_lent_granted_bursts
            .name("eblc_lent_granted_bursts_" + to_string(channel->id))
            .desc("Total E-BLC lent host bursts granted per channel")
            .precision(0)
            ;
        eblc_lent_consumed_bursts
            .name("eblc_lent_consumed_bursts_" + to_string(channel->id))
            .desc("Total E-BLC lent host bursts consumed past base N_limit per channel")
            .precision(0)
            ;
        eblc_adapt_lend_0_epochs
            .name("eblc_adapt_lend_0_epochs_" + to_string(channel->id))
            .desc("E-BLC tREFI epochs selecting adaptive epoch lend cap = 0")
            .precision(0)
            ;
        eblc_adapt_lend_32_epochs
            .name("eblc_adapt_lend_32_epochs_" + to_string(channel->id))
            .desc("E-BLC tREFI epochs selecting adaptive epoch lend cap = 32")
            .precision(0)
            ;
        eblc_adapt_lend_64_epochs
            .name("eblc_adapt_lend_64_epochs_" + to_string(channel->id))
            .desc("E-BLC tREFI epochs selecting adaptive epoch lend cap = 64")
            .precision(0)
            ;
        eblc_qos_at_risk_epochs
            .name("eblc_qos_at_risk_epochs_" + to_string(channel->id))
            .desc("E-BLC QoS epochs spent in deadline-at-risk protection mode per channel")
            .precision(0)
            ;
        eblc_qos_blocked_lends
            .name("eblc_qos_blocked_lends_" + to_string(channel->id))
            .desc("E-BLC turn-end elastic lending extensions blocked while QoS protects PIM")
            .precision(0)
            ;
        eblc_qos_blocked_blp_cycles
            .name("eblc_qos_blocked_blp_cycles_" + to_string(channel->id))
            .desc("E-BLC DRAM cycles where a Host BLP bypass during a PIM turn was blocked under QoS risk")
            .precision(0)
            ;
        eblc_qos_pim_boosted_turns
            .name("eblc_qos_pim_boosted_turns_" + to_string(channel->id))
            .desc("E-BLC PIM turns exceeding base P_limit under slack-based PIM priority boost")
            .precision(0)
            ;
        eblc_prea_vetoes
            .name("eblc_prea_vetoes_" + to_string(channel->id))
            .desc("E-BLC PREA-lookahead destructive Mode_PREA vetoes/deferrals per channel")
            .precision(0)
            ;
        eblc_prea_cooled_acts
            .name("eblc_prea_cooled_acts_" + to_string(channel->id))
            .desc("E-BLC PREA-lookahead fresh row-miss host ACTs cooled on next PIM rank per channel")
            .precision(0)
            ;
        eblc_prea_delayed_cycles
            .name("eblc_prea_delayed_cycles_" + to_string(channel->id))
            .desc("E-BLC PREA-lookahead Mode_PREA veto/deferral event count (1 per Host->PIM open-hit veto or sibling-defer cycle)")
            .precision(0)
            ;
        eblc_prea_overlap_reqs
            .name("eblc_prea_overlap_reqs_" + to_string(channel->id))
            .desc("E-BLC PREA-lookahead safe non-PREA requests overlapped during PREA/PIM-ACT stalls per channel")
            .precision(0)
            ;
        host_turns_count
            .name("host_turns_count_" + to_string(channel->id))
            .desc("Completed BLC host turns per channel")
            .precision(0)
            ;
        pim_turns_count
            .name("pim_turns_count_" + to_string(channel->id))
            .desc("Completed BLC PIM turns per channel")
            .precision(0)
            ;
        host_turn_bursts_sum
            .name("host_turn_bursts_sum_" + to_string(channel->id))
            .desc("Sum of 32B host bursts served across completed BLC host turns per channel")
            .precision(0)
            ;
        host_turn_lines_sum
            .name("host_turn_lines_sum_" + to_string(channel->id))
            .desc("Sum of 64B host lines served across completed BLC host turns per channel")
            .precision(0)
            ;
        pim_turn_reqs_sum
            .name("pim_turn_reqs_sum_" + to_string(channel->id))
            .desc("Sum of PIM requests served across completed BLC PIM turns per channel")
            .precision(0)
            ;
        host_turn_len_hist
            .init(6)
            .name("host_turn_len_hist_" + to_string(channel->id))
            .desc("BLC host turn length histogram in 32B bursts [<=16,17-32,33-64,65-96,97-128,>128]")
            .precision(0)
            ;
        pim_turn_len_hist
            .init(6)
            .name("pim_turn_len_hist_" + to_string(channel->id))
            .desc("BLC PIM turn length histogram in 32B reqs [<=16,17-32,33-64,65-96,97-128,>128]")
            .precision(0)
            ;
        pim_win_host_requests
            .name("pim_win_host_requests_" + to_string(channel->id))
            .desc("Host requests served per channel within [pim_start, pim_done]")
            .precision(0)
            ;
        pim_win_host_read_bytes
            .name("pim_win_host_read_bytes_" + to_string(channel->id))
            .desc("Host read bytes per channel within [pim_start, pim_done]")
            .precision(0)
            ;
        pim_win_host_write_bytes
            .name("pim_win_host_write_bytes_" + to_string(channel->id))
            .desc("Host write bytes per channel within [pim_start, pim_done]")
            .precision(0)
            ;
        pim_win_prea_count
            .name("pim_win_prea_count_" + to_string(channel->id))
            .desc("Mode-switch PREAs per channel within [pim_start, pim_done]")
            .precision(0)
            ;
        pim_win_refresh_prea_count
            .name("pim_win_refresh_prea_count_" + to_string(channel->id))
            .desc("Refresh PREAs per channel within [pim_start, pim_done]")
            .precision(0)
            ;
        pim_win_done_dram_cycles
            .name("pim_win_done_dram_cycles_" + to_string(channel->id))
            .desc("Post-warmup DRAM cycles on this channel up to PIM completion")
            .precision(0)
            ;
        pim_steady_win_host_requests
            .name("pim_steady_win_host_requests_" + to_string(channel->id))
            .desc("Host requests served per channel during steady-state active PIM jobs (jobs >= 1)")
            .precision(0)
            ;
        pim_steady_win_host_read_bytes
            .name("pim_steady_win_host_read_bytes_" + to_string(channel->id))
            .desc("Host read bytes per channel during steady-state active PIM jobs (jobs >= 1)")
            .precision(0)
            ;
        pim_steady_win_host_write_bytes
            .name("pim_steady_win_host_write_bytes_" + to_string(channel->id))
            .desc("Host write bytes per channel during steady-state active PIM jobs (jobs >= 1)")
            .precision(0)
            ;
        pim_steady_win_dram_cycles
            .name("pim_steady_win_dram_cycles_" + to_string(channel->id))
            .desc("Active PIM DRAM cycles per channel during steady-state PIM jobs (jobs >= 1)")
            .precision(0)
            ;
        iso_tgt_host_read_bytes
            .name("iso_tgt_host_read_bytes_" + to_string(channel->id))
            .desc("Host read bytes per channel at iso-target cycle")
            .precision(0)
            ;
        iso_tgt_host_write_bytes
            .name("iso_tgt_host_write_bytes_" + to_string(channel->id))
            .desc("Host write bytes per channel at iso-target cycle")
            .precision(0)
            ;
        iso_tgt_host_requests
            .name("iso_tgt_host_requests_" + to_string(channel->id))
            .desc("Host requests served per channel at iso-target cycle")
            .precision(0)
            ;
        iso_tgt_prea_count
            .name("iso_tgt_prea_count_" + to_string(channel->id))
            .desc("Mode-switch PREAs per channel at iso-target cycle")
            .precision(0)
            ;
        for (long t = 50000; t <= 8000000; t += 50000) {
            unique_ptr<ScalarStat> st(new ScalarStat());
            st->name("win_chk_host_bytes_" + to_string(channel->id) + "_" + to_string(t))
              .desc("Cumulative host bytes on channel at post-warmup DRAM cycle checkpoint")
              .precision(0);
            win_chk_host_bytes.push_back(std::move(st));
        }

        readq.max = 64;
        writeq.max = 64;
        pim_q.max = 2;

        pim_enabled = (configs["pim"] == "true" || configs["pim"] == "1");
        string pol_str = configs["scheduling_policy"];
        if (pol_str == "BATCH" || pol_str == "batch") {
            policy_type = PolicyType::BATCH;
        } else if (pol_str == "ST_BLC" || pol_str == "st_blc" || pol_str == "ST-BLC") {
            policy_type = PolicyType::ST_BLC;
        } else if (pol_str == "AT_BLC" || pol_str == "at_blc" || pol_str == "AT-BLC") {
            policy_type = PolicyType::AT_BLC;
        } else if (pol_str == "E_BLC" || pol_str == "e_blc" || pol_str == "E-BLC" || pol_str == "eblc") {
            policy_type = PolicyType::E_BLC;
        } else {
            policy_type = PolicyType::FR_FCFS;
        }

        if (configs["blc_lambda"] != "") {
            blc_lambda = stod(configs["blc_lambda"]);
        }

        if (configs["n_limit"] != "") {
            N_limit = max(1, stoi(configs["n_limit"]));
        } else if (configs["N_limit"] != "") {
            N_limit = max(1, stoi(configs["N_limit"]));
        }
        if (configs["p_limit"] != "") {
            P_limit = max(1, stoi(configs["p_limit"]));
        } else if (configs["P_limit"] != "") {
            P_limit = max(1, stoi(configs["P_limit"]));
        }
        if (configs["n_min"] != "") {
            N_min = max(1, stoi(configs["n_min"]));
        }
        if (configs["n_max"] != "") {
            N_max = max(N_min, stoi(configs["n_max"]));
        }
        if (configs["blc_step"] != "") {
            blc_step = max(1, stoi(configs["blc_step"]));
        }
        if (configs["batch_size"] != "") {
            batch_size = max(1, stoi(configs["batch_size"]));
        }
        bool stream_cfg = (configs["pim_streaming"] == "true" || configs["pim_streaming"] == "on" || configs["pim_streaming"] == "1");
        pim_streaming = stream_cfg && !configs.is_pim_only();
        if (configs["pim_duty_cycle"] != "") {
            pim_duty_cycle = max(0.01, min(1.0, stod(configs["pim_duty_cycle"])));
        }
        if (configs["pim_readq_cap"] != "") {
            pim_readq_cap = max(0.0, min(1.0, stod(configs["pim_readq_cap"])));
        }
        auto parse_flag = [&](const string& k) {
            const string v = configs[k];
            return (v == "on" || v == "true" || v == "1");
        };
        if (policy_type == PolicyType::E_BLC) {
            eblc_lending = parse_flag("eblc_lending");
            eblc_adaptive_lending = parse_flag("eblc_adaptive_lending") && !configs.is_pim_only();
            eblc_decouple_base_n = parse_flag("eblc_decouple_base_n") && !configs.is_pim_only();
            eblc_blp = parse_flag("eblc_blp");
            eblc_qos = parse_flag("eblc_qos") && !configs.is_pim_only();
            eblc_qos_warm_start = parse_flag("eblc_qos_warm_start") && !configs.is_pim_only();
            if (configs["eblc_qos_max_p_mult"] != "") {
                eblc_qos_max_p_mult = max(2, min(4, stoi(configs["eblc_qos_max_p_mult"])));
            }
            eblc_prea_look = parse_flag("eblc_prea_look") && !configs.is_pim_only();
            if (configs["eblc_prea_look_max_age"] != "") {
                prea_look_max_age = max(1L, stol(configs["eblc_prea_look_max_age"]));
            }
            if (configs["eblc_prea_look_min_dwell"] != "") {
                prea_look_min_dwell = max(0, stoi(configs["eblc_prea_look_min_dwell"]));
            }
            if (configs["eblc_prea_look_cool_win"] != "") {
                prea_look_cool_win = max(0, stoi(configs["eblc_prea_look_cool_win"]));
            }
            if (configs["eblc_prea_look_max_pim_veto"] != "") {
                prea_look_max_pim_veto = max(0, stoi(configs["eblc_prea_look_max_pim_veto"]));
            }
            if (configs["eblc_max_turn_lend"] != "") {
                eblc_max_turn_lend = max(0, stoi(configs["eblc_max_turn_lend"]));
            }
            if (configs["eblc_max_epoch_lend"] != "") {
                eblc_max_epoch_lend = max(0, stoi(configs["eblc_max_epoch_lend"]));
            }
            if (configs["eblc_qos_thresh_high"] != "") {
                qos_thresh_high = stod(configs["eblc_qos_thresh_high"]);
            }
            if (configs["eblc_qos_thresh_high_exit"] != "") {
                qos_thresh_high_exit = stod(configs["eblc_qos_thresh_high_exit"]);
            }
            if (configs["eblc_qos_thresh_low"] != "") {
                qos_thresh_low = stod(configs["eblc_qos_thresh_low"]);
            }
            if (configs["eblc_qos_thresh_recover"] != "") {
                qos_thresh_recover = stod(configs["eblc_qos_thresh_recover"]);
            }
            if (configs["eblc_qos_ema_alpha"] != "") {
                qos_ema_alpha = max(0.01, min(1.0, stod(configs["eblc_qos_ema_alpha"])));
            }
            // Enforce monotonic ordering: low < recover <= high_exit <= high
            if (qos_thresh_recover <= qos_thresh_low) {
                qos_thresh_recover = qos_thresh_low + 0.005;
            }
            qos_thresh_high_exit = max(qos_thresh_recover, qos_thresh_high_exit);
            qos_thresh_high = max(qos_thresh_high_exit, qos_thresh_high);
        }
        cfg_protect_actq_banks = parse_flag("protect_actq_banks") && !configs.is_pim_only();
        N_min = min(N_min, N_limit);
        N_max = max(N_max, N_limit);
        turn_base_N = N_limit;
        turn_P_limit = P_limit;
        string scope_str = configs["pim_scope"];
        if (scope_str == "rank") {
            pim_scope_per_rank = true;
        } else if (scope_str == "eblc_rank") {
            pim_scope_per_rank = (policy_type == PolicyType::E_BLC);
        } else {
            pim_scope_per_rank = false;
        }
        // Gate 1 evidence: print the quota parameters actually in force for this channel
        printf("[BLC-CONFIG] ch=%d policy=%s scope=%s N=%d P=%d N_min=%d N_max=%d step=%d lambda=%g batch=%d stream=%d duty=%g rq_cap=%g eblc_flags=%d,%d,%d,%d adapt_lend=%d max_lend=%d max_ep_lend=%d decouple=%d warm=%d max_p_mult=%d\n",
               (int)channel->id, pol_str.c_str(), pim_scope_per_rank ? "rank" : "channel",
               (int)N_limit, (int)P_limit, (int)N_min, (int)N_max,
               (int)blc_step, (double)blc_lambda, (int)batch_size, (int)pim_streaming, (double)pim_duty_cycle,
               (double)pim_readq_cap, (int)eblc_lending, (int)eblc_blp, (int)eblc_qos, (int)eblc_prea_look,
               (int)eblc_adaptive_lending, (int)eblc_max_turn_lend, (int)eblc_max_epoch_lend,
               (int)eblc_decouple_base_n, (int)eblc_qos_warm_start, (int)eblc_qos_max_p_mult);
        if (cfg_protect_actq_banks) {
            printf("[BLC-ABLATION] ch=%d protect_actq_banks=1\n", (int)channel->id);
        }

        int init_ranks = channel->spec->org_entry.count[int(T::Level::Rank)];
        int init_banks = channel->spec->org_entry.count[int(T::Level::Bank)];
        int eff_ranks = init_ranks > 0 ? init_ranks : 1;
        int eff_banks = init_banks > 0 ? init_banks : 1;
        channel_in_pim_mode = false;
        channel_active_pim_row = -1;
        channel_switch_in_progress = false;
        channel_switch_target_pim = false;
        rank_in_pim_mode.assign(eff_ranks, false);
        bg_in_pim_mode.assign(eff_ranks * 4, false);
        rank_active_pim_row.assign(eff_ranks, -1);
        bank_pim_cas_ready.assign(eff_ranks, vector<long>(eff_banks, 0));
        prea_host_rd_rank_cnt.assign(eff_ranks, 0);
        prea_host_wr_rank_cnt.assign(eff_ranks, 0);
        prea_host_actq_cnt.assign(eff_ranks, 0);
        prea_host_bank_cnt.assign(eff_ranks, vector<int>(eff_banks, 0));
        prea_host_bank_bmp.assign(eff_ranks, 0u);
        prea_host_bg_bmp.assign(eff_ranks, 0u);
        prea_rank_last_host_act_clk.assign(eff_ranks, -10000L);
        rank_last_prea_clk.assign(eff_ranks, -10000L);
        if (channel->spec->speed_entry.nREFI > 0) {
            ref_interval = channel->spec->speed_entry.nREFI;
        }

        if (pim_enabled) {
            long work = 65536;
            if (configs["pim_work"] != "") {
                work = parse_strict_long(configs["pim_work"], "pim_work");
                if (work <= 0) {
                    fprintf(stderr, "Error: Invalid pim_work %ld (must be > 0).\n", work);
                    exit(1);
                }
            }
            total_pim_work = work;
            if (configs["pim_target_time"] != "") {
                target_time_T = parse_strict_long(configs["pim_target_time"], "pim_target_time");
                if (target_time_T <= 0) {
                    fprintf(stderr, "Error: Invalid pim_target_time %ld (must be > 0).\n", target_time_T);
                    exit(1);
                }
            }
            if (configs["blc_target_margin"] != "") {
                double margin = parse_strict_double(configs["blc_target_margin"], "blc_target_margin");
                blc_target_margin = max(0.01, min(1.0, margin));
            }
            effective_target_T = (long)(blc_target_margin * target_time_T);
            int ranks = channel->spec->org_entry.count[int(T::Level::Rank)];
            int banks = channel->spec->org_entry.count[int(T::Level::Bank)];
            int num_rows = channel->spec->org_entry.count[int(T::Level::Row)];
            pim_gen.init(channel->id, ranks, banks, 64, total_pim_work, num_rows, pim_streaming);
            parse_pim_job_seq(configs);
            if (!pim_job_seq.empty()) {
                apply_pim_job_spec(0, true);
            } else if (cur_job_kernel_id != 0) {
                auto kt = (typename PIMRequestGenerator::PimKernelType)cur_job_kernel_id;
                pim_gen.configure_next_job(total_pim_work, PIMRequestGenerator::default_cols_for_kernel(kt), kt);
            }
            init_job_meta_for_start();
        }
    }

    static bool is_calibrated_pim_config(long sz, typename PIMRequestGenerator::PimKernelType kt) {
        if (kt == PIMRequestGenerator::PimKernelType::GEMV) {
            return (sz == 32768L || sz == 65536L || sz == 98304L);
        }
        return (sz == 32768L || sz == 65536L);
    }

    static long calibrated_pim_only_ticks(long size_reqs, typename PIMRequestGenerator::PimKernelType kt = PIMRequestGenerator::PimKernelType::GEMV) {
        if (kt == PIMRequestGenerator::PimKernelType::ADD || kt == PIMRequestGenerator::PimKernelType::MUL) {
            if (size_reqs == 32768L) return 983950L;
            if (size_reqs == 65536L) return 1966391L;
            return (long)llround(1966391.0 * ((double)size_reqs / 65536.0));
        }
        if (kt == PIMRequestGenerator::PimKernelType::RELU) {
            if (size_reqs == 32768L) return 1076922L;
            if (size_reqs == 65536L) return 2151963L;
            return (long)llround(2151963.0 * ((double)size_reqs / 65536.0));
        }
        if (size_reqs == 32768L) return 354653L;
        if (size_reqs == 65536L) return 709928L;
        if (size_reqs == 98304L) return 1064530L;
        return (long)llround(709928.0 * ((double)size_reqs / 65536.0));
    }

    static long parse_strict_long(const string& s, const char* label) {
        if (s.empty() || std::isspace(static_cast<unsigned char>(s[0])) || s[0] == '+') {
            fprintf(stderr, "Error: Invalid integer '%s' for %s (empty, leading space, or '+').\n", s.c_str(), label);
            exit(1);
        }
        size_t pos = 0;
        long val = 0;
        try {
            val = stol(s, &pos, 10);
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

    static double parse_strict_double(const string& s, const char* label) {
        if (s.empty() || std::isspace(static_cast<unsigned char>(s[0])) || s[0] == '+') {
            fprintf(stderr, "Error: Invalid number '%s' for %s (empty, leading space, or '+').\n", s.c_str(), label);
            exit(1);
        }
        size_t pos = 0;
        double val = 0.0;
        try {
            val = stod(s, &pos);
        } catch (...) {
            fprintf(stderr, "Error: Invalid number '%s' for %s.\n", s.c_str(), label);
            exit(1);
        }
        if (pos != s.size() || !std::isfinite(val)) {
            fprintf(stderr, "Error: Invalid/trailing number '%s' for %s.\n", s.c_str(), label);
            exit(1);
        }
        return val;
    }

    // Note: pim_job_seq, shuffle RNG, and heterogeneous CSV logs are simulator-side
    // scaffolding (not part of the 139 B hardware budget). Channels advance independent
    // per-channel streams whose scheduled release starts stay aligned via per-job T_j.
    void parse_pim_job_seq(const Config& configs) {
        pim_job_seq.clear();
        const string rep_mode = configs["pim_job_repeat_mode"];
        if (rep_mode != "" && rep_mode != "hold_last" && rep_mode != "cycle") {
            fprintf(stderr, "Error: Invalid pim_job_repeat_mode '%s' (expected 'hold_last' or 'cycle').\n", rep_mode.c_str());
            exit(1);
        }
        pim_job_seq_cycle = (rep_mode == "cycle");
        if (configs["pim_job_order_seed"] != "") {
            pim_job_order_seed = parse_strict_long(configs["pim_job_order_seed"], "pim_job_order_seed");
        }
        auto default_kernel = PIMRequestGenerator::PimKernelType::GEMV;
        if (configs["pim_kernel"] != "") {
            default_kernel = PIMRequestGenerator::parse_kernel_strict(configs["pim_kernel"]);
            cur_job_kernel_id = (int)default_kernel;
        }
        const string hlog = configs["pim_hetero_log"];
        pim_hetero_log = (hlog == "on" || hlog == "true" || hlog == "1");
        if (configs["results_dir"] != "") {
            pim_results_dir = configs["results_dir"];
            while (pim_results_dir.size() > 1 && pim_results_dir.back() == '/') {
                pim_results_dir.pop_back();
            }
        }
        if (configs["host_splice_epoch"] != "") {
            long hse = parse_strict_long(configs["host_splice_epoch"], "host_splice_epoch");
            if (hse < 0) {
                fprintf(stderr, "Error: Invalid host_splice_epoch %ld (must be >= 0).\n", hse);
                exit(1);
            }
            if (hse > 0) pim_hetero_log = true;
        }
        if (configs["pim_kernel"] != "") {
            pim_hetero_log = true;
        }
        const string seq_str = configs["pim_job_seq"];
        if (seq_str.empty()) return;
        pim_hetero_log = true;

        if (seq_str.back() == ',') {
            fprintf(stderr, "Error: Trailing comma in pim_job_seq '%s'.\n", seq_str.c_str());
            exit(1);
        }

        stringstream ss(seq_str);
        string item;
        while (getline(ss, item, ',')) {
            if (item.empty()) {
                fprintf(stderr, "Error: Empty entry in pim_job_seq '%s'.\n", seq_str.c_str());
                exit(1);
            }
            if (item.back() == ':') {
                fprintf(stderr, "Error: Trailing colon in pim_job_seq entry '%s'.\n", item.c_str());
                exit(1);
            }
            vector<string> parts;
            stringstream is(item);
            string tok;
            while (getline(is, tok, ':')) {
                parts.push_back(tok);
            }
            if (parts.size() < 2 || parts.size() > 4) {
                fprintf(stderr, "Error: Malformed pim_job_seq entry '%s' (expected size:target[:kernel[:repeat]]).\n", item.c_str());
                exit(1);
            }
            long sz = 0;
            const string& sz_s = parts[0];
            if (!sz_s.empty() && (sz_s.back() == 'x' || sz_s.back() == 'X')) {
                double m = parse_strict_double(sz_s.substr(0, sz_s.size() - 1), "pim_job_seq size multiplier");
                if (m <= 0.0 || m > 1.5) {
                    fprintf(stderr, "Error: Invalid pim_job_seq size multiplier %g in '%s' (must be in (0, 1.5]).\n", m, item.c_str());
                    exit(1);
                }
                sz = (long)llround(m * 65536.0);
            } else {
                sz = parse_strict_long(sz_s, "pim_job_seq size");
            }
            if (sz <= 0 || sz > 98304L || (sz % 256L) != 0) {
                fprintf(stderr, "Error: Invalid pim_job_seq size %ld in '%s' (must be in [256, 98304] and divisible by 256).\n", sz, item.c_str());
                exit(1);
            }
            auto kt = default_kernel;
            if (parts.size() >= 3) {
                if (parts[2].empty()) {
                    fprintf(stderr, "Error: Empty kernel token in pim_job_seq entry '%s'.\n", item.c_str());
                    exit(1);
                }
                kt = PIMRequestGenerator::parse_kernel_strict(parts[2]);
            }
            long tgt = 0;
            const string& tgt_s = parts[1];
            if (!tgt_s.empty() && (tgt_s.back() == 'x' || tgt_s.back() == 'X')) {
                if (!is_calibrated_pim_config(sz, kt)) {
                    fprintf(stderr, "Error: Uncalibrated size/kernel (%ld, %s) for multiplier target '%s'.\n",
                            sz, PIMRequestGenerator::kernel_name(kt), item.c_str());
                    exit(1);
                }
                double tm = parse_strict_double(tgt_s.substr(0, tgt_s.size() - 1), "pim_job_seq target multiplier");
                if (tm <= 0.0 || tm > 100.0) {
                    fprintf(stderr, "Error: Invalid pim_job_seq target multiplier %g in '%s' (must be in (0, 100.0]).\n", tm, item.c_str());
                    exit(1);
                }
                tgt = (long)llround(tm * (double)calibrated_pim_only_ticks(sz, kt));
            } else {
                tgt = parse_strict_long(tgt_s, "pim_job_seq target ticks");
            }
            if (tgt <= 0) {
                fprintf(stderr, "Error: Non-positive target_T (%ld) in pim_job_seq entry '%s'.\n", tgt, item.c_str());
                exit(1);
            }
            long rep = 1;
            if (parts.size() >= 4) {
                rep = parse_strict_long(parts[3], "pim_job_seq repeat count");
                if (rep < 1 || rep > 10000) {
                    fprintf(stderr, "Error: Invalid repeat count %ld in pim_job_seq entry '%s' (must be in [1, 10000]).\n", rep, item.c_str());
                    exit(1);
                }
            }
            for (long r = 0; r < rep; ++r) {
                pim_job_seq.push_back(PimJobSpec{sz, tgt, kt});
            }
        }
        if (pim_job_seq.empty()) {
            fprintf(stderr, "Error: Non-empty pim_job_seq '%s' produced zero jobs.\n", seq_str.c_str());
            exit(1);
        }
        if (pim_job_order_seed >= 0 && pim_job_seq.size() > 1) {
            mt19937 rng((uint32_t)pim_job_order_seed);
            shuffle(pim_job_seq.begin(), pim_job_seq.end(), rng);
        }
        if (channel->id == 0) {
            printf("[PIM-SEQ] ch=0 repeat=%s order_seed=%ld n=%zu:",
                   pim_job_seq_cycle ? "cycle" : "hold_last",
                   pim_job_order_seed,
                   pim_job_seq.size());
            for (const auto& sp : pim_job_seq) {
                printf(" (%ld,%ld,%s)", sp.size, sp.target_T, PIMRequestGenerator::kernel_name(sp.kernel));
            }
            printf("\n");
        }
    }

    PimJobSpec get_job_spec(long job_idx) const {
        if (pim_job_seq.empty()) {
            return PimJobSpec{total_pim_work, target_time_T, (typename PIMRequestGenerator::PimKernelType)cur_job_kernel_id};
        }
        size_t idx = (job_idx < 0) ? 0 : (size_t)job_idx;
        if (pim_job_seq_cycle) {
            idx = idx % pim_job_seq.size();
        } else if (idx >= pim_job_seq.size()) {
            idx = pim_job_seq.size() - 1;
        }
        return pim_job_seq[idx];
    }

    void apply_pim_job_spec(long job_idx, bool reconfig_gen) {
        if (pim_job_seq.empty()) return;
        PimJobSpec sp = get_job_spec(job_idx);
        total_pim_work = sp.size;
        target_time_T = sp.target_T;
        effective_target_T = (long)(blc_target_margin * target_time_T);
        cur_job_kernel_id = (int)sp.kernel;
        if (reconfig_gen) {
            pim_gen.configure_next_job(sp.size, PIMRequestGenerator::default_cols_for_kernel(sp.kernel), sp.kernel);
        }
    }

    void init_job_meta_for_start() {
        cur_job_entry_base_N = N_limit;
        cur_job_prev_p_boosted = prev_job_p_boosted ? 1 : 0;
        cur_job_min_epochs = (policy_type == PolicyType::E_BLC && eblc_qos)
            ? (eblc_qos_warm_start ? 1 : (prev_job_p_boosted ? 2 : 3))
            : 0;
        cur_job_p_boost_onset_ep = -1;
        cur_job_max_P_used = turn_P_limit;
    }

    ~Controller(){
        delete scheduler;
        delete rowpolicy;
        delete rowtable;
        delete channel;
        delete refresh;
        for (auto& file : cmd_trace_files)
            file.close();
        cmd_trace_files.clear();
    }

    void finish(long read_req, long dram_cycles) {
      long h_cnt = host_lat_cnt.value();
      long p_cnt = pim_lat_cnt.value();
      read_latency_avg = h_cnt ? read_latency_sum.value() / h_cnt : 0;   // host reads only
      pim_latency_avg = p_cnt ? pim_latency_sum.value() / p_cnt : 0;
      pim_exec_latency_avg = p_cnt ? pim_exec_latency_sum.value() / p_cnt : 0;
      req_queue_length_avg = req_queue_length_sum.value() / dram_cycles;
      read_req_queue_length_avg = read_req_queue_length_sum.value() / dram_cycles;
      write_req_queue_length_avg = write_req_queue_length_sum.value() / dram_cycles;
      if (policy_type == PolicyType::ST_BLC || policy_type == PolicyType::AT_BLC || policy_type == PolicyType::E_BLC) {
          record_host_turn_end();
          record_pim_turn_end();
      }
      if (!N_timeline.empty()) {
          string pol_tag = (policy_type == PolicyType::E_BLC) ? "eblc" : "atblc";
          string fname = pim_results_dir + "/" + pol_tag + "_N_timeline_ch" + to_string(channel->id) + ".csv";
          ofstream n_out(fname);
          if (n_out.is_open()) {
              bool ext_qos_tl = (policy_type == PolicyType::E_BLC && eblc_qos);
              n_out << "cycle,base_N,lent_quota,effective_N,last_epoch_delta,host_util,pim_issued,pim_remaining,elapsed,recent_rate,slack";
              if (ext_qos_tl) {
                  n_out << ",qos_rate,qos_slack_ratio,qos_tier,qos_at_risk";
              }
              if (pim_hetero_log) {
                  n_out << ",job_id,epoch_idx,job_size,target_T,kernel,ema_rate,cum_rate,turn_P,prev_p_boosted,min_epochs";
              }
              n_out << "\n";
              for (const auto& s : N_timeline) {
                  n_out << s.cycle << "," << s.base_N << "," << s.lent_quota << ","
                        << s.effective_N << "," << s.delta << "," << s.host_util << ","
                        << s.pim_issued << "," << s.pim_remaining << "," << s.elapsed << ","
                        << s.recent_rate << "," << s.slack;
                  if (ext_qos_tl) {
                      n_out << "," << s.qos_rate << "," << s.qos_slack_ratio << ","
                            << s.qos_tier << "," << s.qos_at_risk;
                  }
                  if (pim_hetero_log) {
                      n_out << "," << s.job_id << "," << s.epoch_idx << ","
                            << s.job_size << "," << s.job_target_T << ","
                            << PIMRequestGenerator::kernel_name((typename PIMRequestGenerator::PimKernelType)s.kernel_id) << ","
                            << s.ema_rate << "," << s.cum_rate << "," << s.turn_P << ","
                            << s.prev_p_boosted << "," << s.min_epochs;
                  }
                  n_out << "\n";
              }
              n_out.close();
          }
      }
      if (pim_enabled && pim_t0 >= 0) {
          long next_j = (long)pim_jobs_done.value();
          if (pim_streaming && pim_duty_cycle > 0.0 && pim_job_first_sched_clk >= 0) {
              if (!pim_job_seq.empty()) {
                  long s_sched = (pim_job_sched_start_clk >= 0) ? pim_job_sched_start_clk : pim_job_first_sched_clk;
                  for (long j = next_j; ; ++j) {
                      PimJobSpec sp = get_job_spec(j);
                      if (sp.target_T <= 0) break;
                      if (s_sched + sp.target_T <= clk) {
                          long a_start = (j == next_j && !pim_job_paused) ? pim_job_start_clk : -1L;
                          long a_dur = (a_start >= 0) ? max(0L, clk - a_start) : -1L;
                          long s_dur = max(0L, clk - s_sched);
                          if (s_dur > max_job_ticks_val) {
                              max_job_ticks_val = s_dur;
                              pim_max_job_ticks = max_job_ticks_val;
                          }
                          ++pim_missed_jobs;
                          pim_job_log.push_back({ j, 0L, a_start, a_dur, s_sched, clk, s_dur });
                          bool cur_active = (j == next_j);
                          pim_job_meta_log.push_back(PimJobMeta{
                              j, sp.size, sp.target_T, (int)sp.kernel,
                              cur_active ? cur_job_entry_base_N : N_limit,
                              cur_active ? cur_job_prev_p_boosted : (prev_job_p_boosted ? 1 : 0),
                              cur_active ? cur_job_min_epochs : 0,
                              cur_active ? cur_job_p_boost_onset_ep : -1,
                              cur_active ? cur_job_max_P_used : P_limit
                          });
                          long p_j = (long)llround((double)sp.target_T / pim_duty_cycle);
                          if (p_j <= 0) break;
                          s_sched += p_j;
                      } else {
                          break;
                      }
                  }
              } else {
                  long period = (target_time_T > 0)
                      ? (long)llround((double)target_time_T / pim_duty_cycle)
                      : 0L;
                  if (period > 0) {
                      for (long j = next_j; ; ++j) {
                          long s_sched = pim_job_first_sched_clk + j * period;
                          if (target_time_T > 0 && s_sched + target_time_T <= clk) {
                              long a_start = (j == next_j && !pim_job_paused) ? pim_job_start_clk : -1L;
                              long a_dur = (a_start >= 0) ? max(0L, clk - a_start) : -1L;
                              long s_dur = max(0L, clk - s_sched);
                              if (s_dur > max_job_ticks_val) {
                                  max_job_ticks_val = s_dur;
                                  pim_max_job_ticks = max_job_ticks_val;
                              }
                              ++pim_missed_jobs;
                              pim_job_log.push_back({ j, 0L, a_start, a_dur, s_sched, clk, s_dur });
                              bool cur_active = (j == next_j);
                              pim_job_meta_log.push_back(PimJobMeta{
                                  j, total_pim_work, target_time_T, cur_job_kernel_id,
                                  cur_active ? cur_job_entry_base_N : N_limit,
                                  cur_active ? cur_job_prev_p_boosted : (prev_job_p_boosted ? 1 : 0),
                                  cur_active ? cur_job_min_epochs : 0,
                                  cur_active ? cur_job_p_boost_onset_ep : -1,
                                  cur_active ? cur_job_max_P_used : P_limit
                              });
                          } else {
                              break;
                          }
                      }
                  }
              }
          } else if (pim_job_work_completed > 0) {
              long cur_start = (pim_job_start_clk >= 0) ? pim_job_start_clk : pim_t0;
              long cur_sched = (pim_job_sched_start_clk >= 0) ? pim_job_sched_start_clk : cur_start;
              long elapsed_cur = max(0L, clk - cur_sched);
              if (target_time_T > 0 && elapsed_cur > target_time_T) {
                  if (elapsed_cur > max_job_ticks_val) {
                      max_job_ticks_val = elapsed_cur;
                      pim_max_job_ticks = max_job_ticks_val;
                  }
                  ++pim_missed_jobs;
                  pim_job_log.push_back({ next_j, 0L, cur_start, max(0L, clk - cur_start), cur_sched, clk, elapsed_cur });
                  pim_job_meta_log.push_back(PimJobMeta{
                      next_j, total_pim_work, target_time_T, cur_job_kernel_id,
                      cur_job_entry_base_N, cur_job_prev_p_boosted, cur_job_min_epochs,
                      cur_job_p_boost_onset_ep, cur_job_max_P_used
                  });
              }
          }
      }
      if (!pim_job_log.empty()) {
          string jname = pim_results_dir + "/pim_jobs_ch" + to_string(channel->id) + ".csv";
          ofstream j_out(jname);
          if (j_out.is_open()) {
              j_out << "job,completed,start_clk,dur,sched_start,end_clk,sched_dur";
              if (pim_hetero_log) {
                  j_out << ",job_size,target_T,kernel,entry_base_N,prev_p_boosted,min_epochs,p_boost_onset_ep,max_P_used";
              }
              j_out << "\n";
              for (size_t idx = 0; idx < pim_job_log.size(); ++idx) {
                  const auto& entry = pim_job_log[idx];
                  j_out << entry[0] << "," << entry[1] << "," << entry[2] << ","
                        << entry[3] << "," << entry[4] << "," << entry[5] << ","
                        << entry[6];
                  if (pim_hetero_log && idx < pim_job_meta_log.size()) {
                      const auto& m = pim_job_meta_log[idx];
                      j_out << "," << m.job_size << "," << m.target_T << ","
                            << PIMRequestGenerator::kernel_name((typename PIMRequestGenerator::PimKernelType)m.kernel_id) << ","
                            << m.entry_base_N << "," << m.prev_p_boosted_entry << ","
                            << m.min_epochs_entry << "," << m.p_boost_onset_ep << ","
                            << m.max_P_used;
                  }
                  j_out << "\n";
              }
              j_out.close();
          }
      }
      if (pim_enabled && !pim_win_channel_captured) {
          pim_win_channel_captured = true;
          pim_win_host_requests = host_requests_served.value();
          pim_win_host_read_bytes = read_transaction_bytes.value();
          pim_win_host_write_bytes = write_transaction_bytes.value();
          pim_win_prea_count = prea_count.value();
          pim_win_refresh_prea_count = refresh_prea_count.value();
          pim_win_done_dram_cycles = dram_cycles;
      }
      // call finish function of each channel
      channel->finish(dram_cycles);
    }

    /* Member Functions */
    Queue& get_queue(Request::Type type)
    {
        switch (int(type)) {
            case int(Request::Type::READ):
            case int(Request::Type::PIM_READ): return readq;
            case int(Request::Type::WRITE):
            case int(Request::Type::PIM_WRITE): return writeq;
            default: return otherq;
        }
    }

    void prea_bmp_add_host(const Request& r) {
        if (r.is_pim_req()) return;
        int rk = r.addr_vec[int(T::Level::Rank)];
        int bk = r.addr_vec[int(T::Level::Bank)];
        if (rk < 0 || rk >= (int)prea_host_rd_rank_cnt.size()) return;
        if (r.type == Request::Type::READ) prea_host_rd_rank_cnt[rk]++;
        else if (r.type == Request::Type::WRITE) prea_host_wr_rank_cnt[rk]++;
        if (bk >= 0 && bk < (int)prea_host_bank_cnt[rk].size()) {
            if (prea_host_bank_cnt[rk][bk]++ == 0 && bk < 32) {
                prea_host_bank_bmp[rk] |= (1u << bk);
                int bg = max(0, min(3, bk / max(1, (int)prea_host_bank_cnt[rk].size() / 4)));
                prea_host_bg_bmp[rk] |= (1u << bg);
            }
        }
    }

    void prea_bmp_remove_host(const Request& r, Queue* q_ptr) {
        if (r.is_pim_req()) return;
        int rk = r.addr_vec[int(T::Level::Rank)];
        int bk = r.addr_vec[int(T::Level::Bank)];
        if (rk < 0 || rk >= (int)prea_host_rd_rank_cnt.size()) return;
        if (q_ptr == &actq) {
            if (prea_host_actq_cnt[rk] > 0) prea_host_actq_cnt[rk]--;
            return;
        }
        if (q_ptr != &readq && q_ptr != &writeq) return;
        if (r.type == Request::Type::READ && prea_host_rd_rank_cnt[rk] > 0) prea_host_rd_rank_cnt[rk]--;
        else if (r.type == Request::Type::WRITE && prea_host_wr_rank_cnt[rk] > 0) prea_host_wr_rank_cnt[rk]--;
        if (bk >= 0 && bk < (int)prea_host_bank_cnt[rk].size() && prea_host_bank_cnt[rk][bk] > 0) {
            if (--prea_host_bank_cnt[rk][bk] == 0 && bk < 32) {
                prea_host_bank_bmp[rk] &= ~(1u << bk);
                int banks_per_bg = max(1, (int)prea_host_bank_cnt[rk].size() / 4);
                int bg = max(0, min(3, bk / banks_per_bg));
                bool any_bg = false;
                for (int b = bg * banks_per_bg; b < min((int)prea_host_bank_cnt[rk].size(), (bg + 1) * banks_per_bg); ++b) {
                    if (prea_host_bank_cnt[rk][b] > 0) { any_bg = true; break; }
                }
                if (!any_bg) prea_host_bg_bmp[rk] &= ~(1u << bg);
            }
        }
    }

    int get_pim_lookahead_rank() const {
        if (!pim_enabled || pim_job_paused) return -1;
        if (!pim_q.q.empty()) {
            return pim_q.q.front().addr_vec[int(T::Level::Rank)];
        }
        if (pim_gen.has_work()) {
            return pim_gen.current_rank;
        }
        return -1;
    }

    bool enqueue(Request& req)
    {
        Queue& queue = get_queue(req.type);
        if (queue.max == queue.size())
            return false;

        req.arrive = clk;
        queue.q.push_back(req);
        prea_bmp_add_host(req);
        // shortcut for read requests, if a write to same addr exists
        // necessary for coherence
        if (req.type == Request::Type::READ && find_if(writeq.q.begin(), writeq.q.end(),
                [req](Request& wreq){ return req.addr == wreq.addr && req.coreid == wreq.coreid;}) != writeq.q.end()){
            req.depart = clk + 1;
            pending.push_back(req);
            prea_bmp_remove_host(readq.q.back(), &readq);
            readq.q.pop_back();
        }
        return true;
    }

    bool can_enqueue(Request::Type t, unsigned n)
    {
        Queue& queue = get_queue(t);
        return queue.size() + n <= queue.max;
    }

    void record_pim_completion() {
        pim_requests_served++;
        pim_gen.pim_work_completed++;
        pim_job_work_completed++;
        epoch_pim_served++;
        if (pim_job_work_completed >= total_pim_work) {
            long job_start = (pim_job_start_clk >= 0) ? pim_job_start_clk : pim_t0;
            long job_dur = (job_start >= 0) ? max(0L, clk - job_start) : 0L;
            long sched_start = (pim_job_sched_start_clk >= 0) ? pim_job_sched_start_clk : job_start;
            long sched_dur = (sched_start >= 0) ? max(0L, clk - sched_start) : job_dur;
            if (sched_dur > max_job_ticks_val) {
                max_job_ticks_val = sched_dur;
                pim_max_job_ticks = max_job_ticks_val;
            }
            if (target_time_T > 0 && sched_dur > target_time_T) {
                ++pim_missed_jobs;
            }
            if (pim_jobs_done.value() == 0) {
                pim_steady_mean_ticks = sched_dur;
            } else {
                pim_steady_ticks_sum += sched_dur;
                pim_steady_jobs_cnt++;
                pim_steady_mean_ticks = pim_steady_ticks_sum / pim_steady_jobs_cnt;
            }
            if (pim_completed.value() == 0) {
                pim_done_ticks += job_dur;
                ++pim_completed;
                if (!pim_win_channel_captured) {
                    pim_win_channel_captured = true;
                    pim_win_host_requests = host_requests_served.value();
                    pim_win_host_read_bytes = read_transaction_bytes.value();
                    pim_win_host_write_bytes = write_transaction_bytes.value();
                    pim_win_prea_count = prea_count.value();
                    pim_win_refresh_prea_count = refresh_prea_count.value();
                    pim_win_done_dram_cycles = clk - post_warmup_start_clk;
                }
            }
            pim_job_log.push_back({ (long)pim_jobs_done.value(), 1L, job_start, job_dur, sched_start, clk, sched_dur });
            pim_job_meta_log.push_back(PimJobMeta{
                (long)pim_jobs_done.value(), total_pim_work, target_time_T, cur_job_kernel_id,
                cur_job_entry_base_N, cur_job_prev_p_boosted, cur_job_min_epochs,
                cur_job_p_boost_onset_ep, cur_job_max_P_used
            });
            ++pim_jobs_done;
            pim_job_work_completed = 0;
            pim_job_work_issued = 0;
            pim_job_epoch_cnt = 0;
            if (tb_pim_turn) record_pim_turn_end();
            prev_job_p_boosted = cur_job_p_boosted;
            prev_job_boost_mult = max(1, qos_p_boost_mult);
            cur_job_p_boosted = false;
            reset_qos_slack_state();
            if (pim_streaming) {
                long period = (pim_duty_cycle > 0.0 && target_time_T > 0)
                    ? (long)llround((double)target_time_T / pim_duty_cycle)
                    : 0L;
                apply_pim_job_spec((long)pim_jobs_done.value(), true);
                long next_sched_start = (period > 0) ? (sched_start + period) : clk;
                next_pim_job_release_clk = (period > 0) ? max(clk, next_sched_start) : clk;
                pim_job_sched_start_clk = next_sched_start;
                if (next_pim_job_release_clk > clk) {
                    pim_job_paused = true;
                    tb_pim_turn = false;
                    turn_P_limit = P_limit;
                } else {
                    pim_job_paused = false;
                    pim_job_work_generated = 0;
                    pim_job_start_clk = clk;
                    last_ref_epoch = clk;
                    prev_epoch_clk = clk;
                    prev_epoch_pim_issued = 0;
                    last_epoch_delta = 0.0;
                    consecutive_pim = 0;
                    consecutive_host = 0;
                    eblc_elastic_quota = 0;
                    turn_lent_consumed = 0;
                    prea_pim_turn_veto_bursts = 0;
                    prea_host_defer_active = false;
                    prea_host_defer_start_clk = -1;
                    reset_qos_slack_state();
                    if (policy_type == PolicyType::E_BLC && eblc_qos && eblc_qos_warm_start && prev_job_p_boosted) {
                        qos_at_risk = true;
                        qos_slack_tier = -1;
                        qos_p_boost_active = true;
                        qos_p_boost_mult = max(2, prev_job_boost_mult);
                    }
                    if (policy_type == PolicyType::E_BLC && (eblc_qos_warm_start || eblc_decouple_base_n) && !tb_pim_turn) {
                        bool any_host_started = !turn_started_host_lines.empty();
                        if (!any_host_started) {
                            for (const auto& r : actq.q) if (!r.is_pim_req()) { any_host_started = true; break; }
                        }
                        if (!any_host_started) {
                            for (const auto& r : readq.q) if (!r.is_pim_req() && (!r.is_first_command || r.first_cmd_clk >= 0)) { any_host_started = true; break; }
                        }
                        if (!any_host_started) {
                            for (const auto& r : writeq.q) if (!r.is_pim_req() && (!r.is_first_command || r.first_cmd_clk >= 0)) { any_host_started = true; break; }
                        }
                        if (!any_host_started) {
                            record_host_turn_end();
                            tb_pim_turn = true;
                            pim_resume_pending = false;
                            turn_started_host_lines.clear();
                        } else {
                            pim_resume_pending = true;
                        }
                    }
                    turn_P_limit = compute_pim_turn_quota();
                    init_job_meta_for_start();
                    epoch_host_served = 0;
                    epoch_host_budget = 0;
                    epoch_pim_served = 0;
                    epoch_lent_bursts = 0;
                    job_lent_ticks = 0;
                }
            } else {
                pim_job_paused = true;
                tb_pim_turn = false;
            }
        }
    }

    void tick()
    {
        clk++;
        if (warmup_complete && !post_warmup_reset_done) {
            post_warmup_reset_done = true;
            post_warmup_start_clk = clk - 1;
            channel_in_pim_mode = false;
            channel_active_pim_row = -1;
            channel_switch_in_progress = false;
            channel_switch_target_pim = false;
            fill(rank_in_pim_mode.begin(), rank_in_pim_mode.end(), false);
            fill(bg_in_pim_mode.begin(), bg_in_pim_mode.end(), false);
            pim_win_channel_captured = false;
            iso_tgt_channel_captured = false;
            tb_pim_turn = true;
            consecutive_pim = 0;
            consecutive_host = 0;
            eblc_elastic_quota = 0;
            turn_lent_consumed = 0;
            turn_base_N = N_limit;
            turn_P_limit = P_limit;
            epoch_host_served = 0;
            epoch_host_budget = 0;
            epoch_pim_served = 0;
            epoch_lent_bursts = 0;
            job_lent_ticks = 0;
            pim_job_work_completed = 0;
            pim_job_work_generated = 0;
            pim_job_work_issued = 0;
            pim_job_start_clk = clk;
            pim_job_first_sched_clk = clk;
            pim_job_sched_start_clk = clk;
            last_ref_epoch = clk;
            prev_epoch_clk = clk;
            prev_epoch_pim_issued = 0;
            cur_host_turn_bursts = 0;
            cur_host_turn_lines = 0;
            cur_pim_turn_reqs = 0;
            next_pim_job_release_clk = 0;
            pim_job_paused = false;
            pim_resume_pending = false;
            turn_started_host_lines.clear();
            max_job_ticks_val = 0;
            pim_steady_ticks_sum = 0;
            pim_steady_jobs_cnt = 0;
            last_mode_or_pim_prea_clk = -10000;
            prea_pim_turn_veto_bursts = 0;
            prea_host_defer_start_clk = -1;
            prea_host_defer_active = false;
            fill(prea_rank_last_host_act_clk.begin(), prea_rank_last_host_act_clk.end(), -10000L);
            fill(rank_last_prea_clk.begin(), rank_last_prea_clk.end(), -10000L);
            last_epoch_delta = 0.0;
            cur_job_p_boosted = false;
            prev_job_p_boosted = false;
            prev_job_boost_mult = 1;
            pim_job_epoch_cnt = 0;
            reset_qos_slack_state();
            if (pim_enabled && !pim_job_seq.empty()) {
                apply_pim_job_spec(0, true);
            }
            init_job_meta_for_start();
            current_batch_id = 0;
            batch_remaining = 0;
            N_timeline.clear();
            pim_job_log.clear();
            pim_job_meta_log.clear();
        }
        req_queue_length_sum += readq.size() + writeq.size() + pending.size() + pim_q.size();
        read_req_queue_length_sum += readq.size() + pending.size();
        write_req_queue_length_sum += writeq.size();

        /*** 0. PIM request generator (periodic token-style release or single job) ***/
        if (pim_enabled && warmup_complete) {
            if (pim_job_paused && pim_streaming && clk >= next_pim_job_release_clk) {
                pim_job_paused = false;
                pim_job_work_generated = 0;
                pim_job_work_issued = 0;
                pim_job_epoch_cnt = 0;
                pim_job_start_clk = clk;
                last_ref_epoch = clk;
                prev_epoch_clk = clk;
                prev_epoch_pim_issued = 0;
                last_epoch_delta = 0.0;
                reset_qos_slack_state();
                if (policy_type == PolicyType::E_BLC && eblc_qos && eblc_qos_warm_start && prev_job_p_boosted) {
                    qos_at_risk = true;
                    qos_slack_tier = -1;
                    qos_p_boost_active = true;
                    qos_p_boost_mult = max(2, prev_job_boost_mult);
                    turn_P_limit = compute_pim_turn_quota();
                } else {
                    turn_P_limit = P_limit;
                }
                init_job_meta_for_start();
                epoch_host_served = 0;
                epoch_host_budget = 0;
                epoch_pim_served = 0;
                epoch_lent_bursts = 0;
                job_lent_ticks = 0;
                consecutive_pim = 0;
                consecutive_host = 0;
                eblc_elastic_quota = 0;
                turn_lent_consumed = 0;
                prea_pim_turn_veto_bursts = 0;
                prea_host_defer_active = false;
                prea_host_defer_start_clk = -1;
                if (policy_type == PolicyType::ST_BLC || policy_type == PolicyType::AT_BLC || policy_type == PolicyType::E_BLC) {
                    bool any_host_started = !turn_started_host_lines.empty();
                    if (!any_host_started) {
                        for (const auto& r : actq.q) if (!r.is_pim_req()) { any_host_started = true; break; }
                    }
                    if (!any_host_started) {
                        for (const auto& r : readq.q) if (!r.is_pim_req() && (!r.is_first_command || r.first_cmd_clk >= 0)) { any_host_started = true; break; }
                    }
                    if (!any_host_started) {
                        for (const auto& r : writeq.q) if (!r.is_pim_req() && (!r.is_first_command || r.first_cmd_clk >= 0)) { any_host_started = true; break; }
                    }
                    if (!any_host_started) {
                        record_host_turn_end();
                        tb_pim_turn = true;
                        pim_resume_pending = false;
                        turn_started_host_lines.clear();
                    } else {
                        pim_resume_pending = true;
                    }
                }
            }
            if (!pim_job_paused && pim_job_work_generated < total_pim_work && pim_gen.can_issue_micro()) {
                // Shared queue (readq) for FR-FCFS/BATCH (configurable PIM share cap, default 50%); dedicated pim_q for Balancers
                bool is_shared_q = (policy_type == PolicyType::FR_FCFS || policy_type == PolicyType::BATCH);
                Queue& target_q = is_shared_q ? readq : pim_q;
                bool can_push = (target_q.size() < target_q.max);
                if (can_push && is_shared_q) {
                    int pim_in_readq = 0;
                    for (const auto& qr : readq.q) {
                        if (qr.is_pim_req()) pim_in_readq++;
                    }
                    int max_pim_in_readq = (int)llround((double)readq.max * pim_readq_cap);
                    can_push = (pim_in_readq < max_pim_in_readq);
                }
                if (can_push) {
                    if (pim_t0 < 0) {
                        pim_t0 = clk;
                        pim_start_ticks += clk;
                        pim_job_start_clk = clk;
                        last_ref_epoch = clk;
                        prev_epoch_clk = clk;
                        prev_epoch_pim_issued = 0;
                    }
                    Request preq = pim_gen.generate_micro_request(clk);
                    if (pim_gen.kernel_type == PIMRequestGenerator::PimKernelType::GEMV) {
                        preq.type = Request::Type::PIM_READ;
                    }
                    preq.arrive = clk;
                    target_q.q.push_back(preq);
                    pim_job_work_generated++;
                }
            }
        }

        /*** 1. Serve completed reads ***/
        if (pending.size()) {
            Request& req = pending[0];
            if (req.depart <= clk) {
                if (req.depart - req.arrive > 1) { // this request really accessed a row
                  if (req.is_pim_req()) {
                      pim_latency_sum += req.depart - req.arrive;
                      pim_exec_latency_sum += (req.first_cmd_clk >= 0 ? (req.depart - req.first_cmd_clk) : (req.depart - req.arrive));
                      ++pim_lat_cnt;
                  }
                  else { read_latency_sum += req.depart - req.arrive; ++host_lat_cnt; }
                  channel->update_serving_requests(
                      req.addr_vec.data(), -1, clk);
                }
                if (req.is_pim_req()) {
                    record_pim_completion();
                }
                req.callback(req);
                pending.pop_front();
            }
        }

        if (warmup_complete && pim_enabled && pim_t0 >= 0 && !pim_job_paused &&
            (pim_streaming || pim_gen.pim_work_completed < total_pim_work)) {
            if (policy_type == PolicyType::E_BLC && eblc_lending && eblc_decouple_base_n &&
                !tb_pim_turn && eblc_elastic_quota > 0) {
                job_lent_ticks++;
                epoch_lent_ticks++;
            }
            if (pim_jobs_done.value() >= 1) {
                pim_steady_win_dram_cycles++;
            }
        }
        if (warmup_complete) {
            long pw_cyc = clk - post_warmup_start_clk;
            if (target_time_T > 0 && !iso_tgt_channel_captured && pw_cyc >= target_time_T) {
                iso_tgt_channel_captured = true;
                iso_tgt_host_read_bytes = read_transaction_bytes.value();
                iso_tgt_host_write_bytes = write_transaction_bytes.value();
                iso_tgt_host_requests = host_requests_served.value();
                iso_tgt_prea_count = prea_count.value();
            }
            if (pw_cyc > 0 && pw_cyc <= 8000000 && (pw_cyc % 50000) == 0) {
                size_t idx = (size_t)(pw_cyc / 50000) - 1;
                if (idx < win_chk_host_bytes.size()) {
                    *(win_chk_host_bytes[idx]) = read_transaction_bytes.value() + write_transaction_bytes.value();
                }
            }
        }

        /*** 2. Refresh scheduler & AT-BLC epoch ***/
        refresh->tick_ref();

        if (warmup_complete && (policy_type == PolicyType::AT_BLC || policy_type == PolicyType::E_BLC) &&
            !pim_job_paused && (pim_streaming || pim_gen.pim_work_completed < total_pim_work)) {
            if (pim_job_start_clk < 0) {
                pim_job_start_clk = clk;
                last_ref_epoch = clk;
            }
            if (clk - last_ref_epoch >= ref_interval) {
                long prev_t = (prev_epoch_clk >= 0) ? prev_epoch_clk : pim_job_start_clk;
                long epoch_dt = max(1L, clk - prev_t);
                last_ref_epoch = clk;
                long elapsed_in_job = max(1L, clk - pim_job_start_clk);
                if (effective_target_T > 0 && total_pim_work > 0) {
                    pim_job_epoch_cnt++;
                    // ComPASS Sec 5.4 Eq. (1)-(2): current job issued progress rate vs target rate (0.90*T)
                    double current_rate = (double)pim_job_work_issued / (double)elapsed_in_job;
                    double expected_rate = (double)total_pim_work / (double)effective_target_T;
                    double delta = (expected_rate > 0.0) ? ((current_rate - expected_rate) / expected_rate) : 1.0;
                    last_epoch_delta = delta;

                    long cur_turn_base = (policy_type == PolicyType::E_BLC && eblc_lending)
                        ? (long)min((int)consecutive_host, turn_base_N)
                        : (long)consecutive_host;
                    long active_budget = epoch_host_budget + (tb_pim_turn ? 0L : cur_turn_base);
                    double host_util = (double)epoch_host_served / (double)max(1L, active_budget);
                    int last_epoch_lent = epoch_lent_bursts;
                    long cur_epoch_lent_ticks = epoch_lent_ticks;
                    int prev_N_before_update = N_limit;
                    epoch_host_served = 0;
                    epoch_host_budget = 0;
                    epoch_pim_served = 0;
                    epoch_lent_bursts = 0;
                    epoch_lent_ticks = 0;

                    // Hardware-simple slack predictor: issued PIM requests, remaining work, recent service rate
                    long pim_rem = max(0L, total_pim_work - pim_job_work_issued);
                    long d_issued = max(0L, pim_job_work_issued - prev_epoch_pim_issued);
                    double recent_rate = (double)d_issued / (double)epoch_dt;
                    double fallback_ticks_per_req = (effective_target_T > 0 && total_pim_work > 0)
                        ? ((double)effective_target_T / (double)total_pim_work)
                        : 10.68;
                    long log_elapsed = elapsed_in_job;
                    double log_slack = 0.0;
                    double log_qos_rate = recent_rate;
                    double log_slack_ratio = 0.0;

                    if (policy_type == PolicyType::E_BLC && eblc_qos) {
                        long sched_ref = (pim_job_sched_start_clk >= 0) ? pim_job_sched_start_clk : pim_job_start_clk;
                        log_elapsed = max(1L, clk - sched_ref);
                        qos_epoch_cnt++;
                        double fallback_rate = 1.0 / max(1e-9, fallback_ticks_per_req);
                        if (!qos_rate_valid) {
                            if (d_issued > 0) {
                                qos_smoothed_rate = recent_rate;
                                qos_rate_valid = true;
                            } else {
                                qos_smoothed_rate = fallback_rate;
                            }
                        } else {
                            // Hardware-friendly EMA over recent epoch service rate (default alpha = 0.25, 2-bit shift/add)
                            qos_smoothed_rate = qos_ema_alpha * recent_rate + (1.0 - qos_ema_alpha) * qos_smoothed_rate;
                        }
                        double cum_rate = (pim_job_work_issued > 0) ? ((double)pim_job_work_issued / (double)log_elapsed) : fallback_rate;
                        log_qos_rate = max(0.5 * qos_smoothed_rate + 0.5 * cum_rate, 1e-6);
                        double predicted_rem = (pim_rem > 0) ? ((double)pim_rem / log_qos_rate) : 0.0;
                        double predicted_comp = (double)log_elapsed + predicted_rem;
                        log_slack = (target_time_T > 0) ? ((double)target_time_T - predicted_comp) : 0.0;
                        log_slack_ratio = (target_time_T > 0) ? (log_slack / (double)target_time_T) : 0.0;
                        double prev_sr = last_qos_slack_ratio;
                        last_qos_slack = log_slack;
                        last_qos_slack_ratio = log_slack_ratio;
                        double sr_trend = (qos_epoch_cnt >= 2) ? (log_slack_ratio - prev_sr) : 0.0;

                        bool was_at_risk = qos_at_risk;
                        if (target_time_T <= 0) {
                            qos_at_risk = false;
                            qos_slack_tier = 0;
                        } else if (qos_at_risk) {
                            if (log_slack_ratio >= qos_thresh_recover) {
                                qos_at_risk = false;
                                qos_slack_tier = (log_slack_ratio >= qos_thresh_high) ? 1 : 0;
                            } else {
                                qos_slack_tier = -1;
                            }
                        } else if ((qos_epoch_cnt >= 2 && log_slack_ratio <= qos_thresh_low) ||
                                   (eblc_qos_warm_start && qos_epoch_cnt == 1 && log_slack_ratio <= -0.02)) {
                            qos_at_risk = true;
                            qos_slack_tier = -1;
                        } else if (qos_slack_tier == 1) {
                            if (log_slack_ratio < qos_thresh_high_exit) {
                                qos_slack_tier = 0;
                            }
                        } else {
                            if (log_slack_ratio >= qos_thresh_high) {
                                qos_slack_tier = 1;
                            }
                        }

                        long base_epoch_dt = max(1L, epoch_dt - cur_epoch_lent_ticks);
                        double base_recent_rate = (double)d_issued / (double)base_epoch_dt;
                        if (!base_qos_rate_valid) {
                            if (d_issued > 0) {
                                base_qos_smoothed_rate = base_recent_rate;
                                base_qos_rate_valid = true;
                            } else {
                                base_qos_smoothed_rate = fallback_rate;
                            }
                        } else {
                            base_qos_smoothed_rate = qos_ema_alpha * base_recent_rate + (1.0 - qos_ema_alpha) * base_qos_smoothed_rate;
                        }
                        double base_slack_ratio = log_slack_ratio;
                        if (eblc_decouple_base_n && eblc_lending && job_lent_ticks > 0 && target_time_T > 0) {
                            long base_log_elapsed = max(1L, log_elapsed - job_lent_ticks);
                            double base_cum_rate = (pim_job_work_issued > 0) ? ((double)pim_job_work_issued / (double)base_log_elapsed) : fallback_rate;
                            double base_rate_eff = max(0.5 * base_qos_smoothed_rate + 0.5 * base_cum_rate, 1e-6);
                            double base_pred_comp = (double)base_log_elapsed + ((pim_rem > 0) ? ((double)pim_rem / base_rate_eff) : 0.0);
                            base_slack_ratio = ((double)target_time_T - base_pred_comp) / (double)target_time_T;
                        }
                        double prev_bsr = prev_base_slack_ratio;
                        prev_base_slack_ratio = base_slack_ratio;
                        double base_sr_trend = (qos_epoch_cnt >= 2) ? (base_slack_ratio - prev_bsr) : 0.0;
                        double eff_sr_trend = (eblc_decouple_base_n && eblc_lending) ? base_sr_trend : sr_trend;
                        double eff_pullback_sr = (eblc_decouple_base_n && eblc_lending) ? base_slack_ratio : log_slack_ratio;

                        // Slack-driven PD-damped host quota control
                        if (target_time_T > 0) {
                            if (qos_at_risk) {
                                ++eblc_qos_at_risk_epochs;
                                if (!was_at_risk) {
                                    N_limit = max(N_min, min(N_limit / 2, N_limit - 2 * blc_step));
                                } else {
                                    N_limit = max(N_min, N_limit - 2 * blc_step);
                                }
                            } else if (qos_slack_tier >= 1) {
                                // Allow extra host service only while slack is not actively eroding
                                if (host_util > 0.50 && sr_trend >= -0.004) {
                                    N_limit = min(N_max, N_limit + blc_step);
                                } else if (eff_sr_trend < -0.020) {
                                    N_limit = max(N_min, N_limit - blc_step);
                                }
                            } else if (eff_pullback_sr < qos_thresh_recover || eff_sr_trend < -0.015) {
                                N_limit = max(N_min, N_limit - blc_step);
                            }
                            int min_epochs = eblc_qos_warm_start ? 1 : (prev_job_p_boosted ? 2 : 3);
                            double p_trig_thresh = (eblc_qos_max_p_mult >= 4) ? -0.005 : -0.02;
                            if (!qos_at_risk) {
                                qos_p_boost_active = false;
                                qos_p_boost_mult = 1;
                            } else if (qos_epoch_cnt >= min_epochs && N_limit <= N_min && log_slack_ratio < p_trig_thresh) {
                                if (eblc_qos_max_p_mult >= 4 && (log_slack_ratio < -0.02 || qos_p_boost_mult >= 4)) {
                                    qos_p_boost_mult = 4;
                                } else {
                                    qos_p_boost_mult = max(2, qos_p_boost_mult);
                                }
                                qos_p_boost_active = true;
                                if (cur_job_p_boost_onset_ep < 0) {
                                    cur_job_p_boost_onset_ep = pim_job_epoch_cnt;
                                }
                            }
                        }
                    } else {
                        double base_delta = delta;
                        if (policy_type == PolicyType::E_BLC && eblc_lending && eblc_decouple_base_n && job_lent_ticks > 0 && delta >= -0.04) {
                            long base_elapsed = max(1L, elapsed_in_job - job_lent_ticks);
                            double base_rate = (double)pim_job_work_issued / (double)base_elapsed;
                            base_delta = (expected_rate > 0.0) ? ((base_rate - expected_rate) / expected_rate) : 1.0;
                        }
                        if (delta > blc_lambda && host_util > 0.50) {
                            N_limit = min(N_max, N_limit + blc_step);
                        } else if (base_delta < -blc_lambda || delta < -0.04) {
                            N_limit = max(N_min, N_limit - blc_step);
                        }
                        double predicted_rem = (recent_rate > 1e-9) ? ((double)pim_rem / recent_rate) : ((double)pim_rem * fallback_ticks_per_req);
                        double predicted_comp = (double)elapsed_in_job + predicted_rem;
                        log_slack = (target_time_T > 0) ? ((double)target_time_T - predicted_comp) : 0.0;
                    }

                    if (policy_type == PolicyType::E_BLC && eblc_lending && eblc_adaptive_lending) {
                        bool n_dropped = (N_limit < prev_N_before_update);
                        double d_trend = delta - prev_epoch_delta_lend;
                        if (eblc_qos) {
                            if (last_epoch_lent > 0 && (n_dropped || qos_at_risk || qos_slack_tier < 1 || delta <= blc_lambda)) {
                                lend_cooldown_epochs = 2;
                            }
                            if (lend_cooldown_epochs > 0) {
                                lend_cooldown_epochs--;
                                adaptive_epoch_lend = 0;
                            } else if (target_time_T <= 0 || qos_at_risk || qos_epoch_cnt < 3 || qos_slack_tier < 1 || host_util <= 0.50 || n_dropped || delta <= blc_lambda) {
                                adaptive_epoch_lend = 0;
                            } else if ((log_slack_ratio >= 0.12 || (log_slack_ratio >= qos_thresh_high && N_limit >= N_max - blc_step)) && host_util > 0.70) {
                                adaptive_epoch_lend = 64;
                            } else {
                                adaptive_epoch_lend = 32;
                            }
                        } else {
                            if (last_epoch_lent > 0 && (n_dropped || delta <= blc_lambda || d_trend < -0.005)) {
                                lend_cooldown_epochs = 2;
                            }
                            if (lend_cooldown_epochs > 0) {
                                lend_cooldown_epochs--;
                                adaptive_epoch_lend = 0;
                            } else if (n_dropped || delta <= blc_lambda || host_util <= 0.50) {
                                adaptive_epoch_lend = 0;
                            } else if (((delta >= 0.025 && d_trend >= -0.002) || (N_limit >= N_max - blc_step && delta > blc_lambda && d_trend >= 0.0)) && host_util > 0.65) {
                                adaptive_epoch_lend = 64;
                            } else {
                                adaptive_epoch_lend = 32;
                            }
                        }
                        if (adaptive_epoch_lend == 64) ++eblc_adapt_lend_64_epochs;
                        else if (adaptive_epoch_lend == 32) ++eblc_adapt_lend_32_epochs;
                        else ++eblc_adapt_lend_0_epochs;
                        prev_epoch_delta_lend = delta;
                    }

                    prev_epoch_clk = clk;
                    prev_epoch_pim_issued = pim_job_work_issued;

                    int eff_N_now = compute_host_turn_quota();
                    int lent_now = (policy_type == PolicyType::E_BLC && eblc_lending && !(eblc_qos && qos_at_risk)) ? eblc_elastic_quota : 0;
                    int turn_P_now = compute_pim_turn_quota();
                    cur_job_max_P_used = max(cur_job_max_P_used, turn_P_now);
                    long cum_elapsed_now = (policy_type == PolicyType::E_BLC && eblc_qos) ? log_elapsed : elapsed_in_job;
                    double cum_rate_now = (pim_job_work_issued > 0)
                        ? ((double)pim_job_work_issued / (double)max(1L, cum_elapsed_now))
                        : (1.0 / max(1e-9, fallback_ticks_per_req));
                    int min_ep_now = (policy_type == PolicyType::E_BLC && eblc_qos)
                        ? (eblc_qos_warm_start ? 1 : (prev_job_p_boosted ? 2 : 3))
                        : 0;
                    N_timeline.push_back(TimelineSample{
                        clk, N_limit, lent_now, eff_N_now,
                        delta, host_util, pim_job_work_issued, pim_rem, log_elapsed, recent_rate, log_slack,
                        log_qos_rate, log_slack_ratio, qos_slack_tier, qos_at_risk ? 1 : 0,
                        (long)pim_jobs_done.value(), pim_job_epoch_cnt, total_pim_work, target_time_T, cur_job_kernel_id,
                        qos_smoothed_rate, cum_rate_now, turn_P_now, prev_job_p_boosted ? 1 : 0, min_ep_now
                    });
                }
            }
        }

        /*** 3. Should we schedule writes? ***/
        if (!write_mode) {
            // yes -- write queue is almost full or read queue is empty
            if (writeq.size() > int(wr_high_watermark * writeq.max) || readq.size() == 0)
                write_mode = true;
        }
        else {
            // no -- write queue is almost empty and read queue is not empty
            if (writeq.size() < int(wr_low_watermark * writeq.max) && readq.size() != 0)
                write_mode = false;
        }

        /*** 4. Find the best command to schedule, if any ***/
        Queue* queue = nullptr;
        typename T::Command cmd;
        list<Request>::iterator req;
        bool is_valid_req = false;

        // otherq (refresh, etc) has highest priority
        if (otherq.size()) {
            req = scheduler->get_head(otherq.q);
            if (req != otherq.q.end()) {
                cmd = get_first_cmd(req);
                if (is_ready(cmd, req->addr_vec)) {
                    queue = &otherq;
                    is_valid_req = true;
                }
            }
        }

        // actq has second priority
        if (!is_valid_req && actq.size()) {
            list<Request>::iterator act_req;
            typename T::Command act_cmd;
            if (find_best_req(&actq, act_req, act_cmd)) {
                queue = &actq;
                req = act_req;
                cmd = act_cmd;
                is_valid_req = true;
            }
        }

        // Scheduling policies (force identical FR-FCFS host-only state during warmup):
        prune_started_host_lines();
        bool is_blp_bypass_cmd = false;
        bool dbg_qos_blp_gated = false;
        bool dbg_turn_draining = false;
        if (!is_valid_req) {
            Queue* hostq = !write_mode ? &readq : &writeq;
            Queue* altq = (hostq == &readq) ? &writeq : &readq;
            auto has_started_host_in_q = [&](Queue* q) {
                for (const auto& r : q->q) {
                    if (!r.is_pim_req() && is_started_or_paired(r)) return true;
                }
                return false;
            };
            auto has_started_host_any = [&]() {
                for (const auto& r : actq.q) {
                    if (!r.is_pim_req()) return true;
                }
                return has_started_host_in_q(&readq) || has_started_host_in_q(&writeq);
            };
            auto has_started_pim_in_q = [&](Queue* q) {
                for (const auto& r : q->q) {
                    if (r.is_pim_req() && (!r.is_first_command || r.first_cmd_clk >= 0)) return true;
                }
                return false;
            };
            auto has_started_pim_any = [&]() {
                for (const auto& r : actq.q) {
                    if (r.is_pim_req()) return true;
                }
                return has_started_pim_in_q(&pim_q);
            };
            auto count_host_in_flight = [&]() {
                // Count in-flight/paired 32B host bursts so (consecutive_host + in_flight_host) aligns 1:1 with P_limit bursts
                int cnt = 0;
                for (const auto& r : readq.q) {
                    if (!r.is_pim_req() && !r.is_blp_bypass && is_started_or_paired(r)) cnt++;
                }
                for (const auto& r : writeq.q) {
                    if (!r.is_pim_req() && !r.is_blp_bypass && is_started_or_paired(r)) cnt++;
                }
                for (const auto& r : actq.q) {
                    if (!r.is_pim_req() && !r.is_blp_bypass) cnt++;
                }
                return cnt;
            };
            auto ready_host_rank_mask = [&](Queue* q, bool allow_sw) {
                unsigned int mask = 0;
                for (const auto& r : actq.q) {
                    if (!r.is_pim_req()) {
                        int r_id = r.addr_vec[int(T::Level::Rank)];
                        if (r_id >= 0 && r_id < 32) mask |= (1u << r_id);
                    }
                }
                if (q && !q->q.empty()) {
                    for (auto it = q->q.begin(); it != q->q.end(); ++it) {
                        if (it->is_pim_req()) continue;
                        if (!allow_sw && (needs_mode_switch_prea(*it) || needs_pim_row_switch_prea(*it))) continue;
                        typename T::Command hc = T::Command::MAX;
                        bool hhit = false;
                        if (get_mode_aware_cmd(it, hc, hhit)) {
                            int r_id = it->addr_vec[int(T::Level::Rank)];
                            if (r_id >= 0 && r_id < 32) mask |= (1u << r_id);
                        }
                    }
                }
                return mask;
            };
            auto has_pending_same_mode_host = [&](Queue* q) {
                if (q) {
                    for (const auto& r : q->q) {
                        if (!r.is_pim_req() && !needs_mode_switch_prea(r) && !needs_pim_row_switch_prea(r)) return true;
                    }
                }
                for (const auto& r : actq.q) {
                    if (!r.is_pim_req()) return true;
                }
                return false;
            };
            auto count_pim_in_flight = [&]() {
                int cnt = 0;
                for (const auto& r : pim_q.q) {
                    if (r.is_pim_req() && (!r.is_first_command || r.first_cmd_clk >= 0)) cnt++;
                }
                for (const auto& r : actq.q) {
                    if (r.is_pim_req()) cnt++;
                }
                return cnt;
            };

            if (!warmup_complete || policy_type == PolicyType::FR_FCFS) {
                // Pure standard FR-FCFS (with writeq rank protection only when draining writeq alongside PIM)
                list<Request>::iterator best_r;
                typename T::Command best_c;
                if (find_best_req(hostq, best_r, best_c, false, -1L)) {
                    queue = hostq; req = best_r; cmd = best_c; is_valid_req = true;
                } else if (warmup_complete && write_mode && pim_enabled &&
                           find_best_pim_req(&readq, best_r, best_c,
                                             (!pim_scope_per_rank && !channel_switch_in_progress && !writeq.q.empty()) ? ~0u : queue_rank_mask(&writeq))) {
                    queue = &readq; req = best_r; cmd = best_c; is_valid_req = true;
                }
            }
            else if (policy_type == PolicyType::BATCH) {
                // Batch (PAR-BS): form batches in arrival order over readq; no artificial age-cap ping-pong;
                // block non-batch PREAs on active batch ranks.
                int active_in_readq = 0;
                unsigned int active_batch_ranks = 0;
                for (const auto& r : readq.q) {
                    if (current_batch_id > 0 && r.batch_id == current_batch_id) {
                        active_in_readq++;
                        int r_id = r.addr_vec[int(T::Level::Rank)];
                        if (r_id >= 0 && r_id < 32) active_batch_ranks |= (1u << r_id);
                    }
                }
                batch_remaining = active_in_readq;

                if (!write_mode && batch_remaining <= 0 && !readq.q.empty()) {
                    current_batch_id++;
                    batch_remaining = 0;
                    active_batch_ranks = 0;
                    for (auto& r : readq.q) {
                        if (batch_remaining >= batch_size) break;
                        r.batch_id = current_batch_id;
                        batch_remaining++;
                        int r_id = r.addr_vec[int(T::Level::Rank)];
                        if (r_id >= 0 && r_id < 32) active_batch_ranks |= (1u << r_id);
                    }
                }

                // Look for ready requests with r.batch_id == current_batch_id (FR-FCFS within batch)
                list<Request>::iterator best_batch_req = hostq->q.end();
                typename T::Command best_batch_cmd = T::Command::MAX;
                bool best_is_hit = false;

                if (hostq == &readq && batch_remaining > 0) {
                    for (auto it = readq.q.begin(); it != readq.q.end(); ++it) {
                        if (current_batch_id <= 0 || it->batch_id != current_batch_id) continue;
                        typename T::Command c = T::Command::MAX;
                        bool hit = false;
                        if (get_mode_aware_cmd(it, c, hit)) {
                            if (best_batch_req == readq.q.end() || (hit && !best_is_hit) || ((hit == best_is_hit) && it->arrive < best_batch_req->arrive)) {
                                best_batch_req = it;
                                best_batch_cmd = c;
                                best_is_hit = hit;
                            }
                        }
                    }
                }

                if (best_batch_req != hostq->q.end()) {
                    queue = hostq;
                    req = best_batch_req;
                    cmd = best_batch_cmd;
                    is_valid_req = true;
                } else {
                    // Work-conserving PAR-BS fallback: non-batch requests on readq cannot PREA-wipe active batch ranks;
                    // write_mode drains writes on writeq cleanly.
                    list<Request>::iterator best_r;
                    typename T::Command best_c;
                    if (!write_mode) {
                        if (find_safe_no_prea_req(hostq, best_r, best_c, false, -1, active_batch_ranks)) {
                            queue = hostq; req = best_r; cmd = best_c; is_valid_req = true;
                        }
                    } else {
                        if (find_best_req(hostq, best_r, best_c, false, -1L)) {
                            queue = hostq; req = best_r; cmd = best_c; is_valid_req = true;
                        } else if (pim_enabled &&
                                   find_best_pim_req(&readq, best_r, best_c,
                                                     (!pim_scope_per_rank && !channel_switch_in_progress && (!writeq.q.empty() || active_batch_ranks))
                                                         ? ~0u
                                                         : (queue_rank_mask(&writeq) | active_batch_ranks))) {
                            queue = &readq; req = best_r; cmd = best_c; is_valid_req = true;
                        }
                    }
                }
            }
            else { // ST_BLC, AT_BLC, and E_BLC (unified BLC core; E_BLC with all flags off is identical to AT_BLC)
                bool enable_lending = (policy_type == PolicyType::E_BLC && eblc_lending);
                bool enable_blp = (policy_type == PolicyType::E_BLC && eblc_blp && pim_scope_per_rank);
                bool protect_actq = cfg_protect_actq_banks || enable_blp;
                bool enable_qos = (policy_type == PolicyType::E_BLC && eblc_qos);
                bool enable_prea_look = (policy_type == PolicyType::E_BLC && eblc_prea_look);
                int pim_quota = tb_pim_turn ? turn_P_limit : compute_pim_turn_quota();
                bool host_started = has_started_host_any();
                bool pim_started = has_started_pim_any();
                bool pim_idle = pim_job_paused || (!pim_streaming && pim_gen.pim_work_completed >= total_pim_work && !pim_started);
                bool all_host_empty = (readq.q.empty() && writeq.q.empty() && !host_started);

                if (pim_idle) {
                    if (tb_pim_turn) record_pim_turn_end();
                    else record_host_turn_end();
                    tb_pim_turn = false;
                    consecutive_host = 0;
                    eblc_elastic_quota = 0;
                    turn_lent_consumed = 0;
                    turn_base_N = N_limit;
                    turn_P_limit = compute_pim_turn_quota();
                    turn_started_host_lines.clear();
                } else if (tb_pim_turn) {
                    bool pim_empty = pim_q.q.empty() && !pim_started;
                    bool pim_limit_reached = (consecutive_pim >= pim_quota && !pim_started);
                    bool pim_row_conflict = false;
                    if (!pim_q.q.empty() && !pim_started) {
                        auto head = pim_q.q.begin();
                        if (!needs_mode_switch_prea(*head) && !needs_pim_row_switch_prea(*head) && !is_row_hit(head) && is_row_open(head)) {
                            pim_row_conflict = true;
                        }
                    }
                    if (pim_empty || pim_limit_reached || pim_row_conflict) {
                        record_pim_turn_end();
                        tb_pim_turn = false;
                        consecutive_host = 0;
                        turn_base_N = compute_host_base_quota();
                        turn_lent_consumed = 0;
                        turn_started_host_lines.clear();
                        eblc_elastic_quota = 0;
                    }
                } else {
                    if ((enable_lending || enable_blp || enable_qos) && eblc_elastic_quota == 0) {
                        turn_base_N = enable_qos
                            ? max(compute_host_base_quota(), min((int)consecutive_host + count_host_in_flight(), N_max))
                            : compute_host_base_quota();
                    }
                    int host_quota_now = compute_host_turn_quota();
                    if ((pim_resume_pending && !host_started) || all_host_empty) {
                        record_host_turn_end();
                        tb_pim_turn = true;
                        pim_resume_pending = false;
                        consecutive_pim = 0;
                        prea_pim_turn_veto_bursts = 0;
                        prea_host_defer_active = false;
                        prea_host_defer_start_clk = -1;
                        turn_P_limit = compute_pim_turn_quota();
                        if (enable_qos && turn_P_limit > P_limit) cur_job_p_boosted = true;
                        pim_quota = turn_P_limit;
                        int base_budget_q = enable_lending ? compute_host_base_quota() : host_quota_now;
                        epoch_host_budget += enable_qos
                            ? max(base_budget_q, max(0, (int)consecutive_host - turn_lent_consumed))
                            : base_budget_q;
                        eblc_elastic_quota = 0;
                        turn_lent_consumed = 0;
                        turn_started_host_lines.clear();
                    } else if (consecutive_host >= host_quota_now && !host_started) {
                        const int lend_step = 2; // full 64B cache line (2 x 32B bursts) to stay paired with draining_host
                        bool enable_adaptive = (enable_lending && eblc_adaptive_lending);
                        int epoch_lend_cap_now = enable_adaptive ? adaptive_epoch_lend : eblc_max_epoch_lend;
                        bool lend_cond = enable_qos
                            ? (enable_adaptive
                                ? (qos_slack_tier >= 1 && !qos_at_risk && epoch_lend_cap_now > 0 && last_epoch_delta > blc_lambda)
                                : (qos_slack_tier >= 1 && !qos_at_risk && last_epoch_delta > blc_lambda))
                            : (enable_adaptive
                                ? (epoch_lend_cap_now > 0 && last_epoch_delta > blc_lambda)
                                : (last_epoch_delta > blc_lambda));
                        bool has_lend_hit = enable_lending &&
                            eblc_elastic_quota + lend_step <= eblc_max_turn_lend &&
                            epoch_lent_bursts + lend_step <= epoch_lend_cap_now &&
                            host_quota_now + lend_step <= N_max &&
                            (has_same_mode_hit_in_q(hostq) || (hostq->q.empty() && has_same_mode_hit_in_q(altq)));
                        if (has_lend_hit && lend_cond) {
                            eblc_elastic_quota += lend_step;
                            epoch_lent_bursts += lend_step;
                            eblc_quota_lends++;
                            eblc_lent_granted_bursts += lend_step;
                        } else {
                            if (has_lend_hit && enable_qos && !lend_cond) {
                                ++eblc_qos_blocked_lends;
                            }
                            record_host_turn_end();
                            tb_pim_turn = true;
                            pim_resume_pending = false;
                            consecutive_pim = 0;
                            prea_pim_turn_veto_bursts = 0;
                            prea_host_defer_active = false;
                            prea_host_defer_start_clk = -1;
                            turn_P_limit = compute_pim_turn_quota();
                            if (enable_qos && turn_P_limit > P_limit) cur_job_p_boosted = true;
                            pim_quota = turn_P_limit;
                            int base_budget_q = enable_lending ? compute_host_base_quota() : host_quota_now;
                            epoch_host_budget += enable_qos
                                ? max(base_budget_q, max(0, (int)consecutive_host - turn_lent_consumed))
                                : base_budget_q;
                            eblc_elastic_quota = 0;
                            turn_lent_consumed = 0;
                            turn_started_host_lines.clear();
                        }
                    }
                }

                int host_quota = compute_host_turn_quota();
                int in_flight_host = count_host_in_flight();
                int in_flight_pim = count_pim_in_flight();
                bool draining_host = (!pim_idle && !tb_pim_turn && host_started &&
                                      (pim_resume_pending || (consecutive_host + in_flight_host >= host_quota) || all_host_empty));
                bool draining_pim = (tb_pim_turn && pim_started && (consecutive_pim + in_flight_pim >= pim_quota));
                dbg_turn_draining = (draining_host || draining_pim);
                list<Request>::iterator host_req, pim_req;
                typename T::Command host_cmd, pim_cmd;

                if (tb_pim_turn) {
                    bool pim_cand_ready = (pim_enabled && find_best_req(&pim_q, pim_req, pim_cmd, true, -1, 0, draining_pim));
                    if (pim_cand_ready) {
                        bool p_hit = (pim_cmd != get_prea_cmd<T>()) && !needs_mode_switch_prea(*pim_req) &&
                                     !needs_pim_row_switch_prea(*pim_req) && is_row_hit(pim_req);
                        bool pim_sw_host_rank = enable_prea_look && pim_scope_per_rank && !draining_pim &&
                                                (pim_cmd == get_prea_cmd<T>()) && needs_mode_switch_prea(*pim_req);
                        bool vetoed_for_host_hit = false;
                        if (pim_sw_host_rank && !qos_at_risk && prea_pim_turn_veto_bursts < prea_look_max_pim_veto) {
                            int prk = pim_req->addr_vec[int(T::Level::Rank)];
                            if (prk >= 0 && prk < (int)prea_host_bank_bmp.size() && prea_host_bank_bmp[prk] != 0 &&
                                find_safe_no_prea_req(&readq, host_req, host_cmd, true, -1, 0, true, true, (1u << prk))) {
                                queue = &readq; req = host_req; cmd = host_cmd; is_valid_req = true;
                                is_blp_bypass_cmd = true;
                                vetoed_for_host_hit = true;
                                prea_pim_turn_veto_bursts++;
                                ++eblc_prea_vetoes;
                                ++eblc_prea_delayed_cycles;
                            }
                        }
                        if (!vetoed_for_host_hit && (draining_pim || p_hit || !has_same_mode_hit_in_q(&pim_q))) {
                            queue = &pim_q; req = pim_req; cmd = pim_cmd; is_valid_req = true;
                        }
                    }
                    // Zero-cost open-row Host RD drain during mandatory nRAS pre-PREA wait on the target PIM rank
                    if (!is_valid_req && enable_prea_look && !(enable_qos && qos_at_risk) &&
                        pim_enabled && pim_scope_per_rank && !draining_pim && !pim_q.q.empty()) {
                        const Request& pf = pim_q.q.front();
                        int prk = pf.addr_vec[int(T::Level::Rank)];
                        if (prk >= 0 && prk < (int)rank_in_pim_mode.size() && !rank_in_pim_mode[prk] &&
                            !rank_has_actq(prk) && prea_host_bank_bmp[prk] != 0) {
                            long ras_done = prea_rank_last_host_act_clk[prk] + (long)get_ras_ticks<T>(channel->spec);
                            if (clk + (long)get_rd_prea_ticks<T>(channel->spec) <= ras_done &&
                                find_safe_no_prea_req(&readq, host_req, host_cmd, true, -1, 0, true, true, (1u << prk))) {
                                queue = &readq; req = host_req; cmd = host_cmd; is_valid_req = true;
                                is_blp_bypass_cmd = true;
                                ++eblc_prea_overlap_reqs;
                            }
                        }
                    }
                    if (!is_valid_req && enable_blp && !draining_pim) {
                        unsigned int pim_mask = pim_active_rank_mask();
                        if (enable_qos && qos_at_risk) {
                            if (find_safe_no_prea_req(&readq, host_req, host_cmd, !pim_scope_per_rank, -1, pim_mask, true)) {
                                ++eblc_qos_blocked_blp_cycles;
                                dbg_qos_blp_gated = true;
                            }
                        } else if (find_safe_no_prea_req(&readq, host_req, host_cmd, !pim_scope_per_rank, -1, pim_mask, true)) {
                            queue = &readq; req = host_req; cmd = host_cmd; is_valid_req = true;
                            is_blp_bypass_cmd = true;
                        }
                    }
                } else {
                    int rem_host = host_quota - (consecutive_host + in_flight_host);
                    bool pref_same = (!pim_idle && rem_host <= 4);
                    bool eff_pref_same = (enable_prea_look && prea_look_max_age > 1) ? !pim_idle : pref_same;
                    bool allow_sw_hostq = pim_idle || !(pref_same && has_pending_same_mode_host(hostq));
                    bool allow_sw_altq = pim_idle || !(pref_same && has_pending_same_mode_host(altq));
                    unsigned int block_pim_mask = 0;
                    unsigned int cool_pim_mask = 0;
                    bool tail_yield_veto = false;
                    bool sibling_defer_veto = false;
                    if (enable_prea_look && !pim_idle && pim_scope_per_rank && !host_started) {
                        int pim_next_r = get_pim_lookahead_rank();
                        if (pim_next_r >= 0 && pim_next_r < (int)rank_in_pim_mode.size()) {
                            unsigned int pnext_bit = (1u << pim_next_r);
                            bool host_is_wr = (hostq == &writeq);
                            bool sibling_host_work = false;
                            for (int rk = 0; rk < (int)rank_in_pim_mode.size(); ++rk) {
                                if (rk == pim_next_r) continue;
                                if (!rank_in_pim_mode[rk]) {
                                    int qcnt = host_is_wr ? prea_host_wr_rank_cnt[rk] : prea_host_rd_rank_cnt[rk];
                                    if (qcnt > 0 || prea_host_actq_cnt[rk] > 0) {
                                        sibling_host_work = true;
                                        break;
                                    }
                                }
                            }
                            if (rank_in_pim_mode[pim_next_r]) {
                                if (prea_look_min_dwell > 0 && rem_host <= prea_look_min_dwell) {
                                    block_pim_mask |= pnext_bit;
                                    tail_yield_veto = true;
                                } else if (sibling_host_work && prea_look_max_age > 1) {
                                    int pnext_cnt = host_is_wr ? prea_host_wr_rank_cnt[pim_next_r] : prea_host_rd_rank_cnt[pim_next_r];
                                    bool escape = (pnext_cnt >= 24) ||
                                        (prea_host_defer_active && prea_host_defer_start_clk >= 0 &&
                                         (clk - prea_host_defer_start_clk) >= prea_look_max_age);
                                    if (!escape && pnext_cnt > 0) {
                                        for (const auto& hr : hostq->q) {
                                            if (!hr.is_pim_req() && hr.addr_vec[int(T::Level::Rank)] == pim_next_r &&
                                                (clk - hr.arrive) >= prea_look_max_age) {
                                                escape = true;
                                                break;
                                            }
                                        }
                                    }
                                    if (!escape) {
                                        block_pim_mask |= pnext_bit;
                                        sibling_defer_veto = true;
                                    }
                                }
                            } else if (prea_look_cool_win > 0) {
                                if (rem_host <= prea_look_cool_win || pim_resume_pending) {
                                    if (sibling_host_work) {
                                        cool_pim_mask |= pnext_bit;
                                    } else if (prea_look_min_dwell > 0 && rem_host <= prea_look_min_dwell) {
                                        cool_pim_mask |= pnext_bit;
                                        tail_yield_veto = true;
                                    }
                                }
                            }
                        }
                    }
                    bool cooled_hq = false, cooled_aq = false;
                    if (draining_host) {
                        if (find_best_req(hostq, host_req, host_cmd, true, -1, 0, true, true, protect_actq)) {
                            queue = hostq; req = host_req; cmd = host_cmd; is_valid_req = true;
                        } else if (find_best_req(altq, host_req, host_cmd, true, -1, 0, true, true, protect_actq)) {
                            queue = altq; req = host_req; cmd = host_cmd; is_valid_req = true;
                        }
                    } else if (find_best_req(hostq, host_req, host_cmd, eff_pref_same, -1, block_pim_mask, false, allow_sw_hostq, protect_actq, cool_pim_mask, &cooled_hq)) {
                        queue = hostq; req = host_req; cmd = host_cmd; is_valid_req = true;
                        prea_host_defer_active = false;
                        prea_host_defer_start_clk = -1;
                        if (cooled_hq) ++eblc_prea_cooled_acts;
                    } else if (hostq->q.empty() && find_best_req(altq, host_req, host_cmd, eff_pref_same, -1, block_pim_mask, false, allow_sw_altq, protect_actq, cool_pim_mask, &cooled_aq)) {
                        queue = altq; req = host_req; cmd = host_cmd; is_valid_req = true;
                        prea_host_defer_active = false;
                        prea_host_defer_start_clk = -1;
                        if (cooled_aq) ++eblc_prea_cooled_acts;
                    } else {
                        // Clean early tail handoff BEFORE PIM_BLP so unbounded PIM_BLP bypasses cannot starve turn handoff
                        bool yielded_early = false;
                        if (enable_prea_look && tail_yield_veto && !host_started &&
                            (block_pim_mask || cool_pim_mask)) {
                            int pim_next_r = get_pim_lookahead_rank();
                            bool no_other_host_work = true;
                            for (int rk = 0; rk < (int)rank_in_pim_mode.size(); ++rk) {
                                if (rk == pim_next_r) continue;
                                if (prea_host_rd_rank_cnt[rk] > 0 || prea_host_wr_rank_cnt[rk] > 0 || prea_host_actq_cnt[rk] > 0) { no_other_host_work = false; break; }
                            }
                            if (no_other_host_work && (!hostq->q.empty() || !altq->q.empty())) {
                                if (cooled_hq || cooled_aq) ++eblc_prea_cooled_acts;
                                else ++eblc_prea_vetoes;
                                record_host_turn_end();
                                tb_pim_turn = true;
                                pim_resume_pending = false;
                                consecutive_pim = 0;
                                prea_pim_turn_veto_bursts = 0;
                                prea_host_defer_active = false;
                                prea_host_defer_start_clk = -1;
                                turn_P_limit = compute_pim_turn_quota();
                                if (enable_qos && turn_P_limit > P_limit) cur_job_p_boosted = true;
                                pim_quota = turn_P_limit;
                                int base_budget_q = enable_lending ? compute_host_base_quota() : host_quota;
                                epoch_host_budget += enable_qos
                                    ? max(base_budget_q, max(0, (int)consecutive_host - turn_lent_consumed))
                                    : base_budget_q;
                                eblc_elastic_quota = 0;
                                turn_lent_consumed = 0;
                                turn_started_host_lines.clear();
                                yielded_early = true;
                            }
                        }
                        if (!yielded_early) {
                            bool deferring_now = false;
                            if (sibling_defer_veto) {
                                list<Request>::iterator probe_r;
                                typename T::Command probe_c;
                                if (block_pim_mask && (find_best_req(hostq, probe_r, probe_c, eff_pref_same, -1, 0, false, allow_sw_hostq, protect_actq) || (hostq->q.empty() && find_best_req(altq, probe_r, probe_c, eff_pref_same, -1, 0, false, allow_sw_altq, protect_actq)))) {
                                    deferring_now = true;
                                    ++eblc_prea_delayed_cycles;
                                    if (!prea_host_defer_active) {
                                        prea_host_defer_active = true;
                                        prea_host_defer_start_clk = clk;
                                        ++eblc_prea_vetoes;
                                    }
                                }
                            }
                            if (enable_blp && pim_enabled && !pim_idle && !deferring_now) {
                                unsigned int avoid_mask = ready_host_rank_mask(hostq, allow_sw_hostq);
                                if (hostq->q.empty()) avoid_mask |= ready_host_rank_mask(altq, allow_sw_altq);
                                if (enable_prea_look) avoid_mask |= block_pim_mask | cool_pim_mask;
                                if (find_safe_no_prea_req(&pim_q, pim_req, pim_cmd, !pim_scope_per_rank, -1, avoid_mask, true)) {
                                    queue = &pim_q; req = pim_req; cmd = pim_cmd; is_valid_req = true;
                                    is_blp_bypass_cmd = true;
                                    if (enable_prea_look && (tail_yield_veto || cool_pim_mask)) {
                                        ++eblc_prea_overlap_reqs;
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }


        if (!is_valid_req) {
        if (warmup_complete) {
                Queue* hostq = !write_mode ? &readq : &writeq;
                bool is_blc = (policy_type == PolicyType::ST_BLC || policy_type == PolicyType::AT_BLC || policy_type == PolicyType::E_BLC);
                Queue* active_q = (is_blc && tb_pim_turn) ? &pim_q : hostq;
                bool has_prea_need = false;
                bool has_same_mode_waiting = false;
                if (active_q && !active_q->q.empty()) {
                    for (const auto& r : active_q->q) {
                        if (needs_mode_switch_prea(r) || needs_pim_row_switch_prea(r)) {
                            has_prea_need = true;
                        } else {
                            has_same_mode_waiting = true;
                        }
                    }
                }
                int rpab_win = get_prea_turnaround_ticks<T>(channel->spec);
                bool post_prea_wait = false;
                if (!pim_scope_per_rank) {
                    post_prea_wait = (last_mode_or_pim_prea_clk >= 0 && (clk - last_mode_or_pim_prea_clk) <= rpab_win);
                } else if (active_q && !active_q->q.empty()) {
                    for (const auto& r : active_q->q) {
                        int rk = r.addr_vec[int(T::Level::Rank)];
                        if (rk >= 0 && rk < (int)rank_last_prea_clk.size() &&
                            rank_last_prea_clk[rk] >= 0 && (clk - rank_last_prea_clk[rk]) <= rpab_win) {
                            post_prea_wait = true;
                            break;
                        }
                    }
                }
                if (active_q && !active_q->q.empty() && (post_prea_wait || (has_prea_need && !has_same_mode_waiting))) {
                    prea_stall_cycles++;
                }

                // Mutually exclusive observational stall breakdown (read-only)
                bool all_qs_empty = readq.q.empty() && writeq.q.empty() && actq.q.empty() && pim_q.q.empty() && otherq.q.empty();
                if (all_qs_empty) {
                    stall_idle++;
                } else if (!otherq.q.empty()) {
                    stall_refresh++;
                } else if (post_prea_wait) {
                    stall_prea_rpab++;
                } else if (has_prea_need && !has_same_mode_waiting) {
                    stall_tras_drain++;
                } else if (dbg_qos_blp_gated) {
                    stall_qos_blp_gated++;
                } else if (dbg_turn_draining) {
                    stall_turn_drain++;
                } else {
                    stall_bank_timing++;
                }
            }
            // we couldn't find a command to schedule -- let's try to be speculative
            auto scmd = T::Command::PRE;
            vector<int> victim = rowpolicy->get_victim(scmd);
            if (!victim.empty()){
                issue_cmd(scmd, victim);
            }
            return;  // nothing more to be done this cycle
        }

        assert(!(is_blp_bypass_cmd && cmd == get_prea_cmd<T>()));
        if (cmd == get_prea_cmd<T>() && queue != &otherq) {
            if (req->first_cmd_clk < 0) req->first_cmd_clk = clk;
            if (!tb_pim_turn && !is_blp_bypass_cmd) record_started_host_line(*req);
            bool is_mode_sw = needs_mode_switch_prea(*req);
            bool is_pim_row_sw = (!is_mode_sw && needs_pim_row_switch_prea(*req));
            if (is_mode_sw) {
                prea_count++;
            } else if (is_pim_row_sw) {
                pim_row_prea_count++;
            }
            last_mode_or_pim_prea_clk = clk;
            vector<int> prea_addr = get_addr_vec(cmd, req);
            if (!pim_scope_per_rank) {
                vector<int> ch_prea_addr;
                if (pick_channel_prea_addr(*req, ch_prea_addr)) {
                    prea_addr = ch_prea_addr;
                }
            }
            issue_cmd(cmd, prea_addr);
            int r_id = prea_addr[int(T::Level::Rank)];
            if (!pim_scope_per_rank) {
                fill(rank_last_prea_clk.begin(), rank_last_prea_clk.end(), clk);
            } else if (r_id >= 0 && r_id < (int)rank_last_prea_clk.size()) {
                rank_last_prea_clk[r_id] = clk;
            }
            if (r_id >= 0 && r_id < (int)rank_in_pim_mode.size()) {
                rank_in_pim_mode[r_id] = req->is_pim_req();
                for (int bg = 0; bg < 4; ++bg) {
                    bg_in_pim_mode[r_id * 4 + bg] = req->is_pim_req();
                }
            }
            if (!pim_scope_per_rank) {
                if (channel_has_open_bank()) {
                    channel_switch_in_progress = true;
                    channel_switch_target_pim = req->is_pim_req();
                } else {
                    channel_in_pim_mode = req->is_pim_req();
                    channel_active_pim_row = -1;
                    channel_switch_in_progress = false;
                    fill(rank_in_pim_mode.begin(), rank_in_pim_mode.end(), req->is_pim_req());
                    fill(bg_in_pim_mode.begin(), bg_in_pim_mode.end(), req->is_pim_req());
                }
            }
            return;
        }

        if (req->is_first_command) {
            req->is_first_command = false;
            if (is_blp_bypass_cmd) {
                req->is_blp_bypass = true;
                if (!req->is_pim_req()) {
                    eblc_blp_bypasses++;
                } else {
                    eblc_pim_blp_bypasses++;
                }
            }
            if (!tb_pim_turn && !req->is_blp_bypass) {
                record_started_host_line(*req);
            }
            if (req->first_cmd_clk < 0) req->first_cmd_clk = clk;
            int coreid = req->coreid;
            if (req->type == Request::Type::READ || req->type == Request::Type::WRITE ||
                req->type == Request::Type::PIM_READ || req->type == Request::Type::PIM_WRITE) {
              channel->update_serving_requests(req->addr_vec.data(), 1, clk);
            }
            int tx = (channel->spec->prefetch_size * channel->spec->channel_width / 8);
            if (req->is_pim_req()) {
                pim_transaction_bytes += tx;
                if (is_row_hit(req)) {
                    ++pim_row_hits;
                    ++row_hits;
                } else if (is_row_open(req)) {
                    ++pim_row_conflicts;
                    ++row_conflicts;
                } else {
                    ++pim_row_misses;
                    ++row_misses;
                }
            } else if (req->type == Request::Type::READ) {
                if (coreid >= 0) {
                    if (is_row_hit(req)) {
                        ++read_row_hits[coreid];
                        ++row_hits;
                    } else if (is_row_open(req)) {
                        ++read_row_conflicts[coreid];
                        ++row_conflicts;
                    } else {
                        ++read_row_misses[coreid];
                        ++row_misses;
                    }
                }
                read_transaction_bytes += tx;
                host_requests_served++;
                if (warmup_complete && pim_enabled && pim_t0 >= 0 && !pim_job_paused &&
                    (pim_streaming || pim_gen.pim_work_completed < total_pim_work) && pim_jobs_done.value() >= 1) {
                    pim_steady_win_host_read_bytes += tx;
                    pim_steady_win_host_requests++;
                }
            } else if (req->type == Request::Type::WRITE) {
                if (coreid >= 0) {
                    if (is_row_hit(req)) {
                        ++write_row_hits[coreid];
                        ++row_hits;
                    } else if (is_row_open(req)) {
                        ++write_row_conflicts[coreid];
                        ++row_conflicts;
                    } else {
                        ++write_row_misses[coreid];
                        ++row_misses;
                    }
                }
                write_transaction_bytes += tx;
                host_requests_served++;
                if (warmup_complete && pim_enabled && pim_t0 >= 0 && !pim_job_paused &&
                    (pim_streaming || pim_gen.pim_work_completed < total_pim_work) && pim_jobs_done.value() >= 1) {
                    pim_steady_win_host_write_bytes += tx;
                    pim_steady_win_host_requests++;
                }
            }
        }

        if (cmd == get_prea_cmd<T>() && queue == &otherq) {
            refresh_prea_count++;
        }
        if (channel->spec->is_opening(cmd)) {
            int r_id = req->addr_vec[int(T::Level::Rank)];
            int b_id = req->addr_vec[int(T::Level::Bank)];
            if (req->is_pim_req()) {
                pim_act_count++;
                if (r_id >= 0 && r_id < (int)rank_active_pim_row.size()) {
                    rank_active_pim_row[r_id] = req->addr_vec[int(T::Level::Row)];
                }
                int rcd_ready = get_pim_rcd_ticks<T>(channel->spec);
                if (rcd_ready > 0 && r_id >= 0 && r_id < (int)bank_pim_cas_ready.size() &&
                    b_id >= 0 && b_id < (int)bank_pim_cas_ready[r_id].size()) {
                    bank_pim_cas_ready[r_id][b_id] = clk + rcd_ready;
                }
            } else {
                act_count++;
                if (r_id >= 0 && r_id < (int)prea_rank_last_host_act_clk.size()) {
                    prea_rank_last_host_act_clk[r_id] = clk;
                }
                if (r_id >= 0 && r_id < (int)bank_pim_cas_ready.size() &&
                    b_id >= 0 && b_id < (int)bank_pim_cas_ready[r_id].size()) {
                    bank_pim_cas_ready[r_id][b_id] = 0;
                }
            }
        }

        // issue command on behalf of request
        issue_cmd(cmd, get_addr_vec(cmd, req));
        if (queue != &otherq && queue != &actq) {
            int r_id = req->addr_vec[int(T::Level::Rank)];
            int b_id = req->addr_vec[int(T::Level::Bank)];
            if (pim_scope_per_rank) {
                if (r_id >= 0 && r_id < (int)rank_in_pim_mode.size()) {
                    rank_in_pim_mode[r_id] = req->is_pim_req();
                    int bg_idx = bg_index(r_id, b_id);
                    if (bg_idx >= 0 && bg_idx < (int)bg_in_pim_mode.size()) {
                        bg_in_pim_mode[bg_idx] = req->is_pim_req();
                    }
                }
            } else {
                channel_in_pim_mode = req->is_pim_req();
                fill(rank_in_pim_mode.begin(), rank_in_pim_mode.end(), req->is_pim_req());
                fill(bg_in_pim_mode.begin(), bg_in_pim_mode.end(), req->is_pim_req());
                if (req->is_pim_req()) {
                    if (channel->spec->is_opening(cmd)) {
                        channel_active_pim_row = req->addr_vec[int(T::Level::Row)];
                    }
                } else {
                    channel_active_pim_row = -1;
                }
            }
        }

        // check whether this is the last command (which finishes the request)
        if (cmd != channel->spec->translate[int(req->type)]) {
            if(channel->spec->is_opening(cmd)) {
                // promote the request that caused issuing activation to actq
                prea_bmp_remove_host(*req, queue);
                if (!req->is_pim_req()) {
                    int rk = req->addr_vec[int(T::Level::Rank)];
                    if (rk >= 0 && rk < (int)prea_host_actq_cnt.size()) prea_host_actq_cnt[rk]++;
                }
                actq.q.push_back(*req);
                queue->q.erase(req);
            }

            return;
        }

        // CAS turn-quota & epoch accounting (symmetric 32B burst granularity: N_limit vs P_limit)
        if (warmup_complete && queue != &otherq) {
            if (req->is_pim_req()) {
                pim_job_work_issued++;
                if (is_blc_policy() && tb_pim_turn && !req->is_blp_bypass) {
                    consecutive_pim++;
                    cur_pim_turn_reqs++;
                }
            } else if (!req->is_blp_bypass) {
                if (is_blc_policy() && !tb_pim_turn && !pim_job_paused) {
                    consecutive_host++;
                    cur_host_turn_bursts++;
                    if (!req->is_line_first_half) cur_host_turn_lines++;
                    bool is_lent_burst = (policy_type == PolicyType::E_BLC && eblc_lending &&
                                          eblc_elastic_quota > 0 && consecutive_host > turn_base_N &&
                                          turn_lent_consumed < eblc_elastic_quota);
                    if (is_lent_burst) {
                        eblc_lent_consumed_bursts++;
                        turn_lent_consumed++;
                    } else {
                        if (!(policy_type == PolicyType::E_BLC && (eblc_blp || eblc_prea_look) && pim_scope_per_rank && consecutive_host > turn_base_N)) {
                            epoch_host_served++;
                        }
                    }
                }
            }
        }

        // set a future completion time for read requests
        if (req->type == Request::Type::READ || req->type == Request::Type::PIM_READ) {
            req->depart = clk + channel->spec->read_latency;
            pending.push_back(*req);
        }

        if (req->type == Request::Type::WRITE || req->type == Request::Type::PIM_WRITE) {
            channel->update_serving_requests(req->addr_vec.data(), -1, clk);
            if (req->type == Request::Type::PIM_WRITE) {
                record_pim_completion();
            }
            // req->callback(*req);
        }


        if (policy_type == PolicyType::BATCH && current_batch_id > 0 && req->batch_id == current_batch_id &&
            (req->type == Request::Type::READ || req->type == Request::Type::PIM_READ) && batch_remaining > 0) {
            batch_remaining--;
        }

        // remove request from queue
        prea_bmp_remove_host(*req, queue);
        queue->q.erase(req);
    }

    bool is_ready(list<Request>::iterator req)
    {
        typename T::Command cmd = get_first_cmd(req);
        return is_ready(cmd, req->addr_vec);
    }

    bool is_ready(typename T::Command cmd, const vector<int>& addr_vec)
    {
        if (!channel->check(cmd, addr_vec.data(), clk)) return false;
        if (channel->spec->is_accessing(cmd)) {
            int r_id = addr_vec[int(T::Level::Rank)];
            int b_id = addr_vec[int(T::Level::Bank)];
            if (r_id >= 0 && r_id < (int)bank_pim_cas_ready.size() &&
                b_id >= 0 && b_id < (int)bank_pim_cas_ready[r_id].size()) {
                if (clk < bank_pim_cas_ready[r_id][b_id]) return false;
            }
        }
        return true;
    }

    bool is_row_hit(list<Request>::iterator req)
    {
        // cmd must be decided by the request type, not the first cmd
        typename T::Command cmd = channel->spec->translate[int(req->type)];
        return channel->check_row_hit(cmd, req->addr_vec.data());
    }

    bool is_row_hit(typename T::Command cmd, const vector<int>& addr_vec)
    {
        return channel->check_row_hit(cmd, addr_vec.data());
    }

    bool is_row_open(list<Request>::iterator req)
    {
        // cmd must be decided by the request type, not the first cmd
        typename T::Command cmd = channel->spec->translate[int(req->type)];
        return channel->check_row_open(cmd, req->addr_vec.data());
    }

    bool is_row_open(typename T::Command cmd, const vector<int>& addr_vec)
    {
        return channel->check_row_open(cmd, addr_vec.data());
    }

    void update_temp(ALDRAM::Temp current_temperature)
    {
    }

    // For telling whether this channel is busying in processing read or write
    bool is_active() {
      return (channel->cur_serving_requests > 0);
    }

    // For telling whether this channel is under refresh
    bool is_refresh() {
      return clk <= channel->end_of_refreshing;
    }

    void set_high_writeq_watermark(const float watermark) {
       wr_high_watermark = watermark; 
    }

    void set_low_writeq_watermark(const float watermark) {
       wr_low_watermark = watermark;
    }

    void record_core(int coreid) {
#ifndef INTEGRATED_WITH_GEM5
      record_read_hits[coreid] = read_row_hits[coreid];
      record_read_misses[coreid] = read_row_misses[coreid];
      record_read_conflicts[coreid] = read_row_conflicts[coreid];
      record_write_hits[coreid] = write_row_hits[coreid];
      record_write_misses[coreid] = write_row_misses[coreid];
      record_write_conflicts[coreid] = write_row_conflicts[coreid];
#endif
    }

private:
    typename T::Command get_first_cmd(list<Request>::iterator req)
    {
        typename T::Command cmd = channel->spec->translate[int(req->type)];
        return channel->decode(cmd, req->addr_vec.data());
    }

    // upgrade to an autoprecharge command
    void cmd_issue_autoprecharge(typename T::Command& cmd,
                                            const vector<int>& addr_vec) {

        // currently, autoprecharge is only used with closed row policy
        if(channel->spec->is_accessing(cmd) && rowpolicy->type == RowPolicy<T>::Type::ClosedAP) {
            // check if it is the last request to the opened row
            Queue* queue = write_mode ? &writeq : &readq;

            auto begin = addr_vec.begin();
            vector<int> rowgroup(begin, begin + int(T::Level::Row) + 1);

			int num_row_hits = 0;

            for (auto itr = queue->q.begin(); itr != queue->q.end(); ++itr) {
                if (is_row_hit(itr)) { 
                    auto begin2 = itr->addr_vec.begin();
                    vector<int> rowgroup2(begin2, begin2 + int(T::Level::Row) + 1);
                    if(rowgroup == rowgroup2)
                        num_row_hits++;
                }
            }

            if(num_row_hits == 0) {
                Queue* queue = &actq;
                for (auto itr = queue->q.begin(); itr != queue->q.end(); ++itr) {
                    if (is_row_hit(itr)) {
                        auto begin2 = itr->addr_vec.begin();
                        vector<int> rowgroup2(begin2, begin2 + int(T::Level::Row) + 1);
                        if(rowgroup == rowgroup2)
                            num_row_hits++;
                    }
                }
            }

            assert(num_row_hits > 0); // The current request should be a hit, 
                                      // so there should be at least one request 
                                      // that hits in the current open row
            if(num_row_hits == 1) {
                if(cmd == T::Command::RD)
                    cmd = T::Command::RDA;
                else if (cmd == T::Command::WR)
                    cmd = T::Command::WRA;
                else
                    assert(false && "Unimplemented command type.");
            }
        }

    }

    void issue_cmd(typename T::Command cmd, const vector<int>& addr_vec)
    {
        if (channel->spec->is_accessing(cmd)) {
            if (cmd == channel->spec->translate[int(Request::Type::READ)]) {
                rd_count++;
            } else if (cmd == channel->spec->translate[int(Request::Type::WRITE)]) {
                wr_count++;
            }
        }
        cmd_issue_autoprecharge(cmd, addr_vec);
        assert(is_ready(cmd, addr_vec));
        channel->update(cmd, addr_vec.data(), clk);

        int r_id = (int(T::Level::Rank) < (int)addr_vec.size()) ? addr_vec[int(T::Level::Rank)] : -1;
        int b_id = (int(T::Level::Bank) < (int)addr_vec.size()) ? addr_vec[int(T::Level::Bank)] : -1;
        if (cmd == get_prea_cmd<T>()) {
            if (r_id >= 0 && r_id < (int)rank_active_pim_row.size()) {
                rank_active_pim_row[r_id] = -1;
            }
            if (!pim_scope_per_rank && !channel_has_open_bank()) {
                channel_active_pim_row = -1;
                if (channel_switch_in_progress) {
                    channel_in_pim_mode = channel_switch_target_pim;
                    channel_switch_in_progress = false;
                    fill(rank_in_pim_mode.begin(), rank_in_pim_mode.end(), channel_in_pim_mode);
                    fill(bg_in_pim_mode.begin(), bg_in_pim_mode.end(), channel_in_pim_mode);
                }
            }
            if (r_id >= 0 && r_id < (int)bank_pim_cas_ready.size()) {
                fill(bank_pim_cas_ready[r_id].begin(), bank_pim_cas_ready[r_id].end(), 0L);
            }
        } else if (channel->spec->is_closing(cmd)) {
            if (cmd == T::Command::PRE) pre_count++;
            if (r_id >= 0 && r_id < (int)bank_pim_cas_ready.size() &&
                b_id >= 0 && b_id < (int)bank_pim_cas_ready[r_id].size()) {
                bank_pim_cas_ready[r_id][b_id] = 0L;
            }
        }

        if(cmd == T::Command::PRE){
            if(rowtable->get_hits(addr_vec, true) == 0){
                useless_activates++;
            }
        }
 
        rowtable->update(cmd, addr_vec, clk);
        if (record_cmd_trace){
            // select rank
            auto& file = cmd_trace_files[addr_vec[1]];
            string& cmd_name = channel->spec->command_name[int(cmd)];
            file<<clk<<','<<cmd_name;
            // TODO bad coding here
            if (cmd_name == "PREA" || cmd_name == "REF")
                file<<endl;
            else{
                int bank_id = addr_vec[int(T::Level::Bank)];
                if (channel->spec->standard_name == "DDR4" || channel->spec->standard_name == "GDDR5")
                    bank_id += addr_vec[int(T::Level::Bank) - 1] * channel->spec->org_entry.count[int(T::Level::Bank)];
                file<<','<<bank_id<<endl;
            }
        }
        if (print_cmd_trace){
            printf("%5s %10ld:", channel->spec->command_name[int(cmd)].c_str(), clk);
            for (int lev = 0; lev < int(T::Level::MAX); lev++)
                printf(" %5d", addr_vec[lev]);
            printf("\n");
        }
    }
    vector<int> get_addr_vec(typename T::Command cmd, list<Request>::iterator req){
        return req->addr_vec;
    }
};

template <>
vector<int> Controller<SALP>::get_addr_vec(
    SALP::Command cmd, list<Request>::iterator req);

template <>
bool Controller<SALP>::is_ready(list<Request>::iterator req);

template <>
void Controller<ALDRAM>::update_temp(ALDRAM::Temp current_temperature);

template <>
void Controller<TLDRAM>::tick();

template <>
void Controller<TLDRAM>::cmd_issue_autoprecharge(typename TLDRAM::Command& cmd,
                                                    const vector<int>& addr_vec);

} /*namespace ramulator*/

#endif /*__CONTROLLER_H*/