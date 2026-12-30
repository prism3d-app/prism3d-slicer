#include <libslic3r/ArrangeHelper.hpp>
#include <ctime>
#include <wasi/api.h>

namespace Slic3r {
// The fixed fixture is layer-by-layer only. Keep the conditional in
// Print::process and fail closed if it ever requests the Z3-backed check.
std::optional<std::pair<std::string, std::string>> check_seq_conflict(const Model &, const ConfigBase &)
{
    throw ExceptionCannotAttemptSeqArrange();
}
} // namespace Slic3r

extern "C" {
// Qhull samples CPU time for diagnostics and wall time for its run ID.
// Return the C "unavailable" indicators. Qt uses the default geometry seed.
clock_t __wrap_clock() { return clock_t(-1); }
time_t __wrap_time(time_t *out)
{
    if (out)
        *out = time_t(-1);
    return time_t(-1);
}

// Dead branches of the linked libraries must not add host capabilities.
void __wrap___wasi_proc_exit(__wasi_exitcode_t) { __builtin_trap(); }
__wasi_errno_t __wrap___wasi_clock_time_get(__wasi_clockid_t, __wasi_timestamp_t, __wasi_timestamp_t *)
{
    __builtin_trap();
}
__wasi_errno_t __wrap___wasi_fd_read(__wasi_fd_t, const __wasi_iovec_t *, size_t, __wasi_size_t *)
{
    __builtin_trap();
}
int __wrap___syscall_dup3(int, int, int) { __builtin_trap(); }
}
