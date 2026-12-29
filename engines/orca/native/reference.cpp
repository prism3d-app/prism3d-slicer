// A fixed native oracle, not a general file loader or CLI. Independent of
// the browser's 3MF reader: apply the known build transform to the STL box.
// Unlike wasm-ld, the ELF linker retains NSVGUtils in the static closure.
#define NANOSVG_IMPLEMENTATION
#include <nanosvg/nanosvg.h>

#include "cli_config.hpp"
#include "model_input.hpp"
#include <libslic3r/Format/STL.hpp>
#include <libslic3r/GCode/GCodeProcessor.hpp>
#include <libslic3r/Utils.hpp>

#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace {
std::string preset(const std::string &relative)
{
    std::ifstream file("/resources/profiles/Snapmaker/" + relative);
    if (!file)
        throw std::runtime_error("Missing U1 preset");
    return {std::istreambuf_iterator<char>(file), {}};
}

std::vector<float> box(float dx)
{
    // test_support::slicer::box_stl(3), positions only. The bridge writes
    // the same zeroed binary header, normals and attribute words.
    const float vertices[][3] = {
        {33,27,0}, {43,27,0}, {43,35,0}, {33,35,0},
        {33,27,3}, {43,27,3}, {43,35,3}, {33,35,3},
    };
    const int faces[][4] = {
        {0,3,2,1}, {4,5,6,7}, {0,1,5,4}, {1,2,6,5}, {2,3,7,6}, {3,0,4,7},
    };
    std::vector<float> positions;
    for (const auto &[a,b,c,d] : faces)
        for (auto i : {a,b,c,a,c,d}) {
            const auto &[x,y,z] = vertices[i];
            positions.insert(positions.end(), {x + dx, y, z});
        }
    return positions;
}

// Upstream CLI::run (OrcaSlicer.cpp:6991-7052) for this one PLA, four-tool
// plate. Let Print do the actual grouping and tower normalization.
void configure(Slic3r::Print &print, Slic3r::DynamicPrintConfig &plate)
{
    using namespace Slic3r;
    plate.option<ConfigOptionEnum<FilamentMapMode>>("filament_map_mode", true)->value = fmmAutoForFlush;
    plate.option<ConfigOptionStrings>("extruder_ams_count", true)->values.assign(4, "1#0|4#1");
    plate.option<ConfigOptionInts>("filament_map", true)->values.resize(1, 1);
    DynamicPrintConfig slot;
    slot.option<ConfigOptionStrings>("filament_type", true)->values = {plate.opt_string("filament_type", 0u)};
    slot.option<ConfigOptionStrings>("filament_colour", true)->values = {"#FFFFFFFF"};
    slot.option<ConfigOptionBools>("filament_is_support", true)->values = {0};
    std::vector<std::vector<DynamicPrintConfig>> tools(4, std::vector<DynamicPrintConfig>(4, slot));
    print.set_extruder_filament_info(tools);
    print.set_plate_origin(Vec3d::Zero());
    print.set_plate_index(0);
}

void slice(Slic3r::Model &model, muon::PreparedConfig &settings, const std::string &path)
{
    using namespace Slic3r;
    if (model.update_print_volume_state(muon::plate_build_volume(settings.print_config)) != 1)
        throw std::runtime_error("Reference box outside build area");
    Print print;
    auto plate = settings.print_config;
    plate.apply(settings.extra_config, true);
    configure(print, plate);
    print.apply(model, plate);
    print.set_no_check_flag(false);
    print.is_BBL_printer() = false;
    print.set_check_multi_filaments_compatibility(true);
    std::vector<StringObjectException> warnings;
    auto error = print.validate(&warnings);
    if (!error.string.empty() || !warnings.empty() || print.empty())
        throw std::runtime_error("U1 validation failed: " + error.string);
    Model::setExtruderParams(settings.print_config, 1);
    Model::setPrintSpeedTable(settings.print_config, print.config());
    print.process();
    if (!print.get_conflict_string().empty())
        throw std::runtime_error("U1 path conflict");
    GCodeProcessorResult result;
    print.export_gcode(path, &result, nullptr);
    if (result.gcode_check_result.error_code)
        throw std::runtime_error("Unprintable U1 path");
}

void reference(const std::string &name)
{
    const auto base = "/evidence/" + name;
    muon::JobDirGuard scratch(muon::make_job_dir("settings"));
    auto settings = muon::prepare_config(
        preset("machine/Snapmaker U1 (0.4 nozzle).json"),
        preset("process/0.20 Standard @Snapmaker U1 (0.4 nozzle).json"),
        {preset("filament/Generic PLA @U1 0.4 nozzle.json")}, scratch.path());
    settings.print_config.save_to_json(base + ".json", "project_settings", "project", "2.5.5");
    const auto input = base + ".stl";
    muon::write_binary_stl(input, box(name == "original" ? 0 : 30));
    Slic3r::Model model;
    if (!Slic3r::load_stl(input.c_str(), &model, "box.stl") || model.objects.size() != 1)
        throw std::runtime_error("Failed to load reference box");
    model.add_default_instances();
    model.objects.front()->ensure_on_bed();
    model.objects.front()->input_file = "box.stl";
    model.objects.front()->instances.front()->use_loaded_id_for_label = true;
    slice(model, settings, base + ".gcode");
    const auto bytes = std::filesystem::file_size(base + ".gcode");
    if (!bytes || bytes > 512 * 1024)
        throw std::runtime_error("Invalid U1 toolpath size");
}
}

int main(int argc, char **argv)
{
    if (argc != 2 || (std::string(argv[1]) != "original" && std::string(argv[1]) != "moved"))
        return 2;
    try {
        Slic3r::set_resources_dir("/resources");
        Slic3r::set_temporary_dir("/tmp");
        Slic3r::set_logging_level(1);
        reference(argv[1]);
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "Native U1 reference failed: " << error.what() << '\n';
        return 1;
    }
}
