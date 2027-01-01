// Exercise the actual PrusaSlicer thread and locale initialization, not a slicer.
#include "Thread.hpp"
#include "Utils.hpp"
#include "LocalesUtils.hpp"

#include <atomic>
#include <cstdio>
#include <oneapi/tbb/parallel_invoke.h>
#include <oneapi/tbb/task_arena.h>

int main()
{
    Slic3r::thread_count = 2;
    Slic3r::save_main_thread_id();
    if (!Slic3r::is_main_thread_active())
        return 1;

    std::atomic<bool> boost_worker{false};
    auto worker = Slic3r::create_thread([&] {
        boost_worker = !Slic3r::is_main_thread_active();
    });
    worker.join();
    if (!boost_worker)
        return 2;

    oneapi::tbb::task_arena arena(2);
    std::atomic<unsigned> locales{0};
    arena.execute([&] {
        // Runs the original pool rendezvous and locale initialization.
        Slic3r::name_tbb_thread_pool_threads_set_locale();
        Slic3r::TBBLocalesSetter observe;
        const auto check = [&] {
            if (Slic3r::is_decimal_separator_point())
                ++locales;
        };
        oneapi::tbb::parallel_invoke(check, check);
    });
    if (locales != 2)
        return 3;
    std::puts("PrusaSlicer initialized Boost.Thread and oneTBB locales");
    return 0;
}
