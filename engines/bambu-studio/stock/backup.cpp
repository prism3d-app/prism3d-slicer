#include "Model.hpp"
#include "Utils.hpp"

#include <emscripten.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

// Copy this small test artifact out of MEMFS for an independent ZIP/XML check.
EM_JS(void, write_archive_evidence, (const char *bytes, unsigned size, bool project), {
    const path = project ? "/work/box-project.3mf" : "/work/object-backup.zip";
    require("node:fs").writeFileSync(path, HEAPU8.slice(bytes, bytes + size));
});

namespace {
namespace probe_fs = std::filesystem;
using namespace std::chrono_literals;

template<class Ready>
bool drain_backup_tasks_until(Ready ready, std::chrono::seconds budget = 5s)
{
    const auto deadline = std::chrono::steady_clock::now() + budget;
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

bool export_archive(const probe_fs::path &path, bool project)
{
    const auto size = probe_fs::file_size(path);
    if (size == 0 || size > 1024 * 1024)
        return false;
    std::vector<char> bytes(size);
    if (!std::ifstream(path, std::ios::binary).read(bytes.data(), bytes.size()))
        return false;
    write_archive_evidence(bytes.data(), bytes.size(), project);
    return true;
}

bool backs_up_box(Slic3r::Model &model, const probe_fs::path &backup)
{
    auto *box = model.add_object("box", "", Slic3r::make_cube(2, 3, 5));
    box->add_instance(); // The stock model schedules the mesh backup here.
    const auto id = model.get_object_backup_id(*box);
    const auto path = backup / "3D/Objects" / ("object_" + std::to_string(id) + ".model");
    return drain_backup_tasks_until([&] { return probe_fs::is_regular_file(path); }, 10s) &&
        export_archive(path, false);
}

bool cancels_project(Slic3r::StoreParams options, const std::string &path)
{
    options.path = path.c_str();
    bool requested_cancel = false;
    options.proFn = [&](int stage, int, int, bool &cancel) {
        if (stage == Slic3r::EXPORT_STAGE_ADD_MODELS)
            cancel = requested_cancel = true;
    };
    return !Slic3r::store_bbs_3mf(options) && requested_cancel &&
        !probe_fs::exists(path) && !probe_fs::exists(path + ".tmp");
}

bool writes_project(Slic3r::Model &model, const probe_fs::path &root)
{
    const auto path = (root / "box.3mf").string();
    Slic3r::DynamicPrintConfig config;
    config.option<Slic3r::ConfigOptionFloat>("layer_height", true)->value = 0.25;
    Slic3r::PlateData plate;
    plate.plate_index = 0;
    plate.objects_and_instances.emplace_back(0, 0);
    // Supply fixed pixels so the writer can emit both referenced thumbnails.
    Slic3r::ThumbnailData thumbnail;
    thumbnail.set(2 * PLATE_THUMBNAIL_SMALL_WIDTH, 2 * PLATE_THUMBNAIL_SMALL_HEIGHT);
    std::fill(thumbnail.pixels.begin(), thumbnail.pixels.end(), 255);

    Slic3r::StoreParams options;
    options.path = path.c_str();
    options.model = &model;
    options.config = &config;
    options.plate_data_list.push_back(&plate);
    options.thumbnail_data.push_back(&thumbnail);
    options.strategy = Slic3r::SaveStrategy::Zip64 | Slic3r::SaveStrategy::SplitModel;
    return Slic3r::store_bbs_3mf(options) && export_archive(path, true) && probe_fs::remove(path) &&
        cancels_project(options, (root / "cancelled.3mf").string());
}

bool has_backup_layout(const probe_fs::path &backup)
{
    return probe_fs::is_directory(backup / "3D/Objects") &&
        probe_fs::is_directory(backup / "Metadata") && probe_fs::is_regular_file(backup / "lock.txt");
}

bool creates_and_removes_backup(const probe_fs::path &root)
{
    probe_fs::path backup;
    bool wrote_archive;
    {
        Slic3r::Model model;
        model.set_need_backup();
        backup = model.get_backup_path();
        wrote_archive = has_backup_layout(backup) && backs_up_box(model, backup) && writes_project(model, root);
    }

    const auto relative = backup.lexically_relative(root);
    return drain_backup_tasks_until([&] { return !probe_fs::exists(backup); }) && wrote_archive &&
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
        std::fputs("Bambu backup or project export did not complete its lifecycle\n", stderr);
        return 3;
    }
    probe_fs::remove_all(root);
    std::puts("Stock Bambu wrote a mesh backup and a project 3MF, and cleaned up after cancellation");
}
