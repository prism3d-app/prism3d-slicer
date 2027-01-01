// Link-only compatibility in the isolated probe. Browser pthreads have no
// native debugger names. Report that explicitly instead of fabricating names.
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
