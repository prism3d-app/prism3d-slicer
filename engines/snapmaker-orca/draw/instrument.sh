#!/bin/sh
# Same hooks around the original distribution and direction expressions
# on both targets. mono.cpp retains lines 1-2961 of the verified unit.
set -eu
source=$1/FillRectilinear.cpp
echo "3fb0d68f73b43aef7b253d3515c3f410732eab9139201fc16d1b1256acbbacf0  $source" | sha256sum -c -
if test "$2" = mono.cpp; then
    sed -n '1,2961p' "$source" > original.prefix
    sed -n '1,2961p' "$1/$2" > mono.prefix
    cmp original.prefix mono.prefix
fi
sed '
    41i#include "draw.hpp"
    2221s/\&rng)/\&rng, DrawRecord \&trace)/
    2426i\            const auto before_index = rng;
    2426a\            trace.index(before_index, rng, queue.size(), first_idx);
    2427a\            trace.direction(path.back().flipped);
    2913i\            DrawRecord trace;
    2913s/segs, rng);/segs, rng, trace);/
    2913a\            if (params.extrusion_role == erBottomSurface || params.extrusion_role == erTopSolidInfill) trace.finish(layer_id, regions.size(), regions.front().len1, regions.front().len2, path.at(0).flipped);
' "$1/$2" > "$3"
