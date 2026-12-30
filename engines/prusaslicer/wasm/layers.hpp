#pragma once

#include <libslic3r/TriangleMesh.hpp>
#include <libslic3r/TriangleMeshSlicer.hpp>

namespace prism3d::prusa {

// Private test wire: 15 layers, each a count of regions, then for each
// region a contour and a counted list of holes. Each ring is a count and
// signed XY pairs in Prusa's internal units. Both targets are little-endian.
using Layers = std::vector<Slic3r::ExPolygons>;

template<class Write>
bool export_layers(const Layers &layers, Write write)
{
    const auto word = [&](int32_t value) {
        return write(reinterpret_cast<const char *>(&value), sizeof(value));
    };
    const auto ring = [&](const Slic3r::Polygon &polygon) {
        if (!word(polygon.points.size()))
            return false;
        for (const auto &p : polygon.points)
            if (!word(p.x()) || !word(p.y()))
                return false;
        return true;
    };
    for (const auto &layer : layers) {
        if (!word(layer.size()))
            return false;
        for (const auto &region : layer) {
            if (!ring(region.contour) || !word(region.holes.size()))
                return false;
            for (const auto &hole : region.holes)
                if (!ring(hole))
                    return false;
        }
    }
    return true;
}

} // namespace prism3d::prusa
