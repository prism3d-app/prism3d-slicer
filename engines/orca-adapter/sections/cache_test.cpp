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
}
#include "cache.hpp"

using namespace Slic3r::Arachne;
using namespace Slic3r::Arachne::sections;
const Polygons ring{{10, 20, 30}};
const Paths raw{{{0, true, false, {7, 8, 9}}}};
const Key params{1, 2, 3, 0.0, true, 4, 5, 0.4, 0.6, 2, 6, 7, 0.1, 8, 9, 10, 1e-6};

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
    auto changed = params;
    changed.max_beads = 4;
    exercise(changed, ring, false);
    changed = params;
    changed.angle = -0.0;
    exercise(changed, ring, false);
    changed = params;
    changed.split = std::nextafter(params.split, 1.0);
    exercise(changed, ring, false);
    changed = params;
    changed.scale *= 10;
    exercise(changed, ring, false);
    exercise(params, ring, true);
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
            exercise(params, outline, layer >= 2);
            if (layer == 699) continue;
            auto full = params;
            full.max_beads = 4;
            exercise(full, outline, layer >= 2);
        }
    }
    assert(calls - start_calls == 12591);
    assert(checks - start_checks == 18);
    assert(hits - start_hits == 12555);
}

int main()
{
    exercise(params, ring, false); // outside the perimeter loop
    different_inputs();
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
