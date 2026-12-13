#ifndef __REQUEST_H
#define __REQUEST_H

#include <vector>
#include <functional>
#include <cstdint>

using namespace std;

namespace ramulator
{

class Request
{
public:
    bool is_first_command;
    bool is_pim = false;
    bool is_blp_bypass = false;
    bool is_line_first_half = false;
    uint8_t optype = 0;
    int batch_id = 0;
    long addr;
    // long addr_row;
    vector<int> addr_vec;
    // specify which core this request sent from, for virtual address translation
    int coreid;

    enum class Type
    {
        READ,
        WRITE,
        REFRESH,
        POWERDOWN,
        SELFREFRESH,
        EXTENSION,
        PIM_READ,
        PIM_WRITE,
        MAX
    } type;

    bool is_pim_req() const { return is_pim || type == Type::PIM_READ || type == Type::PIM_WRITE; }

    long arrive = -1;
    long first_cmd_clk = -1;
    long depart = -1;
    function<void(Request&)> callback; // call back with more info

    Request(long addr, Type type, int coreid = 0)
        : is_first_command(true), addr(addr), coreid(coreid), type(type),
      callback([](Request& req){}) {}

    Request(long addr, Type type, function<void(Request&)> callback, int coreid = 0)
        : is_first_command(true), addr(addr), coreid(coreid), type(type), callback(callback) {}

    Request(vector<int>& addr_vec, Type type, function<void(Request&)> callback, int coreid = 0)
        : is_first_command(true), addr_vec(addr_vec), coreid(coreid), type(type), callback(callback) {}

    Request()
        : is_first_command(true), addr(0), coreid(0), type(Type::MAX) {}
};

} /*namespace ramulator*/

#endif /*__REQUEST_H*/

