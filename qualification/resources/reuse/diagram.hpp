#pragma once

// One disposable serial worker. Retain at most one diagram, never the
// caller's segments (which point into temporary polygons), graph or paths.
namespace Slic3r::Arachne::reuse {
static bool enabled = false;
static int hits = 0, builds = 0;
static Polygons previous;
static std::shared_ptr<const VD> saved;

extern "C" EMSCRIPTEN_KEEPALIVE void enable_reuse() { enabled = true; }
extern "C" EMSCRIPTEN_KEEPALIVE int reuse_hits() { return hits; }
extern "C" EMSCRIPTEN_KEEPALIVE int diagram_builds() { return builds; }

static bool eligible(const Polygons &polys, size_t segment_count)
{
    return enabled && meter::in_perimeters && polys.size() == 1 &&
           segment_count >= 3 && segment_count <= 256;
}

static std::shared_ptr<const VD> diagram(const Polygons &polys, const std::vector<PolygonsSegmentIndex> &segments)
{
    const bool candidate = eligible(polys, segments.size());
    // Polygon equality compares every integer point in order. Even a
    // cyclic shift changes source indices. Consume a hit once, in place:
    // cells/edges/vertices have internal pointers and must never be copied.
    if (candidate && saved && previous == polys) {
        ++hits;
        return std::move(saved);
    }
    saved.reset();
    auto fresh = std::make_shared<VD>();
    if (meter::in_perimeters)
        ++builds;
    {
        meter::Timer timer{meter::voronoi};
        fresh->construct_voronoi(segments.cbegin(), segments.cend(), true);
    }
    if (candidate && fresh->get_state() == VD::State::REPAIR_NOT_NEEDED) {
        previous = polys;
        saved = fresh;
    }
    return fresh;
}
}
