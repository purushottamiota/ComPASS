#ifndef __CONTROLLER_H
#define __CONTROLLER_H

#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <deque>
#include <fstream>
#include <list>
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
        int channel_id = 0;
        int rank_count = 2;
        int bank_count = 16;
        int current_rank = 0;
        int current_bank = 0;
        int current_bank_idx = 0;

        uint8_t data_buffer[DATA_BUFFER_SIZE];

        void init(int chan_id, int ranks, int banks, int cols, long total_work) {
            channel_id = chan_id;
            rank_count = ranks > 0 ? ranks : 1;
            bank_count = banks > 0 ? banks : 1;
            cols_per_row = cols > 0 ? cols : 64;
            total_pim_work = total_work;
            pim_work_generated = 0;
            pim_work_completed = 0;
            current_macro_id = 0;
            next_row = 0;
            next_col = 0;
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

        long get_buffered_work() const {
            long work = 0;
            for (int i = 0; i < macro_count; i++) {
                int idx = (macro_head + i) % MACRO_BUFFER_SIZE;
                work += macro_buffer[idx].cols_remaining;
            }
            return work;
        }

        void refill_macro_buffer() {
            while (macro_count < MACRO_BUFFER_SIZE && (pim_work_generated + get_buffered_work()) < total_pim_work) {
                macro_buffer[macro_tail].id = current_macro_id++;
                macro_buffer[macro_tail].row_idx = next_row;
                long remaining = total_pim_work - (pim_work_generated + get_buffered_work());
                int cols = (remaining > cols_per_row) ? cols_per_row : remaining;
                macro_buffer[macro_tail].cols_remaining = cols;
                macro_buffer[macro_tail].completed = false;
                macro_tail = (macro_tail + 1) % MACRO_BUFFER_SIZE;
                macro_count++;
                next_row++;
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

            Request req(0, Request::Type::READ, [](Request& r){});
            req.is_pim = true;
            req.optype = 1;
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

    // Batch scheduling state (PAR-BS)
    int batch_size = 64;
    int current_batch_id = 0;
    int batch_remaining = 0;



    ScalarStat prea_count;
    ScalarStat refresh_prea_count;
    ScalarStat pim_start_ticks, pim_done_ticks, pim_completed;
    ScalarStat eblc_blp_bypasses, eblc_quota_lends;
    vector<bool> rank_in_pim_mode;
    bool post_warmup_reset_done = false;
    long epoch_host_served = 0;
    long epoch_host_turns = 0;
    double last_epoch_delta = 0.0;
    double blc_lambda = 0.01;
    vector<pair<long, int>> N_timeline;
    int eblc_elastic_quota = 0;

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



    bool needs_mode_switch_prea(const Request& r) const {
        int rank_id = r.addr_vec[int(T::Level::Rank)];
        if (rank_id < 0 || rank_id >= (int)rank_in_pim_mode.size()) return false;
        return rank_in_pim_mode[rank_id] != r.is_pim_req();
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
            if (needs_mode_switch_prea(*it)) continue;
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

    bool get_mode_aware_cmd(list<Request>::iterator it, typename T::Command& out_cmd, bool& out_is_hit) {
        if (needs_mode_switch_prea(*it)) {
            int rank_id = it->addr_vec[int(T::Level::Rank)];
            if (rank_has_actq(rank_id)) return false;
            out_cmd = rank_has_open_bank(rank_id) ? get_prea_cmd<T>() : get_first_cmd(it);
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
            if (!needs_mode_switch_prea(*it) && is_row_hit(it)) return true;
        }
        return false;
    }

    bool find_best_req(Queue* queue, list<Request>::iterator& out_req, typename T::Command& out_cmd, bool prefer_same_mode = true) {
        if (!queue || queue->q.empty()) return false;

        list<Request>::iterator best_hit = queue->q.end();
        list<Request>::iterator best_same_mode = queue->q.end();
        list<Request>::iterator best_switch = queue->q.end();
        typename T::Command best_hit_cmd = T::Command::MAX;
        typename T::Command best_same_cmd = T::Command::MAX;
        typename T::Command best_switch_cmd = T::Command::MAX;

        for (auto it = queue->q.begin(); it != queue->q.end(); ++it) {
            typename T::Command c = T::Command::MAX;
            bool hit = false;
            if (get_mode_aware_cmd(it, c, hit)) {
                if (hit) {
                    if (best_hit == queue->q.end() || it->arrive < best_hit->arrive) {
                        best_hit = it;
                        best_hit_cmd = c;
                    }
                } else if (prefer_same_mode && !needs_mode_switch_prea(*it)) {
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
        if (best_switch != queue->q.end()) {
            out_req = best_switch;
            out_cmd = best_switch_cmd;
            return true;
        }
        return false;
    }

    bool find_best_pim_req(Queue* queue, list<Request>::iterator& out_req, typename T::Command& out_cmd) {
        if (!queue || queue->q.empty()) return false;
        list<Request>::iterator best_hit = queue->q.end();
        list<Request>::iterator best_other = queue->q.end();
        typename T::Command best_hit_cmd = T::Command::MAX;
        typename T::Command best_other_cmd = T::Command::MAX;
        for (auto it = queue->q.begin(); it != queue->q.end(); ++it) {
            if (!it->is_pim_req()) continue;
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

    bool find_safe_no_prea_req(Queue* queue, list<Request>::iterator& out_req, typename T::Command& out_cmd,
                               bool require_hit = false, int avoid_bg = -1, int avoid_rank = -1) {
        if (!queue || queue->q.empty()) return false;

        list<Request>::iterator best_hit = queue->q.end();
        list<Request>::iterator best_other = queue->q.end();
        typename T::Command best_hit_cmd = T::Command::MAX;
        typename T::Command best_other_cmd = T::Command::MAX;

        for (auto it = queue->q.begin(); it != queue->q.end(); ++it) {
            if (needs_mode_switch_prea(*it)) continue;
            int r_id = it->addr_vec[int(T::Level::Rank)];
            int bg_id = it->addr_vec[int(T::Level::Bank)] / 4;
            if (avoid_rank >= 0 && r_id == avoid_rank && (avoid_bg < 0 || bg_id == avoid_bg)) continue;

            typename T::Command c = get_first_cmd(it);
            if (!is_ready(c, it->addr_vec)) continue;
            bool hit = is_row_hit(it);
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
        prea_count
            .name("prea_count_" + to_string(channel->id))
            .desc("Total mode-switch PREA commands issued per channel (excludes auto-refresh PREA)")
            .precision(0)
            ;
        refresh_prea_count
            .name("refresh_prea_count_" + to_string(channel->id))
            .desc("Total auto-refresh PREA commands issued via otherq per channel")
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
            .desc("Whether channel completed all PIM work (1=yes, 0=no)")
            .precision(0)
            ;
        eblc_blp_bypasses
            .name("eblc_blp_bypasses_" + to_string(channel->id))
            .desc("E-BLC non-PREA BLP host-hit bypasses during PIM turns")
            .precision(0)
            ;
        eblc_quota_lends
            .name("eblc_quota_lends_" + to_string(channel->id))
            .desc("E-BLC row-conflict turn yields with elastic quota lending")
            .precision(0)
            ;

        readq.max = 32;
        writeq.max = 32;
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
        N_min = min(N_min, N_limit);
        N_max = max(N_max, N_limit);
        // Gate 1 evidence: print the quota parameters actually in force for this channel
        printf("[BLC-CONFIG] ch=%d policy=%s N=%d P=%d N_min=%d N_max=%d step=%d lambda=%g\n",
               (int)channel->id, pol_str.c_str(), (int)N_limit, (int)P_limit, (int)N_min, (int)N_max,
               (int)blc_step, (double)blc_lambda);

        int init_ranks = channel->spec->org_entry.count[int(T::Level::Rank)];
        rank_in_pim_mode.assign(init_ranks > 0 ? init_ranks : 1, false);
        if (channel->spec->speed_entry.nREFI > 0) {
            ref_interval = channel->spec->speed_entry.nREFI;
        }

        if (pim_enabled) {
            long work = 65536;
            if (configs["pim_work"] != "") work = stol(configs["pim_work"]);
            total_pim_work = work;
            if (configs["pim_target_time"] != "") target_time_T = stol(configs["pim_target_time"]);
            effective_target_T = (long)(0.90 * target_time_T);
            int ranks = channel->spec->org_entry.count[int(T::Level::Rank)];
            int banks = channel->spec->org_entry.count[int(T::Level::Bank)];
            pim_gen.init(channel->id, ranks, banks, 64, total_pim_work);
        }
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
      if (!N_timeline.empty()) {
          string fname = "results/atblc_N_timeline_ch" + to_string(channel->id) + ".csv";
          ofstream n_out(fname);
          if (n_out.is_open()) {
              n_out << "cycle,N_limit\n";
              for (auto& p : N_timeline) {
                  n_out << p.first << "," << p.second << "\n";
              }
              n_out.close();
          }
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

    bool enqueue(Request& req)
    {
        Queue& queue = get_queue(req.type);
        if (queue.max == queue.size())
            return false;

        req.arrive = clk;
        queue.q.push_back(req);
        // shortcut for read requests, if a write to same addr exists
        // necessary for coherence
        if (req.type == Request::Type::READ && find_if(writeq.q.begin(), writeq.q.end(),
                [req](Request& wreq){ return req.addr == wreq.addr;}) != writeq.q.end()){
            req.depart = clk + 1;
            pending.push_back(req);
            readq.q.pop_back();
        }
        return true;
    }

    bool can_enqueue(Request::Type t, unsigned n)
    {
        Queue& queue = get_queue(t);
        return queue.size() + n <= queue.max;
    }

    void tick()
    {
        clk++;
        if (warmup_complete && !post_warmup_reset_done) {
            post_warmup_reset_done = true;
            tb_pim_turn = true;
            consecutive_pim = 0;
            consecutive_host = 0;
            eblc_elastic_quota = 0;
            epoch_host_served = 0;
            epoch_host_turns = 0;
            last_epoch_delta = 0.0;
            N_timeline.clear();
        }
        req_queue_length_sum += readq.size() + writeq.size() + pending.size() + pim_q.size();
        read_req_queue_length_sum += readq.size() + pending.size();
        write_req_queue_length_sum += writeq.size();

        /*** 0. PIM request generator ***/
        if (pim_enabled && warmup_complete && pim_gen.can_issue_micro()) {
            // Shared queue (readq) for FR-FCFS/BATCH; dedicated pim_q for Balancers
            Queue& target_q = (policy_type == PolicyType::FR_FCFS || policy_type == PolicyType::BATCH)
                ? readq : pim_q;
            if (target_q.size() < target_q.max) {
                if (pim_t0 < 0) {
                    pim_t0 = clk;
                    pim_start_ticks += clk;
                }
                Request preq = pim_gen.generate_micro_request(clk);
                preq.type = Request::Type::PIM_READ;
                preq.arrive = clk;
                target_q.q.push_back(preq);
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
                    pim_requests_served++;
                    pim_gen.pim_work_completed++;
                    if (pim_gen.pim_work_completed == total_pim_work && pim_completed.value() == 0) {
                        pim_done_ticks += (clk - pim_t0);   // +=, because the stat is 0 after the warmup reset
                        ++pim_completed;
                    }
                }
                req.callback(req);
                pending.pop_front();
            }
        }

        /*** 2. Refresh scheduler & AT-BLC epoch ***/
        refresh->tick_ref();

        if (warmup_complete && (policy_type == PolicyType::AT_BLC || policy_type == PolicyType::E_BLC) &&
            pim_gen.pim_work_completed < total_pim_work) {
            if (pim_start_clk < 0) {
                pim_start_clk = clk;
                last_ref_epoch = clk;
            }
            if (clk - last_ref_epoch >= ref_interval) {
                last_ref_epoch = clk;
                long active_pim_cycles = clk - pim_start_clk;
                if (active_pim_cycles > 0 && effective_target_T > 0 && total_pim_work > 0) {
                    double expected_rate = (double)total_pim_work / (double)effective_target_T;
                    double current_rate = (double)pim_gen.pim_work_completed / (double)active_pim_cycles;
                    double delta = (current_rate - expected_rate) / expected_rate;
                    last_epoch_delta = delta;

                    double host_util = (double)epoch_host_served / (double)max(1L, max(1L, epoch_host_turns) * (long)N_limit);
                    epoch_host_served = 0;
                    epoch_host_turns = 0;

                    // ComPASS Sec 5.4 fixed step (d = blc_step) and fixed safety margin (T' = 0.90 * T)
                    if (delta > blc_lambda && host_util > 0.50) {
                        N_limit = min(N_max, N_limit + blc_step);
                    } else if (delta < -blc_lambda) {
                        N_limit = max(N_min, N_limit - blc_step);
                    }
                    N_timeline.push_back(make_pair(clk, N_limit));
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

        // Scheduling policies:
        bool is_blp_bypass_cmd = false;
        if (!is_valid_req) {
            Queue* hostq = !write_mode ? &readq : &writeq;

            if (policy_type == PolicyType::FR_FCFS) {
                // Shared queue FR-FCFS (prioritizes ready row hits, then oldest arrival FCFS)
                list<Request>::iterator best_r;
                typename T::Command best_c;
                if (find_best_req(hostq, best_r, best_c, false)) {
                    queue = hostq; req = best_r; cmd = best_c; is_valid_req = true;
                } else if (write_mode && pim_enabled && find_best_pim_req(&readq, best_r, best_c)) {
                    queue = &readq; req = best_r; cmd = best_c; is_valid_req = true;
                }
            }
            else if (policy_type == PolicyType::BATCH) {
                // Batch (PAR-BS): default batch size 64 over shared queue
                if (batch_remaining <= 0) {
                    current_batch_id++;
                    batch_remaining = 0;
                    for (auto& r : hostq->q) {
                        if (batch_remaining >= batch_size) break;
                        r.batch_id = current_batch_id;
                        batch_remaining++;
                    }
                }

                // Look for ready requests with r.batch_id == current_batch_id
                list<Request>::iterator best_batch_req = hostq->q.end();
                typename T::Command best_batch_cmd = T::Command::MAX;
                bool best_is_hit = false;

                for (auto it = hostq->q.begin(); it != hostq->q.end(); ++it) {
                    if (it->batch_id == current_batch_id) {
                        typename T::Command c = T::Command::MAX;
                        bool hit = false;
                        if (get_mode_aware_cmd(it, c, hit)) {
                            if (best_batch_req == hostq->q.end() || (hit && !best_is_hit) || ((hit == best_is_hit) && it->arrive < best_batch_req->arrive)) {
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
                    // Work-conserving PAR-BS fallback: serve ready non-batch host or PIM requests
                    // on idle banks when the active batch has no ready commands.
                    list<Request>::iterator best_r;
                    typename T::Command best_c;
                    if (find_best_req(hostq, best_r, best_c, false)) {
                        queue = hostq; req = best_r; cmd = best_c; is_valid_req = true;
                    } else if (write_mode && pim_enabled && find_best_pim_req(&readq, best_r, best_c)) {
                        queue = &readq; req = best_r; cmd = best_c; is_valid_req = true;
                    }
                }
            }
            else if (policy_type == PolicyType::E_BLC) {
                // Elastic Bank-Conflict & PREA-Aware Balancer (E-BLC) with per-rank PREA legality
                if (pim_gen.pim_work_completed >= total_pim_work) {
                    tb_pim_turn = false;
                } else if (tb_pim_turn && (consecutive_pim >= P_limit || pim_q.q.empty())) {
                    tb_pim_turn = false;
                    consecutive_host = 0;
                    epoch_host_turns++;
                    // Lend bounded immediate host quota when PIM is ahead of schedule (positive QoS slack)
                    if (last_epoch_delta > blc_lambda && N_limit < N_max) {
                        eblc_elastic_quota = min(N_max - N_limit, max(2, min(16, (int)(last_epoch_delta * 100))));
                        eblc_quota_lends++;
                    } else {
                        eblc_elastic_quota = 0;
                    }
                } else if (!tb_pim_turn) {
                    if (hostq->q.empty()) {
                        tb_pim_turn = true;
                        consecutive_pim = 0;
                        eblc_elastic_quota = 0;
                    } else if (consecutive_host >= (N_limit + eblc_elastic_quota)) {
                        // Drain-on-hit coalescing: extend host turn by 1 if PIM has slack and host has a ready same-mode hit
                        if (last_epoch_delta >= 0.0 && (N_limit + eblc_elastic_quota) < N_max && has_ready_same_mode_hit(hostq)) {
                            eblc_elastic_quota++;
                            eblc_quota_lends++;
                        } else {
                            tb_pim_turn = true;
                            consecutive_pim = 0;
                            eblc_elastic_quota = 0;
                        }
                    }
                }

                list<Request>::iterator host_req, pim_req;
                typename T::Command host_cmd, pim_cmd;
                bool have_pim = pim_enabled && find_best_req(&pim_q, pim_req, pim_cmd);

                if (tb_pim_turn) {
                    if (have_pim) {
                        bool pim_hit = (pim_cmd != get_prea_cmd<T>()) && !needs_mode_switch_prea(*pim_req) && is_row_hit(pim_req);
                        if (!pim_hit && has_same_mode_hit_in_q(&pim_q)) {
                            // Finish open-row PIM column hits (e.g. Col 63) before launching next-macro ACT
                            have_pim = false;
                        }
                    }
                    if (have_pim) {
                        bool pim_hit = (pim_cmd != get_prea_cmd<T>()) && !needs_mode_switch_prea(*pim_req) && is_row_hit(pim_req);
                        // On an active-rank PIM row conflict, yield turn cleanly and lend bounded quota if QoS slack allows
                        if (!pim_hit && is_row_open(pim_req) && !needs_mode_switch_prea(*pim_req)
                            && last_epoch_delta >= -blc_lambda && find_best_req(hostq, host_req, host_cmd)) {
                            int lend = min(max(0, N_max - N_limit), max(1, (P_limit - consecutive_pim) / 2));
                            eblc_elastic_quota = lend;
                            eblc_quota_lends++;
                            tb_pim_turn = false;
                            consecutive_host = 0;
                            epoch_host_turns++;
                            queue = hostq; req = host_req; cmd = host_cmd; is_valid_req = true;
                            if (req->is_first_command && cmd != get_prea_cmd<T>()) consecutive_host++;
                        } else {
                            // Always issue ready PIM command immediately (never preempt ready PIM ACT/PREA/RD)
                            queue = &pim_q; req = pim_req; cmd = pim_cmd; is_valid_req = true;
                            if (req->is_first_command && cmd != get_prea_cmd<T>()) consecutive_pim++;
                        }
                    } else {
                        // PIM is genuinely stalled on timing: exploit safe non-PREA BLP on other rank
                        int pim_rank = pim_q.q.empty() ? -1 : pim_q.q.front().addr_vec[int(T::Level::Rank)];
                        if (find_safe_no_prea_req(hostq, host_req, host_cmd, true, -1, pim_rank)) {
                            queue = hostq; req = host_req; cmd = host_cmd; is_valid_req = true;
                            is_blp_bypass_cmd = true;
                            eblc_blp_bypasses++;
                        } else if (find_safe_no_prea_req(hostq, host_req, host_cmd, false, -1, pim_rank)) {
                            queue = hostq; req = host_req; cmd = host_cmd; is_valid_req = true;
                            is_blp_bypass_cmd = true;
                            eblc_blp_bypasses++;
                        }
                    }
                } else {
                    if (find_best_req(hostq, host_req, host_cmd)) {
                        queue = hostq; req = host_req; cmd = host_cmd; is_valid_req = true;
                        if (req->is_first_command && cmd != get_prea_cmd<T>()) consecutive_host++;
                    } else if (pim_enabled && find_safe_no_prea_req(&pim_q, pim_req, pim_cmd, true, -1,
                                                                    hostq->q.empty() ? -1 : hostq->q.front().addr_vec[int(T::Level::Rank)])) {
                        queue = &pim_q; req = pim_req; cmd = pim_cmd; is_valid_req = true;
                    }
                }
            }
            else { // ST_BLC or AT_BLC (Strict Turn-Based Throughput Balancer, ComPASS Sec 5.3-5.4)
                if (pim_gen.pim_work_completed >= total_pim_work) {
                    tb_pim_turn = false;
                } else if (tb_pim_turn) {
                    bool pim_empty = pim_q.q.empty();
                    bool pim_limit_reached = (consecutive_pim >= P_limit);
                    bool pim_row_conflict = false;
                    if (!pim_q.q.empty()) {
                        auto head = pim_q.q.begin();
                        if (!needs_mode_switch_prea(*head) && !is_row_hit(head) && is_row_open(head)) {
                            pim_row_conflict = true;
                        }
                    }
                    if (pim_empty || pim_limit_reached || pim_row_conflict) {
                        tb_pim_turn = false;
                        consecutive_host = 0;
                        epoch_host_turns++;
                    }
                } else {
                    bool host_empty = hostq->q.empty();
                    bool host_limit_reached = (consecutive_host >= N_limit);
                    if (host_empty || host_limit_reached) {
                        tb_pim_turn = true;
                        consecutive_pim = 0;
                    }
                }

                list<Request>::iterator host_req, pim_req;
                typename T::Command host_cmd, pim_cmd;

                if (tb_pim_turn) {
                    if (pim_enabled && find_best_req(&pim_q, pim_req, pim_cmd)) {
                        bool p_hit = (pim_cmd != get_prea_cmd<T>()) && !needs_mode_switch_prea(*pim_req) && is_row_hit(pim_req);
                        if (p_hit || !has_same_mode_hit_in_q(&pim_q)) {
                            queue = &pim_q; req = pim_req; cmd = pim_cmd; is_valid_req = true;
                            if (req->is_first_command && cmd != get_prea_cmd<T>()) consecutive_pim++;
                        }
                    }
                } else {
                    if (find_best_req(hostq, host_req, host_cmd)) {
                        queue = hostq; req = host_req; cmd = host_cmd; is_valid_req = true;
                        if (req->is_first_command && cmd != get_prea_cmd<T>()) consecutive_host++;
                    }
                }
            }
        }


        if (!is_valid_req) {
            // we couldn't find a command to schedule -- let's try to be speculative
            auto scmd = T::Command::PRE;
            vector<int> victim = rowpolicy->get_victim(scmd);
            if (!victim.empty()){
                issue_cmd(scmd, victim);
            }
            return;  // nothing more to be done this cycle
        }

        if (cmd == get_prea_cmd<T>() && queue != &otherq) {
            if (req->first_cmd_clk < 0) req->first_cmd_clk = clk;
            prea_count++;
            issue_cmd(cmd, get_addr_vec(cmd, req));
            int r_id = req->addr_vec[int(T::Level::Rank)];
            if (r_id >= 0 && r_id < (int)rank_in_pim_mode.size()) {
                rank_in_pim_mode[r_id] = req->is_pim_req();
            }
            return;
        }

        if (req->is_first_command) {
            req->is_first_command = false;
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
                if (!is_blp_bypass_cmd) epoch_host_served++;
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
            } else if (req->type == Request::Type::WRITE) {
                if (!is_blp_bypass_cmd) epoch_host_served++;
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
            }
        }

        if (cmd == get_prea_cmd<T>() && queue == &otherq) {
            refresh_prea_count++;
        }

        // issue command on behalf of request
        issue_cmd(cmd, get_addr_vec(cmd, req));
        if (queue != &otherq && queue != &actq) {
            int r_id = req->addr_vec[int(T::Level::Rank)];
            if (r_id >= 0 && r_id < (int)rank_in_pim_mode.size()) {
                rank_in_pim_mode[r_id] = req->is_pim_req();
            }
        }

        // check whether this is the last command (which finishes the request)
        if (cmd != channel->spec->translate[int(req->type)]) {
            if(channel->spec->is_opening(cmd)) {
                // promote the request that caused issuing activation to actq
                actq.q.push_back(*req);
                queue->q.erase(req);
            }

            return;
        }

        // set a future completion time for read requests
        if (req->type == Request::Type::READ || req->type == Request::Type::PIM_READ) {
            req->depart = clk + channel->spec->read_latency;
            pending.push_back(*req);
        }

        if (req->type == Request::Type::WRITE || req->type == Request::Type::PIM_WRITE) {
            channel->update_serving_requests(req->addr_vec.data(), -1, clk);
            if (req->type == Request::Type::PIM_WRITE) {
                pim_requests_served++;
                pim_gen.pim_work_completed++;
                if (pim_gen.pim_work_completed == total_pim_work && pim_completed.value() == 0) {
                    pim_done_ticks += (clk - pim_t0);
                    ++pim_completed;
                }
            }
            // req->callback(*req);
        }


        if (policy_type == PolicyType::BATCH && req->batch_id == current_batch_id) {
            batch_remaining--;
        }

        // remove request from queue
        queue->q.erase(req);
    }

    bool is_ready(list<Request>::iterator req)
    {
        typename T::Command cmd = get_first_cmd(req);
        return channel->check(cmd, req->addr_vec.data(), clk);
    }

    bool is_ready(typename T::Command cmd, const vector<int>& addr_vec)
    {
        return channel->check(cmd, addr_vec.data(), clk);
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
        cmd_issue_autoprecharge(cmd, addr_vec);
        assert(is_ready(cmd, addr_vec));
        channel->update(cmd, addr_vec.data(), clk);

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