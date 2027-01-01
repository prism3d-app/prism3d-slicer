// Same pinned CGAL interval operation on native and WASM. No replacement
// rounding mode or predicate is enabled in either build.
#include "cgal-interval.hpp"

#include <cmath>
#include <cstdio>

int main()
{
    const auto interval = halfway_sum();
    std::printf("pinned CGAL: [%.17g, %.17g]\n", interval.inf(), interval.sup());
    return interval.inf() == 1.0 && interval.sup() == std::nextafter(1.0, 2.0) ? 0 : 7;
}
