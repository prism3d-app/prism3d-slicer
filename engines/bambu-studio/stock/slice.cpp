#include "Format/bbs_3mf.hpp"
#include "Model.hpp"
#include "Print.hpp"
#include "Utils.hpp"
#include "factory-settings.hpp"

#include <algorithm>
#include <array>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <tbb/global_control.h>
#include <tbb/task_arena.h>
#include <unordered_map>
#include <utility>
#include <vector>

namespace {
using namespace Slic3r;
namespace probe_fs = std::filesystem;

void validate(Print &print)
{
    std::vector<StringObjectException> warnings;
    const auto error = print.validate(&warnings);
    for (const auto &warning : warnings)
        std::fprintf(stderr, "Stock validation warning: %s\n", warning.string.c_str());
    if (!error.string.empty())
        throw std::runtime_error(error.string);
}

PlateData describe_plate(const Print &print, DynamicPrintConfig &config,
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

void verify_fixture_mesh(const TriangleMesh &box)
{
    std::ifstream input("/sdk-box.mesh", std::ios::binary);
    for (const auto &face : box.its.indices) {
        for (int corner : face) {
            std::array<float, 3> received;
            const auto &expected = box.its.vertices[corner];
            if (!input.read(reinterpret_cast<char *>(received.data()), received.size() * sizeof(float)) ||
                !std::equal(received.begin(), received.end(), expected.data()))
                throw std::runtime_error("Only the stock H3C box mesh is supported");
        }
    }
    if (input.peek() != std::char_traits<char>::eof())
        throw std::runtime_error("Unexpected bytes after the H3C box mesh");
    input.close();
    probe_fs::remove("/sdk-box.mesh");
}

void run_fixture(bool sdk)
{
    const probe_fs::path root = "/tmp/bambu-h3c";
    if (!probe_fs::create_directory(root))
        throw std::runtime_error("Cannot create private slice directory");
    const auto gcode = (root / "box.gcode").string();
    const auto archive = (root / "box.3mf").string();
    set_temporary_dir(root.string());
    auto config = factory_fixture::h3c_settings(root.string());

    Model model;
    ScopeGuard cleanup([&] { model.remove_backup_path_if_exist(); });
    auto box = make_cube(8, 8, 1);
    if (sdk)
        verify_fixture_mesh(box);
    // The release CLI imports already-placed STL vertices. Apply the accepted
    // plate translation before Model centers the volume, not to the instance.
    box.translate(128, 132, 0);
    auto *object = model.add_object("Box", "", std::move(box));
    object->add_instance();

    auto plate = slice_plate(model, config, gcode);
    write_project(model, config, plate, archive);
    // The replay host reads and removes both outputs from MEMFS on exit.
}
}

int main(int argc, char **argv)
{
    try {
        const bool sdk = argc == 2 && std::string_view(argv[1]) == "--sdk-box";
        if (argc != 1 && !sdk)
            throw std::runtime_error("Unexpected Bambu fixture mode");
        // Stock thread setup waits for every slot reported by the active arena.
        constexpr int slots = 2;
        tbb::global_control limit(tbb::global_control::max_allowed_parallelism, slots);
        tbb::task_arena(slots).execute([&] { run_fixture(sdk); });
    } catch (const std::exception &error) {
        std::fprintf(stderr, "%s\n", error.what());
        return 1;
    }
}
