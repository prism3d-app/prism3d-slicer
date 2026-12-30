#pragma once

#include <array>
#include <cstdint>
#include <cstring>
#include <stdexcept>

#ifdef PRUSA_PATTERN_TRACE
#include "pattern-trace.hpp"
#endif

namespace prism3d::prusa::surface_trace {

// Private little-endian observer prefix. Keep exact local coordinates,
// winding, hole order and starting vertex, not just bounds or area.
class Record {
    std::array<char, 16 * 1024> bytes{};
    uint32_t used = 0;
    uint32_t calls = 0;
    bool finished = false;

    template<class T>
    void put(T value)
    {
        if (sizeof(value) > bytes.size() - used)
            throw std::length_error("surface trace overflow");
        std::memcpy(bytes.data() + used, &value, sizeof(value));
        used += sizeof(value);
    }

    void word(uint32_t value) { put(value); }
    void real(double value) { put(value); }

    template<class Point>
    void point(const Point &p)
    {
        word(p.x());
        word(p.y());
    }

    template<class Polygon>
    void ring(const Polygon &polygon)
    {
        word(polygon.points.size());
        for (const auto &p : polygon.points)
            point(p);
    }

    template<class Surface>
    void surface(const Surface &s)
    {
        word(s.surface_type);
        word(s.thickness_layers);
        word(s.extra_perimeters);
        real(s.thickness);
        real(s.bridge_angle);
        ring(s.expolygon.contour);
        word(s.expolygon.holes.size());
        for (const auto &hole : s.expolygon.holes)
            ring(hole);
    }

public:
#ifdef PRUSA_PATTERN_TRACE
    pattern_trace::Record outputs;

    template<class Write>
    bool emit_outputs(Write write) const { return outputs.emit(write, calls); }
#endif

    void reset()
    {
#ifdef PRUSA_PATTERN_TRACE
        outputs.reset();
#endif
        used = calls = 0;
        finished = false;
    }

    template<class Layer>
    void classified(const Layer &layer)
    {
        if (used || layer.regions().size() != 1)
            throw std::runtime_error("unexpected surface trace layer");
        word(layer.id() + 1);
        const auto &surfaces = layer.regions().front()->fill_surfaces();
        word(surfaces.size());
        for (const auto &s : surfaces)
            surface(s);
    }

    // Called after group_fills has applied clipping and pattern overrides
    // and after spacing has been reset for this expolygon.
    template<class Group, class Fill, class Params>
    void pattern(uint32_t index, const Group &group, const Fill &f, const Params &p)
    {
        if (!used || finished)
            throw std::logic_error("fill call outside layer");
        ++calls;
        word(index);
        word(group.region_id);
        word(group.params.extruder);
        word(group.params.pattern);
        word(group.params.bridge);
        real(group.params.bridge_angle);
        real(group.params.density);
        const auto &flow = group.params.flow;
        real(flow.width());
        real(flow.height());
        real(flow.spacing());
        real(flow.nozzle_diameter());
        word(flow.bridge());
        word(f.layer_id);
        real(f.z);
        real(f.angle);
        real(f.spacing);
        real(f.overlap);
        word(f.link_max_length);
        word(f.loop_clipping);
        word(f.bounding_box.defined);
        point(f.bounding_box.min);
        point(f.bounding_box.max);
        real(p.density);
        real(p.anchor_length);
        real(p.anchor_length_max);
        real(p.resolution);
        real(p.layer_height);
        word(p.dont_adjust);
        word(p.monotonic);
        word(p.complete);
        word(p.use_arachne);
        word(p.prefer_clockwise_movements);
        surface(group.surface);
    }

    // make_fills moves each element, not the expolygons vector. Its size
    // still gives the expected number of calls, including clipped groups
    // with none. Require this independent end-of-loop observation.
    template<class Groups>
    void finish(const Groups &groups)
    {
        if (!used || finished)
            throw std::logic_error("unexpected end of fill layer");
        word(groups.size());
        auto remaining = calls;
        for (const auto &group : groups) {
            const auto count = group.expolygons.size();
            if (count > remaining)
                throw std::logic_error("missing fill dispatch");
            remaining -= count;
            word(count);
        }
        if (remaining)
            throw std::logic_error("extra fill dispatch");
        finished = true;
    }

    const char *failure() const
    {
        if (!used)
            return "missing classification";
        return finished ? nullptr : "missing end of fill layer";
    }

    template<class Write>
    bool emit(Write write) const
    {
        return finished && write(reinterpret_cast<const char *>(&used), sizeof(used)) &&
               write(reinterpret_cast<const char *>(&calls), sizeof(calls)) &&
               write(bytes.data(), used);
    }
};

// One serial print at a time. Index by layer, not by scheduler order.
inline constexpr std::array<unsigned, 4> layers{1, 3, 14, 15};
inline std::array<Record, layers.size()> records;

inline void reset()
{
    for (auto &record : records)
        record.reset();
}

template<class Layer>
Record *begin_layer(const Layer &layer)
{
    for (size_t i = 0; i < layers.size(); ++i)
        if (layer.id() + 1 == layers[i]) {
            records[i].classified(layer);
            return &records[i];
        }
    return nullptr;
}

template<class Write, class Point>
bool emit(Write write, const Point &shift)
{
    for (const auto &record : records)
        if (record.failure())
            return false;
#ifdef PRUSA_PATTERN_TRACE
    // The entire locked surface observation remains the trailing stream.
    for (const auto &record : records)
        if (!record.emit_outputs(write))
            return false;
#endif
    const int32_t xy[]{shift.x(), shift.y()};
    if (!write(reinterpret_cast<const char *>(xy), sizeof(xy)))
        return false;
    for (const auto &record : records)
        if (!record.emit(write))
            return false;
    return true;
}

} // namespace prism3d::prusa::surface_trace
