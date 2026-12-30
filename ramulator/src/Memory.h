#ifndef __MEMORY_H
#define __MEMORY_H

#include "Config.h"
#include "DRAM.h"
#include "Request.h"
#include "Controller.h"
#include "SpeedyController.h"
#include "Statistics.h"
#include "GDDR5.h"
#include "HBM.h"
#include "LPDDR3.h"
#include "LPDDR4.h"
#include "WideIO2.h"
#include "DSARP.h"
#include <vector>
#include <functional>
#include <memory>
#include <cmath>
#include <cstdlib>
#include <cassert>
#include <tuple>

using namespace std;

typedef vector<unsigned int> MapSrcVector;
typedef map<unsigned int, MapSrcVector > MapSchemeEntry;
typedef map<unsigned int, MapSchemeEntry> MapScheme;

namespace ramulator
{

class MemoryBase{
public:
    MemoryBase() {}
    virtual ~MemoryBase() {}
    virtual double clk_ns() = 0;
    virtual void tick() = 0;
    virtual bool send(Request req) = 0;
    virtual int pending_requests() = 0;
    virtual void finish(void) = 0;
    virtual long page_allocator(long addr, int coreid) = 0;
    virtual void record_core(int coreid) = 0;
    virtual void set_high_writeq_watermark(const float watermark) = 0;
    virtual void set_low_writeq_watermark(const float watermark) = 0;
    virtual long active_pim_job_epoch(long target_job) const { return -1; }
};

template <class T, template<typename> class Controller = Controller >
class Memory : public MemoryBase
{
protected:
  ScalarStat dram_capacity;
  ScalarStat num_dram_cycles;
  ScalarStat num_incoming_requests;
  ScalarStat addr_overflow_requests;   // [addr_map_fix patch] host addresses above DRAM capacity
  VectorStat incoming_requests_per_rank;       // [patch] index = channel*ranks + rank
  VectorStat incoming_requests_per_bankgroup;  // [patch] index = (channel*ranks + rank)*4 + bank/(banks/4)
  VectorStat incoming_requests_per_bank;       // [patch] index = (channel*ranks + rank)*banks + bank
  VectorStat num_read_requests;
  VectorStat num_write_requests;
  ScalarStat ramulator_active_cycles;
  VectorStat incoming_requests_per_channel;
  VectorStat incoming_read_reqs_per_channel;

  ScalarStat physical_page_replacement;
  ScalarStat maximum_bandwidth;
  ScalarStat in_queue_req_num_sum;
  ScalarStat in_queue_read_req_num_sum;
  ScalarStat in_queue_write_req_num_sum;
  ScalarStat in_queue_req_num_avg;
  ScalarStat in_queue_read_req_num_avg;
  ScalarStat in_queue_write_req_num_avg;

#ifndef INTEGRATED_WITH_GEM5
  VectorStat record_read_requests;
  VectorStat record_write_requests;
#endif

  long max_address;
  MapScheme mapping_scheme;
  
public:
    enum class Type {
        ChRaBaRoCo,
        RoBaRaCoCh,
        MAX,
    } type = Type::RoBaRaCoCh;

    enum class Translation {
      None,
      Random,
      MAX,
    } translation = Translation::None;

    std::map<string, Translation> name_to_translation = {
      {"None", Translation::None},
      {"Random", Translation::Random},
    };

    vector<int> free_physical_pages;
    long free_physical_pages_remaining;
    map<pair<int, long>, long> page_translation;

    vector<Controller<T>*> ctrls;
    T * spec;
    vector<int> addr_bits;
    string mapping_file;
    bool use_mapping_file;
    bool dump_mapping;
    
    int tx_bits;

    // [addr_map_fix patch] both default to the legacy behaviour
    bool addr_map_fix = false;      // cfg: addr_map_fix = on
    long addr_map_dump = 0;         // cfg: addr_map_dump = N  prints the first N decoded host requests
    int cfg_ranks = 1, cfg_banks = 1;   // copies of the organisation counts used by the host counters
    int  host_line_bursts = 1;      // cfg: host_line_bursts = 1 | 2

    Memory(const Config& configs, vector<Controller<T>*> ctrls)
        : ctrls(ctrls),
          spec(ctrls[0]->channel->spec),
          addr_bits(int(T::Level::MAX))
    {
        // make sure 2^N channels/ranks
        // TODO support channel number that is not powers of 2
        int *sz = spec->org_entry.count;
        cfg_ranks = sz[int(T::Level::Rank)];
        cfg_banks = sz[int(T::Level::Bank)];
        assert((sz[0] & (sz[0] - 1)) == 0);
        assert((sz[1] & (sz[1] - 1)) == 0);
        // validate size of one transaction
        int tx = (spec->prefetch_size * spec->channel_width / 8);
        tx_bits = calc_log2(tx);
        assert((1<<tx_bits) == tx);
        
        // Parsing mapping file and initialize mapping table
        use_mapping_file = false;
        dump_mapping = false;
        if (spec->standard_name.substr(0, 4) == "DDR3"){
            if (configs["mapping"] != "defaultmapping"){
              init_mapping_with_file(configs["mapping"]);
              // dump_mapping = true;
              use_mapping_file = true;
            }
        }
        // If hi address bits will not be assigned to Rows
        // then the chips must not be LPDDRx 6Gb, 12Gb etc.
        if (type != Type::RoBaRaCoCh && spec->standard_name.substr(0, 5) == "LPDDR")
            assert((sz[int(T::Level::Row)] & (sz[int(T::Level::Row)] - 1)) == 0);

        max_address = spec->channel_width / 8;

        for (unsigned int lev = 0; lev < addr_bits.size(); lev++) {
          addr_bits[lev] = (sz[lev] > 0 && (sz[lev] & (sz[lev] - 1))) ? (calc_log2(sz[lev]) + 1) : calc_log2(sz[lev]);
            max_address *= sz[lev];
        }

        addr_bits[int(T::Level::MAX) - 1] -= calc_log2(spec->prefetch_size);

        // [addr_map_fix patch] Default ON when DRAM tx < 64B (e.g., LPDDR5 32B bursts) so 64B CPU lines
        // reach all channels and transfer a full 64B line; can still be disabled explicitly via config.
        if (configs.contains("addr_map_fix")) {
            addr_map_fix = (configs["addr_map_fix"] == "on" || configs["addr_map_fix"] == "true" || configs["addr_map_fix"] == "1");
        } else {
            addr_map_fix = (tx < 64 && type == Type::RoBaRaCoCh && !use_mapping_file);
        }
        if (configs.contains("host_line_bursts")) {
            host_line_bursts = stoi(configs["host_line_bursts"]);
        } else {
            host_line_bursts = (addr_map_fix && tx == 32) ? 2 : 1;
        }
        assert(host_line_bursts == 1 || host_line_bursts == 2);
        addr_map_dump = configs.contains("addr_map_dump") ? stol(configs["addr_map_dump"]) : 0;
        if (addr_map_fix) {
            assert(type == Type::RoBaRaCoCh && "addr_map_fix only implemented for RoBaRaCoCh");
            assert(addr_bits[int(T::Level::MAX) - 1] >= 1 && "need >= 1 column bit for the line-half bit");
        }
        // two 32B bursts of one 64B line must land in the same channel/row: needs the fixed mapping
        assert((host_line_bursts == 1 || addr_map_fix) && "host_line_bursts=2 requires addr_map_fix=on");

        // Initiating translation
        if (configs.contains("translation")) {
          translation = name_to_translation[configs["translation"]];
        }
        if (translation != Translation::None) {
          // Deterministic seed so page assignment is identical across policies and runs
          unsigned int seed = configs.contains("random_seed") ? (unsigned int)stoul(configs["random_seed"]) : 0u;
          // glibc aliases srand(0) == srand(1); offset non-zero seeds by +1 so --random-seed 1 differs from default seed 0.
          unsigned int libc_seed = (seed == 0u) ? 0u : ((seed == ~0u) ? 2u : (seed + 1u));
          srand(libc_seed);
          // construct a list of available pages
          // TODO: this should not assume a 4KB page!
          free_physical_pages_remaining = max_address >> 12;

          free_physical_pages.resize(free_physical_pages_remaining, -1);
        }

        dram_capacity
            .name("dram_capacity")
            .desc("Number of bytes in simulated DRAM")
            .precision(0)
            ;
        dram_capacity = max_address;

        addr_overflow_requests
            .name("addr_overflow_requests")
            .desc("Host requests whose address exceeds DRAM capacity (upper bits dropped)")
            .precision(0)
            ;
        addr_overflow_requests = 0;

        incoming_requests_per_rank
            .init(sz[int(T::Level::Channel)] * sz[int(T::Level::Rank)])
            .name("incoming_requests_per_rank")
            .desc("Host requests per (channel, rank); index = channel*ranks + rank")
            ;
        incoming_requests_per_bankgroup
            .init(sz[int(T::Level::Channel)] * sz[int(T::Level::Rank)] * 4)
            .name("incoming_requests_per_bankgroup")
            .desc("Host requests per (channel, rank, bank group); bank group = bank / (banks/4) by convention")
            ;
        incoming_requests_per_bank
            .init(sz[int(T::Level::Channel)] * sz[int(T::Level::Rank)] * sz[int(T::Level::Bank)])
            .name("incoming_requests_per_bank")
            .desc("Host requests per (channel, rank, bank); index = (channel*ranks + rank)*banks + bank")
            ;

        num_dram_cycles
            .name("dram_cycles")
            .desc("Number of DRAM cycles simulated")
            .precision(0)
            ;
        num_incoming_requests
            .name("incoming_requests")
            .desc("Number of incoming requests to DRAM")
            .precision(0)
            ;
        num_read_requests
            .init(configs.get_core_num())
            .name("read_requests")
            .desc("Number of incoming read requests to DRAM per core")
            .precision(0)
            ;
        num_write_requests
            .init(configs.get_core_num())
            .name("write_requests")
            .desc("Number of incoming write requests to DRAM per core")
            .precision(0)
            ;
        incoming_requests_per_channel
            .init(sz[int(T::Level::Channel)])
            .name("incoming_requests_per_channel")
            .desc("Number of incoming requests to each DRAM channel")
            ;
        incoming_read_reqs_per_channel
            .init(sz[int(T::Level::Channel)])
            .name("incoming_read_reqs_per_channel")
            .desc("Number of incoming read requests to each DRAM channel")
            ;

        ramulator_active_cycles
            .name("ramulator_active_cycles")
            .desc("The total number of cycles that the DRAM part is active (serving R/W)")
            .precision(0)
            ;
        physical_page_replacement
            .name("physical_page_replacement")
            .desc("The number of times that physical page replacement happens.")
            .precision(0)
            ;
        maximum_bandwidth
            .name("maximum_bandwidth")
            .desc("The theoretical maximum bandwidth (Bps)")
            .precision(0)
            ;
        in_queue_req_num_sum
            .name("in_queue_req_num_sum")
            .desc("Sum of read/write queue length")
            .precision(0)
            ;
        in_queue_read_req_num_sum
            .name("in_queue_read_req_num_sum")
            .desc("Sum of read queue length")
            .precision(0)
            ;
        in_queue_write_req_num_sum
            .name("in_queue_write_req_num_sum")
            .desc("Sum of write queue length")
            .precision(0)
            ;
        in_queue_req_num_avg
            .name("in_queue_req_num_avg")
            .desc("Average of read/write queue length per memory cycle")
            .precision(6)
            ;
        in_queue_read_req_num_avg
            .name("in_queue_read_req_num_avg")
            .desc("Average of read queue length per memory cycle")
            .precision(6)
            ;
        in_queue_write_req_num_avg
            .name("in_queue_write_req_num_avg")
            .desc("Average of write queue length per memory cycle")
            .precision(6)
            ;
#ifndef INTEGRATED_WITH_GEM5
        record_read_requests
            .init(configs.get_core_num())
            .name("record_read_requests")
            .desc("record read requests for this core when it reaches request limit or to the end")
            ;

        record_write_requests
            .init(configs.get_core_num())
            .name("record_write_requests")
            .desc("record write requests for this core when it reaches request limit or to the end")
            ;
#endif

    }

    ~Memory()
    {
        for (auto ctrl: ctrls)
            delete ctrl;
        delete spec;
    }

    double clk_ns()
    {
        return spec->speed_entry.tCK;
    }

    void record_core(int coreid) {
#ifndef INTEGRATED_WITH_GEM5
      record_read_requests[coreid] = num_read_requests[coreid];
      record_write_requests[coreid] = num_write_requests[coreid];
#endif
      for (auto ctrl : ctrls) {
        ctrl->record_core(coreid);
      }
    }

    void tick()
    {
        ++num_dram_cycles;
        int cur_que_req_num = 0;
        int cur_que_readreq_num = 0;
        int cur_que_writereq_num = 0;
        for (auto ctrl : ctrls) {
          cur_que_req_num += ctrl->readq.size() + ctrl->writeq.size() + ctrl->pending.size();
          cur_que_readreq_num += ctrl->readq.size() + ctrl->pending.size();
          cur_que_writereq_num += ctrl->writeq.size();
        }
        in_queue_req_num_sum += cur_que_req_num;
        in_queue_read_req_num_sum += cur_que_readreq_num;
        in_queue_write_req_num_sum += cur_que_writereq_num;

        bool is_active = false;
        for (auto ctrl : ctrls) {
          is_active = is_active || ctrl->is_active();
          ctrl->tick();
        }
        if (is_active) {
          ramulator_active_cycles++;
        }
    }

    // [addr_map_fix patch] Decode req.addr into req.addr_vec.
    // Returns false if address bits remain above the DRAM capacity (they are dropped, i.e. aliased).
    bool decode(Request& req)
    {
        req.addr_vec.resize(addr_bits.size());
        long addr = req.addr;

        // Each transaction size is 2^tx_bits, so first clear the lowest tx_bits bits
        clear_lower_bits(addr, tx_bits);

        if (use_mapping_file){
            apply_mapping(addr, req.addr_vec);
            return true;
        }
        switch(int(type)){
            case int(Type::ChRaBaRoCo):
                for (int i = addr_bits.size() - 1; i >= 0; i--)
                    req.addr_vec[i] = slice_lower_bits(addr, addr_bits[i]);
                break;
            case int(Type::RoBaRaCoCh):
                if (addr_map_fix) {
                    // Bit [tx_bits] selects the upper 32B half of a 64B cache line. It is always 0 for
                    // line-aligned requests, so it must NOT feed the channel field: use it as column LSB.
                    long half = slice_lower_bits(addr, 1);
                    req.addr_vec[0] = slice_lower_bits(addr, addr_bits[0]);
                    int last = addr_bits.size() - 1;
                    long col = slice_lower_bits(addr, addr_bits[last] - 1);
                    req.addr_vec[last] = (col << 1) | half;
                } else {
                    req.addr_vec[0] = slice_lower_bits(addr, addr_bits[0]);
                    req.addr_vec[addr_bits.size() - 1] = slice_lower_bits(addr, addr_bits[addr_bits.size() - 1]);
                }
                for (int i = 1; i <= int(T::Level::Row); i++)
                    req.addr_vec[i] = slice_lower_bits(addr, addr_bits[i]);
                break;
            default:
                assert(false);
        }
        return (addr == 0) && (req.addr_vec[int(T::Level::Row)] < spec->org_entry.count[int(T::Level::Row)]);
    }

    // Enqueue one already-formed burst and update the per-core / per-channel stats.
    bool send_one(Request& req)
    {
        int coreid = req.coreid;
        bool in_range = decode(req);

        if(ctrls[req.addr_vec[0]]->enqueue(req)) {
            // tally stats here to avoid double counting for requests that aren't enqueued
            ++num_incoming_requests;
            if (!in_range) ++addr_overflow_requests;
            if (req.type == Request::Type::READ) {
              ++num_read_requests[coreid];
              ++incoming_read_reqs_per_channel[req.addr_vec[int(T::Level::Channel)]];
            }
            if (req.type == Request::Type::WRITE) {
              ++num_write_requests[coreid];
            }
            ++incoming_requests_per_channel[req.addr_vec[int(T::Level::Channel)]];
            {
                int ch = req.addr_vec[int(T::Level::Channel)];
                int ra = req.addr_vec[int(T::Level::Rank)];
                int ba = req.addr_vec[int(T::Level::Bank)];
                int nr = cfg_ranks, nb = cfg_banks;
                int bpg = (nb >= 4) ? nb / 4 : 1;
                ++incoming_requests_per_rank[ch * nr + ra];
                ++incoming_requests_per_bankgroup[(ch * nr + ra) * 4 + ba / bpg];
                ++incoming_requests_per_bank[(ch * nr + ra) * nb + ba];
                if (addr_map_dump > 0) {
                    --addr_map_dump;
                    printf("ADDRMAP %ld ch=%d ra=%d ba=%d ro=%d co=%d\n", req.addr, ch, ra, ba,
                           req.addr_vec[int(T::Level::Row)], req.addr_vec[int(T::Level::Column)]);
                }
            }
            return true;
        }

        return false;
    }

    bool send(Request req)
    {
        const bool host_rw = (req.type == Request::Type::READ || req.type == Request::Type::WRITE);
        if (host_line_bursts == 1 || !host_rw)
            return send_one(req);

        // host_line_bursts == 2: one 64B line = two adjacent 32B bursts (same channel, bank, row).
        long line_mask = static_cast<long>(~((1ULL << (tx_bits + 1)) - 1));
        Request b0 = req, b1 = req;
        b0.addr = req.addr & line_mask;
        b1.addr = b0.addr + (1L << tx_bits);
        b0.is_line_first_half = true;
        b1.is_line_first_half = false;
        decode(b0); decode(b1);
        assert(b0.addr_vec[0] == b1.addr_vec[0]);
        // all-or-nothing: only issue when both bursts fit in the target queue
        if (!ctrls[b0.addr_vec[0]]->can_enqueue(req.type, 2))
            return false;
        // For reads, fire the core callback only after BOTH 32B bursts complete
        // (prevents premature ROB wakeup if b1 hits writeq forwarding while b0 goes to DRAM).
        if (req.type == Request::Type::READ) {
            auto orig_cb = req.callback;
            long orig_addr = req.addr;
            auto rem = std::make_shared<int>(2);
            auto merged_cb = [orig_cb, orig_addr, rem](Request& done_req) {
                if (--(*rem) == 0 && orig_cb) {
                    Request cb_req = done_req;
                    cb_req.addr = orig_addr;
                    orig_cb(cb_req);
                }
            };
            b0.callback = merged_cb;
            b1.callback = merged_cb;
        }
        bool ok0 = send_one(b0);
        bool ok1 = send_one(b1);
        assert(ok0 && ok1);
        return true;
    }
    
    void init_mapping_with_file(string filename){
        ifstream file(filename);
        assert(file.good() && "Bad mapping file");
        // possible line types are:
        // 0. Empty line
        // 1. Direct bit assignment   : component N   = x
        // 2. Direct range assignment : component N:M = x:y
        // 3. XOR bit assignment      : component N   = x y z ...
        // 4. Comment line            : # comment here
        string line;
        char delim[] = " \t";
        while (getline(file, line)) {
            short capture_flags = 0;
            int level = -1;
            int target_bit = -1, target_bit2 = -1;
            int source_bit = -1, source_bit2 = -1;
            // cout << "Processing: " << line << endl;
            bool is_range = false;
            while (true) { // process next word
                size_t start = line.find_first_not_of(delim);
                if (start == string::npos) // no more words
                    break;
                size_t end = line.find_first_of(delim, start);
                string word = line.substr(start, end - start);
                
                if (word.at(0) == '#')// starting a comment
                    break;
                
                size_t col_index;
                int source_min, target_min, target_max;
                switch (capture_flags){
                    case 0: // capturing the component name
                        // fetch component level from channel spec
                        for (int i = 0; i < int(T::Level::MAX); i++)
                            if (word.find(T::level_str[i]) != string::npos) {
                                level = i;
                                capture_flags ++;
                            }
                        break;

                    case 1: // capturing target bit(s)
                        col_index = word.find(":");
                        if ( col_index != string::npos ){
                            target_bit2 = stoi(word.substr(col_index+1));
                            word = word.substr(0,col_index);
                            is_range = true;
                        }
                        target_bit = stoi(word);
                        capture_flags ++;
                        break;

                    case 2: //this should be the delimiter
                        assert(word.find("=") != string::npos);
                        capture_flags ++;
                        break;

                    case 3:
                        if (is_range){
                            col_index = word.find(":");
                            source_bit  = stoi(word.substr(0,col_index));
                            source_bit2 = stoi(word.substr(col_index+1));
                            assert(source_bit2 - source_bit == target_bit2 - target_bit);
                            source_min = min(source_bit, source_bit2);
                            target_min = min(target_bit, target_bit2);
                            target_max = max(target_bit, target_bit2);
                            while (target_min <= target_max){
                                mapping_scheme[level][target_min].push_back(source_min);
                                // cout << target_min << " <- " << source_min << endl;
                                source_min ++;
                                target_min ++;
                            }
                        }
                        else {
                            source_bit = stoi(word);
                            mapping_scheme[level][target_bit].push_back(source_bit);
                        }
                }
                if (end == string::npos) { // this is the last word
                    break;
                }
                line = line.substr(end);
            }
        }
        if (dump_mapping)
            dump_mapping_scheme();
    }
    
    void dump_mapping_scheme(){
        cout << "Mapping Scheme: " << endl;
        for (MapScheme::iterator mapit = mapping_scheme.begin(); mapit != mapping_scheme.end(); mapit++)
        {
            int level = mapit->first;
            for (MapSchemeEntry::iterator entit = mapit->second.begin(); entit != mapit->second.end(); entit++){
                cout << T::level_str[level] << "[" << entit->first << "] := ";
                cout << "PhysicalAddress[" << *(entit->second.begin()) << "]";
                entit->second.erase(entit->second.begin());
                for (MapSrcVector::iterator it = entit->second.begin() ; it != entit->second.end(); it ++)
                    cout << " xor PhysicalAddress[" << *it << "]";
                cout << endl;
            }
        }
    }
    
    void apply_mapping(long addr, std::vector<int>& addr_vec){
        int *sz = spec->org_entry.count;
        int addr_total_bits = sizeof(addr_vec)*8;
        int addr_bits [int(T::Level::MAX)];
        for (int i = 0 ; i < int(T::Level::MAX) ; i ++)
        {
            if ( i != int(T::Level::Row))
            {
                addr_bits[i] = calc_log2(sz[i]);
                addr_total_bits -= addr_bits[i];
            }
        }
        // Row address is an integer.
        addr_bits[int(T::Level::Row)] = min((int)sizeof(int)*8, max(addr_total_bits, calc_log2(sz[int(T::Level::Row)])));

        // printf("Address: %lx => ",addr);
        for (unsigned int lvl = 0; lvl < int(T::Level::MAX); lvl++)
        {
            unsigned int lvl_bits = addr_bits[lvl];
            addr_vec[lvl] = 0;
            for (unsigned int bitindex = 0 ; bitindex < lvl_bits ; bitindex++){
                bool bitvalue = false;
                for (MapSrcVector::iterator it = mapping_scheme[lvl][bitindex].begin() ;
                    it != mapping_scheme[lvl][bitindex].end(); it ++)
                {
                    bitvalue = bitvalue xor get_bit_at(addr, *it);
                }
                addr_vec[lvl] |= (bitvalue << bitindex);
            }
            // printf("%s: %x, ",T::level_str[lvl].c_str(),addr_vec[lvl]);
        }
        // printf("\n");
    }

    int pending_requests()
    {
        int reqs = 0;
        for (auto ctrl: ctrls)
            reqs += ctrl->readq.size() + ctrl->writeq.size() + ctrl->otherq.size() + ctrl->actq.size() + ctrl->pending.size() + ctrl->pim_q.size();
        return reqs;
    }

    bool pim_all_done() const
    {
        for (auto ctrl : ctrls) {
            if (ctrl->pim_enabled && ctrl->total_pim_work > 0 && ctrl->pim_completed.value() == 0)
                return false;
        }
        return true;
    }

    bool pim_any_active_job() const
    {
        for (auto ctrl : ctrls) {
            if (ctrl->pim_enabled && ctrl->total_pim_work > 0 && ctrl->pim_t0 >= 0 &&
                !ctrl->pim_job_paused && (ctrl->pim_streaming || ctrl->pim_gen.pim_work_completed < ctrl->total_pim_work)) {
                return true;
            }
        }
        return false;
    }

    long min_pim_jobs_done() const
    {
        long min_jobs = -1;
        for (auto ctrl : ctrls) {
            if (ctrl->pim_enabled && ctrl->total_pim_work > 0) {
                long j = (long)ctrl->pim_jobs_done.value();
                if (min_jobs < 0 || j < min_jobs) min_jobs = j;
            }
        }
        return (min_jobs < 0) ? 0 : min_jobs;
    }

    long dram_cycles() const
    {
        return (long)num_dram_cycles.value();
    }

    long active_pim_job_epoch(long target_job) const override
    {
        long min_ep = -1;
        for (auto ctrl : ctrls) {
            if (!ctrl->pim_enabled || ctrl->total_pim_work <= 0 || ctrl->pim_job_paused) {
                return -1;
            }
            if ((long)ctrl->pim_jobs_done.value() != target_job) {
                return -1;
            }
            long ep = (long)ctrl->pim_job_epoch_cnt;
            if (min_ep < 0 || ep < min_ep) {
                min_ep = ep;
            }
        }
        return min_ep;
    }

    bool is_pim_enabled() const
    {
        return !ctrls.empty() && ctrls[0]->pim_enabled && ctrls[0]->total_pim_work > 0;
    }

    long pim_target_time() const
    {
        return !ctrls.empty() ? ctrls[0]->target_time_T : 0;
    }

    void set_high_writeq_watermark(const float watermark) {
        for (auto ctrl: ctrls)
            ctrl->set_high_writeq_watermark(watermark);
    }

    void set_low_writeq_watermark(const float watermark) {
    for (auto ctrl: ctrls)
        ctrl->set_low_writeq_watermark(watermark);
    }

    void finish(void) {
      dram_capacity = max_address;
      int *sz = spec->org_entry.count;
      maximum_bandwidth = spec->speed_entry.rate * 1e6 * spec->channel_width * sz[int(T::Level::Channel)] / 8;
      long dram_cycles = num_dram_cycles.value();
      for (auto ctrl : ctrls) {
        long read_req = long(incoming_read_reqs_per_channel[ctrl->channel->id].value());
        ctrl->finish(read_req, dram_cycles);
      }

      // finalize average queueing requests
      in_queue_req_num_avg = in_queue_req_num_sum.value() / dram_cycles;
      in_queue_read_req_num_avg = in_queue_read_req_num_sum.value() / dram_cycles;
      in_queue_write_req_num_avg = in_queue_write_req_num_sum.value() / dram_cycles;
    }

    long page_allocator(long addr, int coreid) {
        long virtual_page_number = addr >> 12;

        switch(int(translation)) {
            case int(Translation::None): {
              return addr;
            }
            case int(Translation::Random): {
                auto target = make_pair(coreid, virtual_page_number);
                if(page_translation.find(target) == page_translation.end()) {
                    // page doesn't exist, so assign a new page
                    // make sure there are physical pages left to be assigned

                    // if physical page doesn't remain, replace a previous assigned
                    // physical page.
                    if (!free_physical_pages_remaining) {
                      physical_page_replacement++;
                      long phys_page_to_read = lrand() % free_physical_pages.size();
                      assert(free_physical_pages[phys_page_to_read] != -1);
                      page_translation[target] = phys_page_to_read;
                    } else {
                        // assign a new page
                        long phys_page_to_read = lrand() % free_physical_pages.size();
                        // if the randomly-selected page was already assigned
                        if(free_physical_pages[phys_page_to_read] != -1) {
                            long starting_page_of_search = phys_page_to_read;

                            do {
                                // iterate through the list until we find a free page
                                // TODO: does this introduce serious non-randomness?
                                ++phys_page_to_read;
                                phys_page_to_read %= free_physical_pages.size();
                            }
                            while((phys_page_to_read != starting_page_of_search) && free_physical_pages[phys_page_to_read] != -1);
                        }

                        assert(free_physical_pages[phys_page_to_read] == -1);

                        page_translation[target] = phys_page_to_read;
                        free_physical_pages[phys_page_to_read] = coreid;
                        --free_physical_pages_remaining;
                    }
                }

                // SAUGATA TODO: page size should not always be fixed to 4KB
                return (page_translation[target] << 12) | (addr & ((1 << 12) - 1));
            }
            default:
                assert(false);
        }

    }

private:

    int calc_log2(int val){
        int n = 0;
        while ((val >>= 1))
            n ++;
        return n;
    }
    int slice_lower_bits(long& addr, int bits)
    {
        int lbits = addr & ((1<<bits) - 1);
        addr >>= bits;
        return lbits;
    }
    bool get_bit_at(long addr, int bit)
    {
        return (((addr >> bit) & 1) == 1);
    }
    void clear_lower_bits(long& addr, int bits)
    {
        addr >>= bits;
    }
    long lrand(void) {
        if(sizeof(int) < sizeof(long)) {
            return static_cast<long>(rand()) << (sizeof(int) * 8) | rand();
        }

        return rand();
    }
};

} /*namespace ramulator*/

#endif /*__MEMORY_H*/