#pragma once
#include <oneapi/tbb/detail/_serial.h>

namespace oneapi::tbb {
template<class... Tasks>
void parallel_invoke(Tasks... tasks)
{
    (tasks(), ...);
}
}
