#pragma once

#include <CGAL/Interval_nt.h>

#include <limits>

inline CGAL::Interval_nt<true> halfway_sum()
{
    // The exact sum is halfway between 1 and the next representable double.
    // Volatile operands ensure the addition is evaluated at runtime.
    volatile double one = 1.0;
    volatile double half_ulp = std::numeric_limits<double>::epsilon() / 2;
    return CGAL::Interval_nt<true>(one) + CGAL::Interval_nt<true>(half_ulp);
}
