// OrcaSlicer 2.5.5, OrcaSlicer.cpp:489-499,3478-3493,3903-3920.
// Fresh project; this fixture accepts no CLI nozzle or colour overrides.
#pragma once

#include <libslic3r/PrintConfig.hpp>

namespace u1 {
inline std::vector<Slic3r::NozzleVolumeType> initialize_nozzles(
    Slic3r::DynamicPrintConfig &project, size_t count)
{
    using namespace Slic3r;
    auto *source = project.option<ConfigOptionEnumsGeneric>("nozzle_volume_type");
    if (!source || source->values.empty())
        source = project.option<ConfigOptionEnumsGeneric>("default_nozzle_volume_type");

    std::vector<NozzleVolumeType> types(count, nvtStandard);
    if (source && !source->values.empty())
        for (size_t i = 0; i < count; ++i)
            types[i] = static_cast<NozzleVolumeType>(source->get_at(i));
    auto &stored = project.option<ConfigOptionEnumsGeneric>("nozzle_volume_type", true)->values;
    stored.assign(types.begin(), types.end());
    return types;
}

inline bool grow_palette(Slic3r::DynamicPrintConfig &project, size_t count)
{
    using namespace Slic3r;
    auto *colors = project.option<ConfigOptionStrings>("filament_colour");
    if (!count || (colors && colors->size() >= count))
        return false;
    // Creating the option seeds Orca's first colour; pad only missing entries.
    project.option<ConfigOptionStrings>("filament_colour", true)->values.resize(count, "#FFFFFF");
    return true;
}
}
