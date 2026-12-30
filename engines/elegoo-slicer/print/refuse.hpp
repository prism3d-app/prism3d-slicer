#pragma once
#include <cstdlib>

namespace Slic3r {
// Diagnostic only. Model destruction must not unwind into a manager-dependent path.
[[noreturn]] void refuse_desktop_backup() noexcept
{
    std::abort();
}
}
