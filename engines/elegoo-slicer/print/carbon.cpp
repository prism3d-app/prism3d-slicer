// Build-only link root for ECC04, black.stl, Textured PEI. No caller inputs.
#include "BuildVolume.hpp"
#include "Print.hpp"
#include "PresetBundle.hpp"
#include "Utils.hpp"

using namespace Slic3r;

static const Preset &select(PresetCollection &collection, const std::string &name)
{
    collection.select_preset_by_name(name, true);
    const auto &preset = collection.get_selected_preset();
    if (preset.name != name || !preset.is_system || !preset.vendor || preset.vendor->id != "Elegoo")
        throw std::runtime_error("Unexpected system preset");
    return preset;
}

static void select_carbon(PresetBundle &bundle)
{
    const auto &machine = select(bundle.printers, "Elegoo Centauri Carbon 0.4 nozzle");
    const auto &process = select(bundle.prints, machine.config.opt_string("default_print_profile"));
    const auto &pla = select(bundle.filaments, machine.config.opt_string("default_filament_profile", 0u));
    if (machine.setting_id != "ECC04" || process.setting_id != "PECC04020" || pla.setting_id != "EPLAECC")
        throw std::runtime_error("Unexpected Carbon profile");
    for (const auto *preset : {&process, &pla})
        if (!is_compatible_with_printer({*preset, preset->vendor}, {machine, machine.vendor}))
            throw std::runtime_error("Incompatible Carbon profile");
    bundle.filament_presets = {pla.name};
}

static DynamicPrintConfig settings()
{
    PresetBundle bundle;
    auto [substitutions, count] = bundle.load_vendor_configs_from_json(
        "/vendor/resources/profiles", "Elegoo", PresetBundle::LoadSystem,
        ForwardCompatibilitySubstitutionRule::Disable);
    if (count != 556 || !substitutions.empty() || bundle.has_errors())
        throw std::runtime_error("Unexpected catalog");
    select_carbon(bundle);
    auto &project = bundle.project_config;
    project.set_deserialize_strict("curr_bed_type", "Textured PEI Plate");
    project.set_deserialize_strict("wipe_tower_x", "30");
    project.set_deserialize_strict("wipe_tower_y", "170");
    project.set_deserialize_strict("filament_colour", "#000000");
    project.option<ConfigOptionFloats>("flush_volumes_matrix", true)->values = {0};
    return bundle.full_config(false);
}

static void load_box(Model &model, const DynamicPrintConfig &config)
{
    FullPrintConfig full;
    full.apply(config, true);
    if (full.nozzle_diameter.values != std::vector<double>{0.4} ||
        full.filament_map.values != std::vector<int>{1})
        throw std::runtime_error("Unexpected nozzle or tool mapping");
    if (!load_stl("black.stl", &model) || model.objects.size() != 1)
        throw std::runtime_error("Expected one box");
    model.add_default_instances();
    BuildVolume volume(full.printable_area.values, full.printable_height.value,
                       full.extruder_printable_area.values, full.extruder_printable_height.values);
    if (!volume.valid() || model.update_print_volume_state(volume) != 1)
        throw std::runtime_error("Box outside build volume");
}

int main()
{
    set_resources_dir("/vendor/resources");
    set_data_dir("/tmp");
    const auto config = settings();
    Model model;
    load_box(model, config);
    Print print{};
    print.set_plate_index(0);
    print.set_plate_origin(Vec3d::Zero());
    print.is_BBL_printer() = false;
    print.apply(model, config);
    print.set_no_check_flag(false);
    StringObjectException warning{};
    auto error = print.validate(&warning);
    if (print.empty() || !error.string.empty() || !warning.string.empty())
        throw std::runtime_error("Invalid plate");
    print.process();
    GCodeProcessorResult result;
    print.export_gcode("plate_1.gcode", &result);
}
