#!/bin/sh
# Run on the surface-source stage, not pristine Fill.cpp. Keep the
# sampling expressions, exception handler and winner selection intact.
set -eu
sha256sum -c - <<'PINS'
bc74bcb4efd0d98a20fa0822577f45b5e225b1dc22bbb943a0c9e0ef49116929  Fill.cpp
653ba1750d6edc678fc5ed96a413270de79c295c586ccdfffb20110528c30087  FillRectilinear.cpp
PINS

sed -i \
    -e '1i#define PRUSA_PATTERN_TRACE' \
    -e '560i\            prism3d::prusa::pattern_trace::Call observation(trace ? \&trace->outputs : nullptr, \&surface_fill - surface_fills.data(), \&expoly - surface_fill.expolygons.data(), surface_fill.params.pattern, params.use_arachne);' \
    -e '566i\                observation.caught();' \
    -e '567i\            observation.finish(surface_fill.params.pattern == ipMonotonic, f->spacing, polylines, thick_polylines);' Fill.cpp

# Compare engine states around only the index draw. Reading the chosen
# direction from the new path link needs no extra draw from either state.
sed -i \
    -e '1i#include "/port/pattern-trace.hpp"' \
    -e '2248i\    prism3d::prusa::pattern_trace::Chain observation(regions, queue_initial);' \
    -e '2438i\            const auto before_index = rng;' \
    -e '2439i\            const bool index_advanced = before_index != rng;' \
    -e '2440i\            const bool first_flipped = path.front().flipped;' \
    -e '2564i\            observation.trial(first_idx, index_advanced, first_flipped, path_length);' \
    -e '2567i\                observation.accepted();' \
    -e '2593i\    observation.finish(regions, best_path, best_path_length);' FillRectilinear.cpp
