#include "Format/bbs_3mf.hpp"
#include "Model.hpp"
#include "Print.hpp"
#include "Utils.hpp"
#include "project-settings.hpp"

#include <algorithm>
#include <cstdio>
#include <emscripten.h>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <tbb/global_control.h>
#include <tbb/task_arena.h>
#include <unordered_map>
#include <utility>
#include <vector>

EM_JS(void, emit_slice_capture, (const char *data, unsigned size, bool project), {
    const path = project ? "/work/h3c.3mf" : "/work/h3c.gcode";
    require("node:fs").writeFileSync(path, HEAPU8.slice(data, data + size));
});

namespace {
using namespace Slic3r;
namespace probe_fs = std::filesystem;

void capture(const std::string &path, bool project)
{
    std::ifstream input(path, std::ios::binary | std::ios::ate);
    const auto size = input.tellg();
    if (size <= 0 || size > 2 * 1024 * 1024)
        throw std::runtime_error("Missing or oversized slice capture");
    std::vector<char> bytes(static_cast<std::size_t>(size));
    if (!input.seekg(0).read(bytes.data(), bytes.size()))
        throw std::runtime_error("Cannot read slice capture");
    emit_slice_capture(bytes.data(), bytes.size(), project);
}

void validate(Print &print)
{
    std::vector<StringObjectException> warnings;
    const auto error = print.validate(&warnings);
    for (const auto &warning : warnings)
        std::fprintf(stderr, "Stock validation warning: %s\n", warning.string.c_str());
    if (!error.string.empty())
        throw std::runtime_error(error.string);
}

PlateData describe_plate(const Print &print, const DynamicPrintConfig &config,
    GCodeProcessorResult &result, const std::string &gcode)
{
    PlateData plate;
    plate.plate_index = 0;
    plate.objects_and_instances.emplace_back(0, 0);
    plate.printer_model_id = "N10";
    plate.nozzle_diameters = config.option("nozzle_diameter")->serialize();
    plate.gcode_file = gcode;
    plate.is_sliced_valid = true;
    plate.gcode_prediction = std::to_string(int(result.print_statistics.modes[
        size_t(PrintEstimatedStatistics::ETimeMode::Normal)].time));
    plate.gcode_weight = std::to_string(print.print_statistics().total_weight);
    plate.first_layer_time = std::to_string(result.initial_layer_time);
    plate.toolpath_outside = result.toolpath_outside;
    plate.is_support_used = print.is_support_used();
    plate.support_material_on_wipe_tower = print.support_material_on_wipe_tower();
    plate.filament_maps = print.get_filament_maps();
    plate.limit_filament_maps = result.limit_filament_maps;
    plate.parse_filament_info(&result);
    plate.layer_filaments = std::move(result.layer_filaments);
    plate.filament_change_sequence = std::move(result.filament_change_sequence);
    plate.nozzle_change_sequence = std::move(result.nozzle_change_sequence);
    for (auto &info : plate.slice_filaments_info) {
        std::string display;
        info.type = config.get_filament_type(display, info.id);
        info.color = config.opt_string("filament_colour", unsigned(info.id));
        info.filament_id = config.opt_string("filament_ids", unsigned(info.id));
    }
    return plate;
}

PlateData slice_plate(Model &model, DynamicPrintConfig &config, const std::string &gcode)
{
    Print print;
    print.set_plate_origin(Vec3d::Zero());
    print.set_plate_index(0);
    print.apply(model, config);
    validate(print);
    print.set_BBL_Printer(true);
    Model::setExtruderParams(config, model.objects.size());
    Model::setPrintSpeedTable(config, print.config());
    std::unordered_map<std::string, long long> timings;
    print.process(&timings);
    if (!print.get_conflict_string().empty())
        throw std::runtime_error(print.get_conflict_string());

    GCodeProcessorResult result;
    if (print.export_gcode(gcode, &result) != gcode || !print.finished() || result.moves.empty() ||
        result.toolpath_outside || result.filament_printable_reuslt.has_value())
        throw std::runtime_error("Stock H3C slice is incomplete or outside the plate");
    std::printf("Stock Bambu G-code processor: %zu moves, no outside toolpath\n", result.moves.size());
    return describe_plate(print, config, result, gcode);
}

void write_project(Model &model, DynamicPrintConfig &config, PlateData &plate, const std::string &path)
{
    ThumbnailData thumbnail;
    thumbnail.set(2 * PLATE_THUMBNAIL_SMALL_WIDTH, 2 * PLATE_THUMBNAIL_SMALL_HEIGHT);
    std::fill(thumbnail.pixels.begin(), thumbnail.pixels.end(), 255);
    StoreParams options;
    options.path = path.c_str();
    options.model = &model;
    options.config = &config;
    options.plate_data_list = {&plate};
    options.thumbnail_data = {&thumbnail};
    options.strategy = SaveStrategy::Zip64 | SaveStrategy::SplitModel | SaveStrategy::WithGcode;
    if (!store_bbs_3mf(options))
        throw std::runtime_error("Stock Bambu sliced 3MF export failed");
}

void run_fixture()
{
    const probe_fs::path root = "/tmp/bambu-h3c";
    if (!probe_fs::create_directory(root))
        throw std::runtime_error("Cannot create private slice directory");
    const auto gcode = (root / "box.gcode").string();
    const auto archive = (root / "box.3mf").string();
    set_temporary_dir(root.string());
    auto config = project_fixture::h3c_settings();

    Model model;
    ScopeGuard cleanup([&] { model.remove_backup_path_if_exist(); });
    auto *object = model.add_object("Box", "", make_cube(8, 8, 1));
    object->add_instance()->set_offset(Vec3d(128., 132., 0.));

    auto plate = slice_plate(model, config, gcode);
    write_project(model, config, plate, archive);
    capture(gcode, false);
    capture(archive, true);
    probe_fs::remove(gcode);
    probe_fs::remove(archive);
}
}

int main()
{
    try {
        // Stock thread setup waits for every slot reported by the active arena.
        constexpr int slots = 2;
        tbb::global_control limit(tbb::global_control::max_allowed_parallelism, slots);
        tbb::task_arena(slots).execute(run_fixture);
    } catch (const std::exception &error) {
        std::fprintf(stderr, "%s\n", error.what());
        return 1;
    }
}
