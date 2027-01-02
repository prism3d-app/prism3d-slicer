#pragma once

#include "PresetBundle.hpp"
#include "Utils.hpp"

#include <cstdio>
#include <stdexcept>
#include <string>

namespace factory_fixture {
using namespace Slic3r;

inline const Preset &select_system(PresetCollection &collection, const std::string &name)
{
    collection.select_preset_by_name(name, true);
    const auto &preset = collection.get_selected_preset();
    if (preset.name != name || !preset.is_system || !preset.vendor || preset.vendor->id != "BBL")
        throw std::runtime_error("Missing BBL factory preset: " + name);
    return preset;
}

inline DynamicPrintConfig h3c_settings(const std::string &scratch)
{
    set_resources_dir("/factory");
    set_data_dir(scratch);
    PresetBundle bundle;
    const auto [substitutions, count] = bundle.load_vendor_configs_from_json(
        "/factory/profiles", "BBL", PresetBundle::LoadSystem, ForwardCompatibilitySubstitutionRule::Disable);
    if (count != 2576 || !substitutions.empty())
        throw std::runtime_error("Unexpected BBL factory catalog or preset substitutions");
    std::printf("Stock Bambu factory presets: %zu loaded, zero substitutions\n", count);

    const auto &printer = select_system(bundle.printers, "Bambu Lab H3C 0.4 nozzle");
    const auto &process = select_system(bundle.prints, printer.config.opt_string("default_print_profile"));
    const auto &materials = printer.config.option<ConfigOptionStrings>("default_filament_profile")->values;
    if (materials.size() != 1)
        throw std::runtime_error("Expected one factory filament for H3C");
    const auto &filament = select_system(bundle.filaments, materials.front());
    const PresetWithVendorProfile machine{printer, printer.vendor};
    if (!is_compatible_with_printer({process, process.vendor}, machine) ||
        !is_compatible_with_printer({filament, filament.vendor}, machine) ||
        !is_compatible_with_print({filament, filament.vendor}, {process, process.vendor}, machine))
        throw std::runtime_error("Incompatible BBL factory presets");
    bundle.filament_presets = {filament.name};

    // Resolve the rack from the selected printer, without history or a device.
    bundle.nozzle_inventory.select_printer(bundle.printers);
    auto &project = bundle.project_config;
    project.set_deserialize_strict("curr_bed_type", "Cool Plate");
    project.set_deserialize_strict("filament_colour", "#00AE42");
    // One filament has no transitions.
    project.option<ConfigOptionFloats>("flush_volumes_matrix", true)->values = {0};
    auto config = bundle.full_config_secure();
    // Use the CLI's dense slot indices without an AMS nozzle assignment.
    config.option<ConfigOptionInts>("extruder_nozzle_slot")->values.clear();
    config.option<ConfigOptionInts>("ams_nozzle_idx")->values = {-1};
    return config;
}
}
