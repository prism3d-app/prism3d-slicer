#pragma once

#include <emscripten.h>
#include <stdexcept>

// One mesh, one invocation, serial wasm32 only. Nested wall-clock intervals
// are inclusive. Only send counters after a complete layer, never per island.
namespace meter {
inline bool in_perimeters = false;
inline int single = 0, multiple = 0;
inline int limit = 0, refused = 0;
inline double arachne = 0, skeleton = 0, voronoi = 0, paths = 0;

inline void admit(bool one_inset)
{
    // Infill can also call WallToolPaths. Don't charge it to this phase.
    if (!in_perimeters)
        return;
    if (limit && single + multiple >= limit) {
        refused = single + multiple + 1;
        throw std::runtime_error("Diagnostic wall work limit");
    }
    ++(one_inset ? single : multiple);
}

struct Timer {
    double &total;
    const double start = emscripten_get_now();
    ~Timer() { total += emscripten_get_now() - start; }
};

inline void checkpoint(int done, int layers)
{
    if (done > 1 && done % 25 != 0 && done != layers)
        return;
    EM_ASM({
        postMessage({ walls: {
            at: performance.now(), done: $0, layers: $1, single: $2, multiple: $3,
            arachneMs: $4, skeletonMs: $5, voronoiMs: $6, pathsMs: $7
        } });
    }, done, layers, single, multiple, arachne, skeleton, voronoi, paths);
}
}
