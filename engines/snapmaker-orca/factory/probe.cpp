#include "PresetBundle.hpp"
#include "ExPolygon.hpp"
#include "Tesselate.hpp"
#include "Utils.hpp"

using namespace Slic3r;

static const Preset &select_system(PresetCollection &collection, const std::string &name)
{
    collection.select_preset_by_name(name, true);
    const auto &preset = collection.get_selected_preset();
    if (!preset.is_system || preset.name != name || !preset.vendor || preset.vendor->id != "Snapmaker")
        throw std::runtime_error("not an exact Snapmaker system preset: " + name);
    return preset;
}

static void save(const std::string &kind, const Preset &preset)
{
    preset.config.save_to_json(kind + ".json", preset.name, "system", Snapmaker_VERSION);
}

// PartPlate copies non-rectangular contours verbatim. Both test contours are
// already counter-clockwise or degenerate; no rounding or GL context needed.
static size_t vertices(const Pointfs &points)
{
    ExPolygon poly;
    for (const auto &point : points)
        poly.contour.points.emplace_back(scale_(point.x()), scale_(point.y()));
    return triangulate_expolygon_2f(poly, NORMALS_UP).size();
}

int main()
{
    set_resources_dir("/vendor/resources");
    set_data_dir("/tmp");
    set_logging_level(2);
    PresetBundle bundle;
    auto [substitutions, count] = bundle.load_vendor_configs_from_json(
        "/vendor/resources/profiles", "Snapmaker", PresetBundle::LoadSystem,
        ForwardCompatibilitySubstitutionRule::Disable);
    std::cout << count << " loaded, " << substitutions.size() << " substitutions" << std::endl;
    if (!substitutions.empty() || bundle.has_errors())
        return 1;

    const auto &machine = select_system(bundle.printers, "Snapmaker U1 (0.4 nozzle)");
    const auto &process = select_system(bundle.prints, machine.config.opt_string("default_print_profile"));
    const auto &names = machine.config.option<ConfigOptionStrings>("default_filament_profile")->values;
    if (names.size() != 1)
        throw std::runtime_error("expected one default filament");
    const auto &pla = select_system(bundle.filaments, names.front());
    for (const auto *preset : {&pla, &process})
        if (!is_compatible_with_printer({*preset, preset->vendor}, {machine, machine.vendor}))
            throw std::runtime_error("incompatible: " + preset->name);
    std::cout << machine.setting_id << " " << process.setting_id << " "
              << pla.setting_id << " " << pla.filament_id << std::endl;
    save("machine", machine);
    save("process", process);
    save("filament", pla);
    bundle.filament_presets.assign(1, pla.name);
    bundle.project_config.set_deserialize_strict("curr_bed_type", "Textured PEI Plate");
    const auto config = bundle.full_config();
    if (config.opt_enum<GCodeFlavor>("gcode_flavor") != gcfKlipper)
        throw std::runtime_error("not Klipper");
    const auto &excluded = config.option<ConfigOptionPoints>("bed_exclude_area")->values;
    std::cout << "exclusion vertices: " << vertices(excluded)
              << ", control: " << vertices({{2, 2}, {12, 2}, {2, 12}}) << std::endl;
    config.save_to_json("source.json", "project_settings", "project", Snapmaker_VERSION);
#ifdef SNAPMAKER_PIPELINE
    void slice_boxes(const DynamicPrintConfig &);
    slice_boxes(config);
#endif
}
