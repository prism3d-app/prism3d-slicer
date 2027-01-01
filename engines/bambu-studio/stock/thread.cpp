#include <atomic>
#include <clocale>
#include <cstdio>
#include <optional>
#include <string_view>
#include <boost/filesystem.hpp>
#include <oneapi/tbb/task_arena.h>

#include "Thread.hpp"

namespace {
bool filesystem_control()
{
    namespace fs = boost::filesystem;
    const fs::path root("/tmp/bambu-thread-probe");
    if (!fs::create_directories(root / "Metadata"))
        return false;
    return fs::is_directory(root / "Metadata") && fs::remove_all(root) == 2 && !fs::exists(root);
}
}

int main()
{
    Slic3r::save_main_thread_id();
    if (!Slic3r::is_main_thread_active())
        return 1;

    std::atomic<bool> worker_ok{false};
    auto worker = Slic3r::create_thread([&] {
        worker_ok = !Slic3r::is_main_thread_active() && filesystem_control();
    });
    worker.join();
    if (!worker_ok)
        return 2;

    oneapi::tbb::task_arena arena(2);
    arena.execute([] { Slic3r::name_tbb_thread_pool_threads_set_locale(); });
    if (std::string_view(std::localeconv()->decimal_point) != "." || Slic3r::get_current_thread_name().value_or("?") != "")
        return 3;
    std::puts("Stock Bambu thread startup, Boost worker join, and private directory cleanup passed");
}
