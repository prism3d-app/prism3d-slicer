// Configuration only. No plate, printer, or slicing entry point.
#define NANOSVG_IMPLEMENTATION
#include <nanosvg/nanosvg.h>
#include "cli_config.hpp"
#include "model_input.hpp"
#include "project.hpp"
#include <libslic3r/Utils.hpp>
#include <fstream>
#include <stdexcept>

namespace {
void check_rules()
{
    using namespace Slic3r;
    DynamicPrintConfig project;
    auto &defaults = project.option<ConfigOptionEnumsGeneric>("default_nozzle_volume_type", true)->values;
    defaults = {nvtHighFlow, nvtStandard};
    auto &types = project.option<ConfigOptionEnumsGeneric>("nozzle_volume_type", true)->values;
    types.clear();
    u1::initialize_nozzles(project, 3);
    if (types != std::vector<int>{nvtHighFlow, nvtStandard, nvtHighFlow})
        throw std::runtime_error("Short printer list must repeat its first type");
    types = {nvtStandard, nvtHighFlow, nvtStandard};
    u1::initialize_nozzles(project, 2);
    if (types != std::vector<int>{nvtStandard, nvtHighFlow})
        throw std::runtime_error("Project must take precedence and truncate");

    auto &colors = project.option<ConfigOptionStrings>("filament_colour", true)->values;
    colors = {"#123456"};
    if (!u1::grow_palette(project, 3) || u1::grow_palette(project, 2) ||
        colors != std::vector<std::string>{"#123456", "#FFFFFF", "#FFFFFF"})
        throw std::runtime_error("Grow a short palette without replacing or shrinking it");
}

std::string preset(const std::string &path)
{
    std::ifstream file("/resources/profiles/Snapmaker/" + path);
    if (!file)
        throw std::runtime_error("Missing U1 preset");
    return {std::istreambuf_iterator<char>(file), {}};
}
}

int main()
{
    Slic3r::set_resources_dir("/resources");
    Slic3r::set_temporary_dir("/tmp");
    check_rules();
    muon::JobDirGuard scratch(muon::make_job_dir("pair"));
    const auto pla = preset("filament/Generic PLA @U1 0.4 nozzle.json");
    auto settings = muon::prepare_config(
        preset("machine/Snapmaker U1 (0.4 nozzle).json"),
        preset("process/0.20 Standard @Snapmaker U1 (0.4 nozzle).json"),
        {pla, pla}, scratch.path());
    settings.print_config.save_to_json("/evidence/pair.json", "project_settings", "project", "2.5.5");

    // Byte-accounting control only, after recording the real candidate.
    // The CLI calls this earlier, before the full FFF fill (OrcaSlicer.cpp:4294).
    const auto slots = settings.filament_count;
    Slic3r::resize_mixed_filament_metadata(settings.print_config, slots, slots);
    settings.print_config.save_to_json("/evidence/resized.json", "project_settings", "project", "2.5.5");
}
