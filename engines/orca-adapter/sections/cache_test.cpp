#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <vector>

// Only the value types consumed by the cache. The build compiles both
// patched translation units with Orca's own types.
using coord_t = std::int64_t;
namespace Slic3r::Arachne {
using Polygons = std::vector<std::vector<int>>;
struct Line {
    int inset_idx;
    bool is_odd, is_closed;
    std::vector<int> junctions;
    std::size_t size() const { return junctions.size(); }
};
using VariableWidthLines = std::vector<Line>;
struct WallToolPathsParams {
    float min_bead_width, min_feature_size, min_length_factor;
    float wall_transition_length, wall_transition_angle, wall_transition_filter_deviation;
    int wall_distribution_count;
    bool is_top_or_bottom_layer;
    coord_t wall_maximum_resolution, wall_maximum_deviation;
};
}
#include "cache.hpp"

using namespace Slic3r::Arachne;
using namespace Slic3r::Arachne::sections;
const Polygons ring{{10, 20, 30}};
const Paths raw{{{0, true, false, {7, 8, 9}}}};
const Key params{1, 2, 3, 0.0, true, 4, 5, 0.4, 0.6, 2, 6, 7, 0.1, 8, 9, 10, 1e-6,
                 1, 0.2, {0.34f, 0.1f, 0.5f, 0.4f, 10.f, 0.2f, 1, false, 11, 12}};

static void exercise(const Key &key, const Polygons &outline, bool hit)
{
    bool generated = false;
    Paths result;
    Cache::generate(key, outline, result, [&] {
        generated = true;
        result = raw;
    });
    assert(hit != generated);
    assert(same_lines(result.at(0), raw.front()));
    result.front().front().junctions.clear(); // e.g. caller stitches in place
}

static void different_inputs()
{
    Cache scope;
    exercise(params, ring, false);
    exercise(params, ring, false);
    exercise(params, ring, true);
    exercise(params, ring, true);
    assert(calls == 4 && checks == 1 && hits == 2);
    exercise(params, {{20, 30, 10}}, false);
    exercise(params, {{30, 20, 10}}, false);
    exercise(params, {{10, 20, 31}}, false);
    exercise(params, ring, true);
}

template<class Member>
static void must_miss(Member change)
{
    Cache scope;
    exercise(params, ring, false);
    exercise(params, ring, false);
    Key other = params;
    change(other);
    exercise(other, ring, false);
    exercise(other, ring, false);
    exercise(other, ring, true);
    exercise(params, ring, true);
}

static void different_passes()
{
    // Hold the entire outline fixed. Change one factory or skeleton input.
    for (auto field : {&Key::outer, &Key::inner, &Key::transition, &Key::minimum_width,
                       &Key::minimum_feature, &Key::inset, &Key::step, &Key::filter_distance,
                       &Key::deviation})
        must_miss([field](Key &key) { ++(key.*field); });
    for (auto field : {&Key::angle, &Key::split, &Key::add, &Key::strategy_angle, &Key::scale,
                       &Key::layer_height})
        must_miss([field](Key &key) { key.*field = std::nextafter(key.*field, 1.0); });
    must_miss([](Key &key) { key.angle = -0.0; });
    must_miss([](Key &key) { key.thin = false; });
    must_miss([](Key &key) { key.max_beads = 4; });
    must_miss([](Key &key) { ++key.inset_count; });
    must_miss([](Key &key) { ++key.distribution; });
}

static void different_policy()
{
    // Hold even the scaled and clamped inputs fixed.
    using Policy = WallToolPathsParams;
    for (auto field : {&Policy::min_bead_width, &Policy::min_feature_size, &Policy::min_length_factor,
                       &Policy::wall_transition_length, &Policy::wall_transition_angle,
                       &Policy::wall_transition_filter_deviation})
        must_miss([field](Key &key) { key.source.*field = std::nextafter(key.source.*field, 100.f); });
    must_miss([](Key &key) { key.source.is_top_or_bottom_layer = true; });
    must_miss([](Key &key) { ++key.source.wall_distribution_count; });
    must_miss([](Key &key) { ++key.source.wall_maximum_resolution; });
    must_miss([](Key &key) { ++key.source.wall_maximum_deviation; });
}

static void different_outputs()
{
    for (auto changed : std::vector<Paths>{
             {}, {{{1, true, false, {7, 8, 9}}}}, {{{0, false, false, {7, 8, 9}}}},
             {{{0, true, true, {7, 8, 9}}}}, {{{0, true, false, {8, 7, 9}}}},
             {{{0, true, false, {7, 8}}}}, {{raw.front().front(), raw.front().front()}}}) {
        Cache scope;
        exercise(params, ring, false);
        Paths result;
        try {
            Cache::generate(params, ring, result, [&] { result = changed; });
            assert(false);
        } catch (const std::runtime_error &) {}
    }
}

static void bounds()
{
    Cache scope;
    assert(!fits({}));
    assert(!fits(Paths(5, raw.front())));
    assert(!fits({VariableWidthLines(65, raw.front().front())}));
    auto large = raw;
    large.front().front().junctions.resize(16384);
    assert(fits(large));
    large.push_back(raw.front());
    assert(!fits(large));
    for (int i = 0; i < 3; ++i) {
        exercise(params, {{1, 2, 3}, {4, 5, 6}}, false);
        exercise(params, {std::vector<int>(257)}, false);
        Paths occupied = raw;
        bool generated = false;
        Cache::generate(params, ring, occupied, [&] { generated = true; });
        assert(generated);
    }
    for (int i = 0; i < 24; ++i) {
        exercise(params, {{1, 2, i + 3}}, false);
        exercise(params, {{1, 2, i + 3}}, false);
    }
    exercise(params, {{1, 2, 3}}, true);
    exercise(params, {{1, 2, 99}}, false);
    exercise(params, {{1, 2, 3}}, false);
}

// Work-count control, not a claim about the real slicer's prepared outlines.
static void repeating_sections()
{
    Cache scope;
    const int start_calls = calls, start_checks = checks, start_hits = hits;
    for (int layer = 0; layer < 700; ++layer) {
        for (int island = 0; island < 9; ++island) {
            const Polygons outline{{1, 2, island + 3}};
            auto single = params;
            single.source.is_top_or_bottom_layer = layer == 0 || layer == 699;
            const bool hit = layer >= 3 && layer < 699;
            exercise(single, outline, hit);
            if (layer == 699) continue;
            auto full = single;
            full.inset_count = 2;
            full.max_beads = 4;
            exercise(full, outline, hit);
        }
    }
    assert(calls - start_calls == 12591);
    assert(checks - start_checks == 18);
    assert(hits - start_hits == 12528);
}

int main()
{
    exercise(params, ring, false); // outside the perimeter loop
    different_inputs();
    different_passes();
    different_policy();
    different_outputs();
    bounds();
    repeating_sections();
    try {
        Cache scope;
        Paths paths;
        Cache::generate(params, ring, paths, [] { throw std::runtime_error("cancel"); });
        assert(false);
    } catch (const std::runtime_error &) {}
    Cache retry;
    exercise(params, ring, false);
}
