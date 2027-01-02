#pragma once

#include "PrintConfig.hpp"

#include <cstdio>
#include <map>
#include <stdexcept>
#include <string>

namespace project_fixture {
inline std::map<std::string, std::string> apply_preset(
    Slic3r::DynamicPrintConfig &config, const char *file, const char *type)
{
    Slic3r::DynamicPrintConfig preset;
    Slic3r::ConfigSubstitutionContext context(Slic3r::Disable);
    std::map<std::string, std::string> metadata;
    std::string reason;
    if (preset.load_from_json(file, context, false, metadata, reason) != 0 ||
        !reason.empty() || !context.empty())
        throw std::runtime_error(std::string("Cannot load pinned preset: ") + file + ": " + reason);
    if (metadata.at("type") != type || metadata.at("from") != "system")
        throw std::runtime_error(std::string("Wrong preset kind: ") + file);
    for (const auto &key : context.unrecogized_keys)
        std::printf("Unrecognized Bambu %s preset key: %s\n", type, key.c_str());
    config.apply(preset);
    return metadata;
}

inline Slic3r::DynamicPrintConfig h3c_settings()
{
    Slic3r::DynamicPrintConfig config;
    // PresetBundle also creates dynamic options through apply(). Cloning the
    // static defaults directly can leave enum vectors without their key maps.
    config.apply(Slic3r::FullPrintConfig::defaults());
    const auto machine = apply_preset(config, "/h3c/machine.json", "machine");
    const auto process = apply_preset(config, "/h3c/process.json", "process");
    const auto filament = apply_preset(config, "/h3c/basic.json", "filament");
    config.set_key_value("printer_settings_id", new Slic3r::ConfigOptionString(machine.at("name")));
    config.set_key_value("print_settings_id", new Slic3r::ConfigOptionString(process.at("name")));
    config.option<Slic3r::ConfigOptionStrings>("filament_settings_id", true)->values = {filament.at("name")};
    config.option<Slic3r::ConfigOptionStrings>("filament_ids", true)->values = {filament.at("filament_id")};
    return config;
}
}
