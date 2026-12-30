#include <cassert>
#include <cstddef>
#include <vector>

namespace Slic3r::Arachne {
struct ExtrusionJunction {
    std::size_t perimeter_index;
    int id;
};
using LineJunctions = std::vector<ExtrusionJunction>;
}

#include "junction_view.hpp"

using namespace Slic3r::Arachne;

// Model the two original copies, trim and append. Compare identities as
// well as indices: a tie must take the adjacent point, not the peak point.
static void compare(const LineJunctions &peak, const LineJunctions &adjacent)
{
    auto expected = peak;
    while (!expected.empty() && !adjacent.empty() &&
           expected.back().perimeter_index <= adjacent.front().perimeter_index)
        expected.pop_back();
    const auto kept = expected.size();
    expected.insert(expected.end(), adjacent.begin(), adjacent.end());

    JunctionView view(peak);
    assert(view.size() == peak.size());
    view.join(adjacent);
    assert(view.size() == expected.size());
    for (auto n = view.size(); n > 0; --n) {
        const auto i = n - 1;
        assert(view[i].id == expected[i].id);
        assert(&view[i] == (i < kept ? &peak[i] : &adjacent[i - kept]));
    }
}

int main()
{
    const std::vector<LineJunctions> lines{
        {}, {{0, 1}}, {{1, 2}}, {{2, 3}, {0, 4}}, {{3, 5}, {2, 6}, {1, 7}, {0, 8}},
        {{2, 9}, {2, 10}, {1, 11}}, {{0, 12}, {2, 13}, {1, 14}},
    };
    for (const auto &peak : lines)
        for (const auto &adjacent : lines)
            compare(peak, adjacent);
}
