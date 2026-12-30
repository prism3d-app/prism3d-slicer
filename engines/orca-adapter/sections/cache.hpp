#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <tuple>
#include <vector>

#ifdef __EMSCRIPTEN_PTHREADS__
#error "Section reuse requires the serial perimeter loop"
#endif

namespace Slic3r::Arachne::sections {
using Paths = std::vector<VariableWidthLines>;

// All inputs to the pinned beading factory and skeleton, including the
// global scale used inside both. Never quantize a threshold or angle.
inline std::uint64_t bits(double value)
{
    std::uint64_t result;
    static_assert(sizeof(value) == sizeof(result));
    std::memcpy(&result, &value, sizeof(result));
    return result;
}

struct Key {
    coord_t outer, inner, transition;
    double angle;
    bool thin;
    coord_t minimum_width, minimum_feature;
    double split, add;
    std::size_t max_beads;
    coord_t inset;
    int distribution;
    double strategy_angle;
    coord_t step, filter_distance, deviation;
    double scale;
    std::size_t inset_count;
    double layer_height;
    WallToolPathsParams source;

    // Keep the original policy separate even when scaling or clamping
    // happens to yield identical factory inputs on two wall passes.
    auto policy() const
    {
        return std::make_tuple(inset_count, bits(layer_height), bits(source.min_bead_width),
                               bits(source.min_feature_size), bits(source.min_length_factor),
                               bits(source.wall_transition_length), bits(source.wall_transition_angle),
                               bits(source.wall_transition_filter_deviation), source.wall_distribution_count,
                               source.is_top_or_bottom_layer, source.wall_maximum_resolution,
                               source.wall_maximum_deviation);
    }

    auto values() const
    {
        return std::make_tuple(outer, inner, transition, bits(angle), thin, minimum_width,
                               minimum_feature, bits(split), bits(add), max_beads, inset,
                               distribution, bits(strategy_angle), step, filter_distance,
                               deviation, bits(scale), policy());
    }
};

inline bool same_lines(const VariableWidthLines &a, const VariableWidthLines &b)
{
    if (a.size() != b.size()) return false;
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (a[i].inset_idx != b[i].inset_idx || a[i].is_odd != b[i].is_odd ||
            a[i].is_closed != b[i].is_closed || a[i].junctions != b[i].junctions)
            return false;
    }
    return true;
}

inline bool eligible(const Polygons &outline, const Paths &destination)
{
    return destination.empty() && outline.size() == 1 &&
           outline.front().size() >= 3 && outline.front().size() <= 256;
}

inline bool nonempty_within(std::size_t count, std::size_t limit)
{
    return count > 0 && count <= limit;
}

inline bool fits(const Paths &paths)
{
    if (!nonempty_within(paths.size(), 4)) return false;
    std::size_t remaining = 16384;
    for (const auto &inset : paths) {
        if (!nonempty_within(inset.size(), 64)) return false;
        for (const auto &line : inset) {
            if (!nonempty_within(line.size(), remaining)) return false;
            remaining -= line.size();
        }
    }
    return true;
}

// Aggregate numeric evidence only, read before conformance on a disposable
// SDK worker. No geometry lives outside a single PrintObject perimeter loop.
inline int calls = 0, checks = 0, hits = 0;

class Cache {
    struct Entry {
        Key key;
        Polygons outline;
        Paths paths;
        bool checked;
    };
    std::array<Entry, 24> entries{};
    std::size_t next = 0;
    inline static Cache *active = nullptr;

    Entry *find(const Key &key, const Polygons &outline)
    {
        for (auto &entry : entries)
            if (!entry.paths.empty() && entry.key.values() == key.values() && entry.outline == outline)
                return &entry;
        return nullptr;
    }

    void remember(const Key &key, const Polygons &outline, const Paths &paths)
    {
        if (!fits(paths)) return;
        entries[next] = Entry{key, outline, paths, false};
        next = (next + 1) % entries.size();
    }

    static void verify(Entry &entry, const Paths &paths)
    {
        if (entry.paths.size() != paths.size() ||
            !std::equal(paths.begin(), paths.end(), entry.paths.begin(), same_lines))
            throw std::runtime_error("Arachne section changed on independent regeneration");
        ++checks;
        entry.checked = true;
    }

public:
    Cache()
    {
        if (active) throw std::logic_error("Nested serial perimeter loop");
        active = this;
    }
    ~Cache() { active = nullptr; }
    Cache(const Cache &) = delete;
    Cache &operator=(const Cache &) = delete;

    template<class Generate>
    static void generate(const Key &key, const Polygons &outline, Paths &paths, Generate fresh)
    {
        if (!active) return fresh();
        ++calls;
        if (!eligible(outline, paths)) return fresh();
        Entry *entry = active->find(key, outline);
        if (entry && entry->checked) {
            paths = entry->paths; // Stitching and simplification mutate the caller's copy.
            ++hits;
            return;
        }
        fresh();
        if (entry) verify(*entry, paths);
        else active->remember(key, outline, paths);
    }
};
} // namespace Slic3r::Arachne::sections
