# Extend the wall probe without modifying its source or observation points.
FROM observer AS fill_observer
COPY fill/observe.hpp /tmp/probe/observe_fill.hpp
RUN --network=none sed -i '/^#include "observe.hpp"/a#include "observe_fill.hpp"' probe/slice.cpp && \
    sed -i '/^    observe(.*name);/a\    observe_fill(*print.get_object(0), name);' probe/slice.cpp && \
    grep -F 'observe_fill(*print.get_object(0), name);' probe/slice.cpp && cmake --build build -j1

FROM classic AS domains
COPY fill/fill.hpp .
# PerimeterGenerator.cpp is already digest-checked by walls/extract.sh.
# Single island, no partial top surfaces, gaps or extra perimeters.
RUN --network=none sed -n '1613,1648p;1661,1670p' src/libslic3r/PerimeterGenerator.cpp > domain.inc && \
    em++ @flags -DSNAPMAKER_FILL mesh.cpp walls.cpp *.o --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 \
        -sALLOW_MEMORY_GROWTH=0 -sINITIAL_MEMORY=16777216 -sSTACK_SIZE=1048576 \
        -sMALLOC=emmalloc -sEXPORTED_FUNCTIONS=_input,_output,_slice,_plan,_walls,_domains -o fill.wasm

# Require the locked pair even for digest collection. No new binary runs here.
FROM checked AS fill_digests
COPY --from=fill_observer /tmp/build/pipeline fill-observer
COPY --from=domains /mesh/fill.wasm .
RUN --network=none sha256sum fill-observer fill.wasm && wc -c fill-observer fill.wasm

FROM fill_digests AS checked_fill
COPY fill/fill.sha256 .
RUN --network=none sha256sum -c fill.sha256

FROM wall_project AS fill_project
COPY --from=checked_fill /candidate/fill-observer /bin/fill-observer
COPY --from=checked_fill /candidate/fill.sha256 /

FROM wall_browser AS fill_browser
COPY --from=checked_fill /candidate/fill.wasm /candidate/fill.sha256 ./
