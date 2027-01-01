// A oneTBB runtime control, not a replacement for PrusaSlicer's scheduler.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <thread>
#include <oneapi/tbb/parallel_invoke.h>
#include <oneapi/tbb/task_arena.h>

int main()
{
    std::atomic<int> arrivals{0};
    std::atomic<bool> missed_rendezvous{false};
    std::thread::id threads[2];
    const auto task = [&](unsigned slot) {
        threads[slot] = std::this_thread::get_id();
        ++arrivals;
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(3);
        while (arrivals.load() < 2 && std::chrono::steady_clock::now() < deadline)
            std::this_thread::yield();
        if (arrivals.load() < 2)
            missed_rendezvous.store(true);
    };
    oneapi::tbb::task_arena arena(2);
    arena.execute([&] { oneapi::tbb::parallel_invoke([&] { task(0); }, [&] { task(1); }); });
    if (missed_rendezvous.load() || arrivals.load() != 2 || threads[0] == threads[1]) {
        std::fputs("oneTBB did not rendezvous on two distinct pthreads\n", stderr);
        return 1;
    }
    std::puts("oneTBB dispatched two distinct pthreads");
    return 0;
}
