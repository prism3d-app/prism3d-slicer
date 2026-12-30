#pragma once

#include "families/slic3r/adapter.hpp"

#include <vector>

namespace prism3d::prusa {

// Private view of an already prepared job, not a protocol decoder. Only
// the stock single-material combinations below are admitted by this build.
struct Presets {
    std::string model, printer, process, filament;

    bool operator==(const Presets &other) const
    {
        return model == other.model && printer == other.printer &&
               process == other.process && filament == other.filament;
    }
};

inline const std::array<Presets, 3> stock{{
    {"COREONEL", "Prusa CORE One L HF0.4 nozzle",
     "0.20mm SPEED @COREONEL HF0.4", "Prusament PLA @COREONE HF0.4"},
    {"MK4S", "Original Prusa MK4S HF0.4 nozzle",
     "0.20mm SPEED @MK4S HF0.4", "Prusament PLA @MK4S HF0.4"},
    {"MINIIS", "Original Prusa MINI & MINI+ Input Shaper",
     "0.20mm SPEED @MINIIS 0.4", "Prusament PLA @MINIIS"},
}};

enum class Format { gcode, bgcode };

struct Part {
    slic3r::Geometry geometry;
    std::string object_id, part_id;
    unsigned material;
};

struct Plate {
    Presets presets;
    Format format;
    unsigned nozzle_microns;
    std::vector<unsigned> tools;
    std::vector<Part> parts;
};

inline bool supported(const Plate &plate)
{
    if (plate.format != Format::gcode && plate.format != Format::bgcode)
        return false;
    if (plate.nozzle_microns != 400 || plate.tools.size() != 1 || plate.tools.front() != 0)
        return false;
    if (plate.parts.size() != 1 || plate.parts.front().material != 0)
        return false;
    return std::find(stock.begin(), stock.end(), plate.presets) != stock.end();
}

struct Metadata {
    double grams = 0;
    double seconds = 0;
    std::vector<std::string> warnings;
};

struct Artifact {
    Presets presets;
    Format format;
    Metadata metadata;
    std::string bytes;
};

using Outcome = std::variant<Artifact, slic3r::BindingError, slic3r::OutputError>;

} // namespace prism3d::prusa
