#pragma once
#include <algorithm>
#include <oneapi/tbb/detail/_serial.h>

namespace oneapi::tbb {
template<class Iterator, class... Compare>
void parallel_sort(Iterator first, Iterator last, Compare... compare)
{
    std::sort(first, last, compare...);
}
}
