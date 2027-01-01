// Emscripten provides pthreads but not these advisory native debugger names.
// Keep the stock Bambu threading implementation; do not fabricate names.
#include <cerrno>
#include <pthread.h>

extern "C" int __wrap_pthread_setname_np(pthread_t, const char *)
{
    return ENOTSUP;
}

extern "C" int __wrap_pthread_getname_np(pthread_t, char *, size_t)
{
    return ENOTSUP;
}
