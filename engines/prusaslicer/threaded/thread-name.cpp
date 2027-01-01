// Represent the current platform calls in PrusaSlicer's upstream Thread.cpp.
#include <pthread.h>

int main()
{
    char name[16]{};
    return pthread_setname_np(pthread_self(), "slicer") | pthread_getname_np(pthread_self(), name, sizeof name);
}
