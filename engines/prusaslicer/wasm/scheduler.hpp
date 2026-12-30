#pragma once

// Replaces libslic3r/Thread.hpp only in the serial cross build. There
// is no pool to name, observe or assign QoS. Initialize the sole worker
// at the same two entry points as Print::process and GCodeGenerator.
#include <tbb/parallel_for.h>
#include <clocale>
#include <cstring>
#include <stdexcept>

namespace Slic3r {
inline void name_tbb_thread_pool_threads_set_locale()
{
    if (!std::setlocale(LC_ALL, "C") || std::strcmp(std::localeconv()->decimal_point, "."))
        throw std::runtime_error("C locale required");
}

struct TBBLocalesSetter {
    TBBLocalesSetter() { name_tbb_thread_pool_threads_set_locale(); }
};
} // namespace Slic3r
