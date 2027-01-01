// Same pinned CGAL interval operation on native and WASM. No replacement
// rounding mode or predicate is enabled in either build.
#include <CGAL/Interval_nt.h>

#include <cmath>
#include <cstdio>
#include <limits>

int main()
{
    // The exact sum is halfway between 1 and the next representable double.
    // Volatile operands ensure the addition is evaluated at runtime.
    volatile double one = 1.0;
    volatile double half_ulp = std::numeric_limits<double>::epsilon() / 2;
    const auto interval = CGAL::Interval_nt<true>(one) + CGAL::Interval_nt<true>(half_ulp);
    std::printf("pinned CGAL: [%.17g, %.17g]\n", interval.inf(), interval.sup());
    return interval.inf() == 1.0 && interval.sup() == std::nextafter(1.0, 2.0) ? 0 : 7;
}
