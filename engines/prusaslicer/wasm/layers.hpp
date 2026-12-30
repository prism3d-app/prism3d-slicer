#pragma once

#include <libslic3r/TriangleMesh.hpp>
#include <libslic3r/TriangleMeshSlicer.hpp>

namespace prism3d::prusa {

// Private test wire: 15 layers, each a count of regions, then for each
// region a contour and a counted list of holes. Each ring is a count and
// signed XY pairs in Prusa's internal units. Both targets are little-endian.
using Layers = std::vector<Slic3r::ExPolygons>;

template<class Items, class Emit>
bool in_order(const Items &items, Emit emit)
{
    for (const auto &item : items)
        if (!emit(item))
            return false;
    return true;
}

template<class Write>
bool export_layers(const Layers &layers, Write write)
{
    const auto word = [&](int32_t value) {
        return write(reinterpret_cast<const char *>(&value), sizeof(value));
    };
    const auto list = [&](const auto &items, auto emit) {
        return word(items.size()) && in_order(items, emit);
    };
    const auto ring = [&](const Slic3r::Polygon &polygon) {
        return list(polygon.points, [&](const auto &p) { return word(p.x()) && word(p.y()); });
    };
    const auto region = [&](const Slic3r::ExPolygon &polygon) {
        return ring(polygon.contour) && list(polygon.holes, ring);
    };
    return in_order(layers, [&](const auto &layer) { return list(layer, region); });
}

} // namespace prism3d::prusa
