#include "fixture.hpp"

#include <cassert>
#include <limits>

using namespace prism3d::prusa;
using namespace stock_plan;

int main()
{
    static_assert(selections == 6);
    const unsigned bed_widths[] = {300, 250, 180};
    for (unsigned code = 0; code < 12; ++code) {
        const Request request{code};
        const unsigned index = (code % 6) / 2;
        assert(request.valid());
        assert(request.selection() == code % 6);
        assert(request.presets() == stock[index]);
        assert(request.format() == (code % 2 ? Format::bgcode : Format::gcode));
        assert(request.x() == (code < 6 ? 33 : 175));
        assert(request.x() < bed_widths[index]);
        assert((request.x() + width > bed_widths[index]) == (code == 10 || code == 11));
    }
    assert(!Request{12}.valid());
    assert(!Request{std::numeric_limits<unsigned>::max()}.valid());
}
