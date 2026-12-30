// Build-only diagnostic for the synthetic H3C pair. No arbitrary coordinates.
#pragma once

#include <cstdio>
#include <cstdlib>
#include <stdexcept>
#include <string_view>

namespace h3c {

inline float seed(unsigned change, float writer_x)
{
    // append_tcr sets toolchange_count to the counter + 1. The H3C
    // template adds another 1 for its Q/O change number.
    if (change < 2 || change > 6)
        throw std::runtime_error("Unexpected H3C change");
    const char *value = std::getenv("BAMBU_ROUTE_CONTROL");
    const std::string_view mode(value ? value : "");
    if (mode == "writer")
        return writer_x;
    if (mode == "zero")
        return 0.f;
    if (mode == "centers")
        return change % 2 == 0 ? 128.f : 146.f;
    throw std::runtime_error("Missing or unexpected H3C control");
}

inline void position(unsigned change, float writer_x, float seed_x, float x, float y)
{
    std::fprintf(stderr, "H3C position Q%u writerX=%.9g seedX=%.9g parsed=%.9g,%.9g\n",
                 change, writer_x, seed_x, x, y);
}

// Keep the actual object-space integer grid and the origin separately.
template<class Points, class Origin>
void route(unsigned change, const Points &points, const Origin &origin)
{
    if (points.empty() || points.size() > 5)
        throw std::runtime_error("Unexpected H3C path");
    std::fprintf(stderr, "H3C route Q%u origin=%.17g,%.17g", change, origin.x(), origin.y());
    for (const auto &p : points)
        std::fprintf(stderr, " %d,%d", int(p.x()), int(p.y()));
    std::fputc('\n', stderr);
}

// Only the timed cool-then-reheat branch, after the skippable-block
// adjustment and final move lookup. IDs precede command insertion.
struct Cooling {
    int last, next;
    unsigned cool_id, nominal_id, heat_id;
    unsigned lower_id;
    float lower_time;
    unsigned selected_id;
    float selected_time;
    float free_gap, heating_start, cooling_time, rate, current, floor;
    int cool;
    float target;

    void report() const
    {
        std::fprintf(stderr,
            "H3C cooling last=%d next=%d coolId=%u nominalId=%u heatId=%u "
            "lower=%u,%.9g selected=%u,%.9g free=%.9g start=%.9g "
            "duration=%.9g rate=%.9g current=%.9g floor=%.9g cool=%d target=%.9g\n",
            last, next, cool_id, nominal_id, heat_id, lower_id, lower_time, selected_id,
            selected_time, free_gap, heating_start, cooling_time, rate, current, floor, cool, target);
    }
};

} // namespace h3c
