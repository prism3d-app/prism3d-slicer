// Fixed STL + system presets only. The .inc files are extracted from
// the pinned Snapmaker_Orca.cpp, not from the desktop application's headers.
#include "Preset.hpp"
#include "Utils.hpp"
#include <boost/filesystem.hpp>
#include <boost/log/trivial.hpp>
#include <boost/nowide/iostream.hpp>

using namespace Slic3r;

namespace {
#include "defaults.inc"

constexpr int filament_count = 1;

// Snapmaker_Orca.cpp:2654-2761, restricted to one system filament, slot 1.
// Per-filament vectors use element zero, while machine/process settings
// retain their entire flow/nozzle vectors via the CLI's update_full_config.
void apply_filament(DynamicPrintConfig &project, DynamicPrintConfig &filament,
                    const std::string &name, const std::string &id)
{
    load_default_gcodes_to_config(filament, Preset::TYPE_FILAMENT);
    project.option<ConfigOptionStrings>("filament_settings_id", true)->values = {name};
    project.option<ConfigOptionStrings>("filament_ids", true)->values = {id};
    filament.erase("filament_settings_id");
    const std::set<std::string> metadata = {
        "compatible_prints", "compatible_printers", "model_id", "dev_model_name"
    };
    for (const auto &key : filament.keys()) {
        const auto *source = filament.option(key);
        if (source->is_scalar()) {
            if (key == "compatible_printers_condition") {
                auto *group = project.option<ConfigOptionStrings>("compatible_machine_expression_group", true);
                group->values.resize(filament_count + 2);
                group->set_at(source, 1, 0);
            } else if (key == "compatible_prints_condition") {
                auto *group = project.option<ConfigOptionStrings>("compatible_process_expression_group", true);
                group->values.resize(filament_count);
                group->set_at(source, 0, 0);
            }
        } else if (!metadata.count(key)) {
            auto *dest = dynamic_cast<ConfigOptionVectorBase *>(project.option(key, true));
            if (!dest)
                throw std::runtime_error("invalid filament key " + key);
            dest->set_at(source, 0, 0);
        }
    }
}

DynamicPrintConfig initialize()
{
    DynamicPrintConfig m_print_config;
    // Original load_config_file, update_full_config and project slot setup.
#include "load.inc"
    auto load_system = [&](const std::string &kind, DynamicPrintConfig &config, std::string &id) {
        std::string type, name, from;
        if (load_config_file(kind + ".json", config, type, name, id, from) ||
            type != kind || from != "system" || name.empty())
            throw std::runtime_error("invalid system " + kind);
        return name;
    };
    DynamicPrintConfig machine, process, pla;
    std::string id;
    machine.set("printer_settings_id", load_system("machine", machine, id), true);
    process.set("print_settings_id", load_system("process", process, id), true);
    const auto filament = load_system("filament", pla, id);
    load_default_gcodes_to_config(machine, Preset::TYPE_PRINTER);
    std::set<std::string> differences;
    if (update_full_config(m_print_config, machine, differences, true))
        throw std::runtime_error("machine update failed");
    m_print_config.option<ConfigOptionStrings>("print_compatible_printers", true)->values =
        process.option<ConfigOptionStrings>("compatible_printers", true)->values;
    if (update_full_config(m_print_config, process, differences, true))
        throw std::runtime_error("process update failed");
    apply_filament(m_print_config, pla, filament, id);

    // CLI color check (reject GUI flush calculation), bed override, FFF
    // normalization and two-way synchronization with FullPrintConfig.
    DynamicPrintConfig m_extra_config;
    m_extra_config.set_deserialize_strict("curr_bed_type", "Textured PEI Plate");
    auto printer_technology = get_printer_technology(machine);
#include "finish.inc"
    return m_print_config;
}
}

int main()
{
    set_resources_dir("/vendor/resources");
    set_data_dir("/tmp");
    set_logging_level(2);
    const auto config = initialize();
    config.save_to_json("project.json", "project_settings", "project", Snapmaker_VERSION);
    void slice_boxes(const DynamicPrintConfig &);
    slice_boxes(config);
}
