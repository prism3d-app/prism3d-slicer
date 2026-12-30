#include <wasi/api.h>

// Linking musl FILE brings in standard-stream callbacks even though the
// codec only uses memory streams. Make any descriptor use fatal locally.
extern "C" {
// musl's setlocale(LC_ALL, "") branch would read the environment. Only
// explicit "C" is supported; make even an accidental lookup fatal.
char *__wrap_getenv(const char *)
{
    __builtin_trap();
}

__wasi_errno_t __wrap___wasi_fd_write(__wasi_fd_t, const __wasi_ciovec_t *, size_t, __wasi_size_t *)
{
    __builtin_trap();
}
__wasi_errno_t __wrap___wasi_fd_seek(__wasi_fd_t, __wasi_filedelta_t, __wasi_whence_t, __wasi_filesize_t *)
{
    __builtin_trap();
}
__wasi_errno_t __wrap___wasi_fd_close(__wasi_fd_t)
{
    __builtin_trap();
}
}
