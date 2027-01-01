#include "Model.hpp"
#include "Utils.hpp"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <thread>

namespace {
namespace probe_fs = std::filesystem;
using namespace std::chrono_literals;

template<class Ready>
bool drain_backup_tasks_until(Ready ready)
{
    const auto deadline = std::chrono::steady_clock::now() + 5s;
    do {
        Slic3r::run_backup_ui_tasks();
        if (ready())
            return true;
        std::this_thread::sleep_for(5ms);
    } while (std::chrono::steady_clock::now() < deadline);
    return false;
}

bool delivers_backup_notification()
{
    std::atomic<bool> posted{false};
    bool delivered = false;
    Slic3r::set_backup_callback([&](int action) {
        if (action == 0)
            posted.store(true);
        else if (action == 1)
            delivered = posted.load();
    });
    Slic3r::backup_soon();
    const bool result = drain_backup_tasks_until([&] { return delivered; });
    Slic3r::stop_backup();
    return result;
}

bool creates_and_removes_backup(const probe_fs::path &root)
{
    probe_fs::path backup;
    bool created;
    {
        Slic3r::Model model;
        model.set_need_backup();
        backup = model.get_backup_path();
        created = probe_fs::is_directory(backup / "3D/Objects") &&
            probe_fs::is_directory(backup / "Metadata") && probe_fs::is_regular_file(backup / "lock.txt");
    }

    const auto relative = backup.lexically_relative(root);
    return drain_backup_tasks_until([&] { return !probe_fs::exists(backup); }) && created &&
        relative.begin() != relative.end() && *relative.begin() == "bamboo_model";
}
}

int main()
{
    const probe_fs::path root = "/tmp/bambu-backup-probe";
    if (!probe_fs::create_directory(root))
        return 1;
    Slic3r::set_temporary_dir(root.string());
    Slic3r::set_backup_interval(0);
    if (!delivers_backup_notification()) {
        std::fputs("Bambu backup worker did not deliver its callback\n", stderr);
        return 2;
    }
    if (!creates_and_removes_backup(root)) {
        std::fputs("Bambu model backup directory did not complete its lifecycle\n", stderr);
        return 3;
    }
    probe_fs::remove_all(root);
    std::puts("Stock Bambu backup worker delivered its callback and cleaned up a private model directory");
}
