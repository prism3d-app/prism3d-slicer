#include "PresetBundle.hpp"
#include "Model.hpp"
#include "FlushVolCalc.hpp"
#include "Utils.hpp"
#include "Purge.inc"
#include <tbb/global_control.h>

using namespace Slic3r;

void check_model(Model &, const DynamicPrintConfig &, const std::string &name, size_t count);
void slice_boxes(Model &, DynamicPrintConfig, const std::string &name, const std::string &model_id);

static const Preset &select_system(PresetCollection &collection, const std::string &name)
{
    if (!collection.find_preset(name, false))
        throw std::runtime_error("Unknown preset: " + name);
    collection.select_preset_by_name(name, true);
    const auto &preset = collection.get_selected_preset();
    if (preset.name != name || !preset.is_system || !preset.vendor || preset.vendor->id != "BBL")
        throw std::runtime_error("Not exact system preset: " + name);
    return preset;
}

static bool compatible(const Preset &preset, const Preset &printer)
{
    return is_compatible_with_printer({preset, preset.vendor}, {printer, printer.vendor});
}

static void save(const std::string &file, const Preset &preset)
{
    preset.config.save_to_json(file + ".json", preset.name, "system", SLIC3R_VERSION);
    std::cout << file << " " << preset.setting_id;
    if (!preset.filament_id.empty())
        std::cout << " " << preset.filament_id;
    std::cout << "\n";
}

// As in BambuStudio.cpp:4511-4599, restricted to opaque PLA on a single drive.
static std::vector<double> purge(const DynamicPrintConfig &config)
{
    const auto &ids = config.option<ConfigOptionStrings>("filament_ids")->values;
    if (ids.size() == 1)
        return {0};
    const auto minimum = GUI::get_min_flush_volumes(config, 0);
    const auto variant = config.get_index_for_extruder(1, "printer_extruder_id",
        ExtruderType(config.option<ConfigOptionEnumsGeneric>("extruder_type")->values.at(0)),
        NozzleVolumeType(config.option<ConfigOptionEnumsGeneric>("nozzle_volume_type")->values.at(0)),
        "printer_extruder_variant");
    const auto dataset = config.option<ConfigOptionIntsNullable>("nozzle_flush_dataset")->values.at(variant);
    auto change = [&](int from, int to, unsigned char a, unsigned char b) -> double {
        FlushVolCalculator calc(minimum.at(from), g_max_flush_volume, dataset);
        return calc.calc_flush_vol(ids.at(from), ids.at(to), 255, a, a, a, 255, b, b, b);
    };
    return {0, change(0, 1, 0, 255), change(1, 0, 255, 0), 0};
}

static void check_project(PresetBundle &bundle, const std::string &name, const std::string &model_id)
{
    const bool pair = bundle.filament_presets.size() == 2;
    auto &project = bundle.project_config;
    project.set_deserialize_strict("curr_bed_type", "Textured PEI Plate");
    project.set_deserialize_strict("filament_colour", pair ? "#000000;#FFFFFF" : "#000000");
    project.option<ConfigOptionFloats>("flush_volumes_matrix", true)->values = purge(bundle.full_config(false));
    auto config = bundle.full_config(false);
    if (!config.validate(true).empty())
        throw std::runtime_error("Invalid native settings");
    config.save_to_json(name + ".json", "project_settings", "project", SLIC3R_VERSION);
    Model model;
    check_model(model, config, name, bundle.filament_presets.size());
    slice_boxes(model, config, name, model_id);
    if (name != "P1S") {
        // Same conversion as the 3MF exporter, not the pre-slice settings file.
        auto output = config;
        split_nozzle_stats_for_export(output);
        if (output.opt_string("extruder_nozzle_stats", 0u) != "Standard#9" ||
            output.opt_string("extruder_nozzle_stats_new", 0u) != "Standard#8|TPU285#1")
            throw std::runtime_error("Wrong legacy or current rack summary");
    }
    config.opt_float("layer_height") = 0;
    if (!config.validate(true).count("layer_height"))
        throw std::runtime_error("Invalid height accepted");
}

static void append_material(PresetBundle &bundle, const std::string &name, const std::string &file)
{
    const auto &printer = bundle.printers.get_selected_preset();
    const auto &process = bundle.prints.get_selected_preset();
    const auto &material = select_system(bundle.filaments, name);
    if (!compatible(material, printer) ||
        !is_compatible_with_print({material, material.vendor}, {process, process.vendor}, {printer, printer.vendor}))
        throw std::runtime_error("Incompatible material");
    bundle.filament_presets.push_back(material.name);
    save(file, material);
}

static void resolve(PresetBundle &bundle, const std::string &target)
{
    const auto &printer = select_system(bundle.printers, "Bambu Lab " + target + " 0.4 nozzle");
    const auto *model = PresetUtils::system_printer_model(printer);
    if (!model || model->model_id != (target == "H3C" ? "N10" : "C12"))
        throw std::runtime_error("Wrong model");
    bundle.nozzle_inventory.select_printer(bundle.printers);
    const auto &process = select_system(bundle.prints, printer.config.opt_string("default_print_profile"));
    const auto &names = printer.config.option<ConfigOptionStrings>("default_filament_profile")->values;
    if (!compatible(process, printer) || names.size() != 1)
        throw std::runtime_error("Invalid factory defaults");
    save(target + "_machine", printer);
    save(target + "_process", process);
    bundle.filament_presets.clear();
    append_material(bundle, names.front(), target + "_basic");
    check_project(bundle, target, model->model_id);
    if (target == "H3C") {
        append_material(bundle, "Bambu PLA Matte @BBL H3C", "H3C_matte");
        check_project(bundle, "pair", model->model_id);
    }
}

int main()
{
    tbb::global_control serial(tbb::global_control::max_allowed_parallelism, 1);
    set_resources_dir("/vendor/resources");
    set_data_dir("/tmp");
    set_logging_level(2);
    PresetBundle bundle;
    auto [substitutions, count] = bundle.load_vendor_configs_from_json(
        "/vendor/resources/profiles", "BBL", PresetBundle::LoadSystem,
        ForwardCompatibilitySubstitutionRule::Disable);
    std::cout << count << " loaded, " << substitutions.size() << " substitutions\n";
    if (count != 2576 || !substitutions.empty())
        return 1;
    resolve(bundle, "P1S");
    const auto &source_process = bundle.prints.get_selected_preset();
    const auto &source_material = bundle.filaments.get_selected_preset();
    resolve(bundle, "H3C");
    for (const auto *preset : {&source_process, &source_material})
        if (compatible(*preset, bundle.printers.get_selected_preset()))
            throw std::runtime_error("P1S preset accepted for H3C");
}
