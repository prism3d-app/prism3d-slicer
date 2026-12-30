#pragma once

#include "PrintConfig.hpp"

struct ObjectLayer {
    double z, height, area;
    std::string trace;
};
using ObjectLayers = std::vector<ObjectLayer>;

void write_paths(const Slic3r::FullPrintConfig &cfg, const Slic3r::DynamicPrintConfig &project,
                 const std::vector<ObjectLayers> &objects, std::ostream &out);
