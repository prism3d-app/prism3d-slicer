#pragma once

#include <cstddef>

namespace Slic3r::Arachne {

// One side of one quad, read in reverse by connectJunctions. The caller's
// edge_junctions keeps both vectors alive, even when its shared_ptrs move.
class JunctionView {
    const LineJunctions &peak;
    const LineJunctions *outer = nullptr;
    std::size_t kept;

public:
    explicit JunctionView(const LineJunctions &junctions)
        : peak(junctions), kept(peak.size()) {}

    // At most one adjacent edge. Match the upstream pop_back loop, including
    // ties. Never discard a junction from the underlying edge.
    void join(const LineJunctions &adjacent)
    {
        if (adjacent.empty())
            return;
        outer = &adjacent;
        while (kept && peak[kept - 1].perimeter_index <= adjacent.front().perimeter_index)
            --kept;
    }

    std::size_t size() const { return kept + (outer ? outer->size() : 0); }

    const ExtrusionJunction &operator[](std::size_t index) const
    {
        return index < kept ? peak[index] : (*outer)[index - kept];
    }
};

} // namespace Slic3r::Arachne
