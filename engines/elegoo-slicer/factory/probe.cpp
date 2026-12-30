#include "PresetBundle.hpp"
#include "Utils.hpp"
#include "FlushVolCalc.hpp"
#include "FlushVolumeRules.hpp"
#include "hsv.inc"

namespace Slic3r::GUI {
#include "minimum.inc"
}

using namespace Slic3r;

#ifdef GEOMETRY
void slice_walls(DynamicPrintConfig, const std::string &, bool);
#endif

static const Preset &select_system(PresetCollection &presets, const std::string &name)
{
    presets.select_preset_by_name(name, true);
    const auto &preset = presets.get_selected_preset();
    if (!preset.is_system || preset.name != name || !preset.vendor || preset.vendor->id != "Elegoo")
        throw std::runtime_error("not an exact ELEGOO preset: " + name);
    return preset;
}

static void save(const std::string &target, const std::string &type, const Preset &preset)
{
    preset.config.save_to_json(target + "_" + type + ".json", preset.name, "system", SLIC3R_VERSION);
}

// Fixed, opaque black/white PLA pair, one physical nozzle. No support transitions.
static std::vector<double> flush(const DynamicPrintConfig &config)
{
    const auto minimum = GUI::get_min_flush_volumes(config, 0);
    const auto dataset = config.option<ConfigOptionIntsNullable>("nozzle_flush_dataset")->values.at(0);
    const auto name = config.opt_string("printer_settings_id");
    auto &rules = FlushVolumeRules::instance();
    if (minimum != std::vector<int>{107, 107} || dataset != 0 ||
        rules.lookup(name, "#000000", "#FFFFFF") != 900 ||
        rules.lookup(name, "#FFFFFF", "#000000"))
        throw std::runtime_error("unexpected flush inputs");
    FlushVolCalculator calc(minimum.front(), g_max_flush_volume, dataset);
    auto transition = [&](unsigned char a, unsigned char b) -> double {
        return calc.calc_flush_vol(255, a, a, a, 255, b, b, b, name);
    };
    return {0, transition(0, 255), transition(255, 0), 0};
}

static void export_project(PresetBundle &bundle, const std::string &target)
{
    const bool dual = target == "ECC2";
    auto &project = bundle.project_config;
    project.set_deserialize_strict("wipe_tower_x", "30");
    project.set_deserialize_strict("wipe_tower_y", "170");
    project.set_deserialize_strict("filament_colour", dual ? "#000000;#FFFFFF" : "#000000");
    project.option<ConfigOptionFloats>("flush_volumes_matrix", true)->values =
        dual ? flush(bundle.full_config(false)) : std::vector<double>{0};
    for (bool cool : {false, true}) {
        project.set_deserialize_strict("curr_bed_type", cool ? "Cool Plate" : "Textured PEI Plate");
        bundle.full_config(false).save_to_json(target + (cool ? "_cool.json" : "_textured.json"),
                                               "project_settings", "project", ORCA_COMPATIBLE_VERSION);
#ifdef GEOMETRY
        slice_walls(bundle.full_config(false), target, cool);
#endif
    }
}

static void resolve(PresetBundle &bundle, const std::string &target, const std::string &printer)
{
    const auto &machine = select_system(bundle.printers, printer);
    const auto &process = select_system(bundle.prints, machine.config.opt_string("default_print_profile"));
    const auto &names = machine.config.option<ConfigOptionStrings>("default_filament_profile")->values;
    if (names.size() != 1)
        throw std::runtime_error("expected one default filament");
    const auto &pla = select_system(bundle.filaments, names.front());
    for (const auto *preset : {&pla, &process})
        if (!is_compatible_with_printer({*preset, preset->vendor}, {machine, machine.vendor}))
            throw std::runtime_error("incompatible: " + preset->name);
    save(target, "machine", machine);
    save(target, "process", process);
    save(target, "filament", pla);
    bundle.filament_presets.assign(target == "ECC2" ? 2 : 1, pla.name);
    std::cout << target << " " << machine.setting_id << " " << process.setting_id
              << " " << pla.setting_id << " " << pla.filament_id << "\n";
    export_project(bundle, target);
}

int main()
{
    set_resources_dir("/vendor/resources");
    set_data_dir("/tmp");
    set_logging_level(2);
    PresetBundle bundle;
    auto [substitutions, count] = bundle.load_vendor_configs_from_json(
        "/vendor/resources/profiles", "Elegoo", PresetBundle::LoadSystem,
        ForwardCompatibilitySubstitutionRule::Disable);
    std::cout << count << " loaded, " << substitutions.size() << " substitutions\n";
    if (count != 556 || !substitutions.empty() || bundle.has_errors())
        return 1;
    resolve(bundle, "ECC", "Elegoo Centauri Carbon 0.4 nozzle");
    resolve(bundle, "ECC2", "Elegoo Centauri Carbon 2 0.4 nozzle");
}
