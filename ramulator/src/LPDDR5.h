#ifndef __LPDDR5_H
#define __LPDDR5_H

#include "DRAM.h"
#include "Request.h"
#include <vector>
#include <functional>

using namespace std;

namespace ramulator
{

class LPDDR5
{
public:
    static string standard_name;
    enum class Org;
    enum class Speed;
    LPDDR5(Org org, Speed speed);
    LPDDR5(const string& org_str, const string& speed_str);
    
    static map<string, enum Org> org_map;
    static map<string, enum Speed> speed_map;

    /* Level */
    enum class Level : int
    { 
        Channel, Rank, Bank, Row, Column, MAX
    };
    
    static std::string level_str [int(Level::MAX)];

    /* Command */
    enum class Command : int
    { 
        ACT, PRE, PREA, 
        RD,  WR,  RDA,  WRA, 
        REF, REFPB, PDE, PDX, SREF, SREFX, 
        MAX
    };

    string command_name[int(Command::MAX)] = {
        "ACT", "PRE", "PREA", 
        "RD",  "WR",  "RDA",  "WRA", 
        "REF", "REFPB", "PDE", "PDX", "SREF", "SREFX"
    };

    Level scope[int(Command::MAX)] = {
        Level::Row,    Level::Bank,   Level::Rank,   
        Level::Column, Level::Column, Level::Column, Level::Column,
        Level::Rank,   Level::Bank,   Level::Rank,   Level::Rank,   Level::Rank,   Level::Rank
    };

    bool is_opening(Command cmd) 
    {
        switch(int(cmd)) {
            case int(Command::ACT):
                return true;
            default:
                return false;
        }
    }

    bool is_accessing(Command cmd) 
    {
        switch(int(cmd)) {
            case int(Command::RD):
            case int(Command::WR):
            case int(Command::RDA):
            case int(Command::WRA):
                return true;
            default:
                return false;
        }
    }

    bool is_closing(Command cmd) 
    {
        switch(int(cmd)) {
            case int(Command::RDA):
            case int(Command::WRA):
            case int(Command::PRE):
            case int(Command::PREA):
                return true;
            default:
                return false;
        }
    }

    bool is_refreshing(Command cmd) 
    {
        switch(int(cmd)) {
            case int(Command::REF):
            case int(Command::REFPB):
                return true;
            default:
                return false;
        }
    }

    /* State */
    enum class State : int
    {
        Opened, Closed, PowerUp, ActPowerDown, PrePowerDown, SelfRefresh, MAX
    } start[int(Level::MAX)] = {
        State::MAX, State::PowerUp, State::Closed, State::Closed, State::MAX
    };

    /* Translate */
    Command translate[int(Request::Type::MAX)] = {
        Command::RD,  Command::WR,
        Command::REF, Command::PDE, Command::SREF,
        Command::RD,  // EXTENSION
        Command::RD,  // PIM_READ
        Command::WR   // PIM_WRITE
    };

    function<Command(DRAM<LPDDR5>*, Command cmd, int)> prereq[int(Level::MAX)][int(Command::MAX)];

    // SAUGATA: added functions to check for row hits and open rows
    /* Rowhit */
    function<bool(DRAM<LPDDR5>*, Command cmd, int)> rowhit[int(Level::MAX)][int(Command::MAX)];
    function<bool(DRAM<LPDDR5>*, Command cmd, int)> rowopen[int(Level::MAX)][int(Command::MAX)];

    /* Timing */
    struct TimingEntry
    {
        Command cmd;
        int dist;
        int val;
        bool sibling;
    }; 
    vector<TimingEntry> timing[int(Level::MAX)][int(Command::MAX)];

    /* Lambda */
    function<void(DRAM<LPDDR5>*, int)> lambda[int(Level::MAX)][int(Command::MAX)];

    /* Organization */
    enum class Org : int
    {
        LPDDR5_8Gb_x16,
        LPDDR5_12Gb_x16, // Micron Y4BM (Table 3) & Rayson Sec 3.3: 12Gb die, 16 banks, 49152 rows, 2KB page
        MAX
    };

    struct OrgEntry {
        int size;
        int dq;
        int count[int(Level::MAX)];
    } org_table[int(Org::MAX)] = {
        // 8Gb: 16 dq, 16 banks, 32768 rows (1<<15), 1024 raw cols (2KB row size: 64 BL16 bursts * 32B = 2048B)
        {1024, 16, {0, 0, 16, 1<<15, 1<<10}},
        // 12Gb: 1536 MB, 16 dq, 16 banks (BG 4x4 / 16B mode), 49152 rows (3<<14), 1024 raw cols (64 BL16 * 32B = 2048B)
        {1536, 16, {0, 0, 16, 3<<14, 1<<10}},
    }, org_entry;

    void set_channel_number(int channel);
    void set_rank_number(int rank);

    /* Speed */
    enum class Speed : int
    {
        LPDDR5_6400,
        MAX
    };

    enum class RefreshMode : int
    {
        Refresh_1X,
        Refresh_2X,
        Refresh_4X,
        MAX
    } refresh_mode = RefreshMode::Refresh_1X;

    int prefetch_size = 16; // 16n prefetch DDR
    int channel_width = 16; // 16-bit channel width, 32 B access granularity with BL16

    struct SpeedEntry {
        int rate;
        double freq, tCK;
        int nBL, nCCD, nRTRS, nDQSCK;
        int nCL, nRCD, nRPpb, nRPab, nCWL;
        int nRAS, nRC;
        int nRTP, nWTR, nWR;
        int nPPD, nRRD, nFAW;
        int nRFCab, nRFCpb, nREFI;
        int nPBR2PBR, nPBR2ACT;
        int nCKE, nXP;
        int nSR, nXSR;
    } speed_table[int(Speed::MAX)] = {
        // LPDDR5-6400: rate 6400 Mb/s, WCK freq 3200MHz, tCK_sim 0.3125ns (Rayson: 800MHz CK, 4:1 WCK:CK)
        // Core array/CAS timings aligned to JESD209-5C Table 339 (1 CK = 4 WCK):
        // nCL=68 (17 CK), nRCD=60 (15 CK), nRPpb=60 (15 CK), nRPab=68 (17 CK), nCWL=36 (9 CK),
        // nRAS=136 (34 CK), nRC=196 (49 CK), nWR=112 (28 CK).
        // Refresh extensions: nPBR2PBR=288 (90ns) & nPBR2ACT=24 (7.5ns, BG/16B) match Micron Y4BM Table 4 & Rayson Table 2.
        {6400, 3200.0, 0.3125, 8, 4, 2, 2, 68, 60, 60, 68, 36, 136, 196, 24, 24, 112, 4, 16, 64, 672, 320, 12480, 288, 24, 15, 24, 32, 696}
    }, speed_entry;

    int read_latency;

private:
    void init_speed();
    void init_lambda();
    void init_prereq();
    void init_rowhit();
    void init_rowopen();
    void init_timing();
};

} /*namespace ramulator*/

#endif /*__LPDDR5_H*/
