# Appended only for the wall candidate. Leave both pinned ELFs and mesh.wasm
# reproducible before branching to the new observer and cross-build.
FROM compiled AS observer
COPY walls/observe.hpp /tmp/probe/
RUN --network=none echo 'fb00d1b5700ef73807d07ccee5bbe9dfb6606ad6e973370c1b7af13da73321bc  build/pipeline' | sha256sum -c - && \
    sed -i '/^void contours/i#include "observe.hpp"' probe/slice.cpp && \
    sed -i '/^    contours(.*name);/a\    observe(*print.get_object(0), name);' probe/slice.cpp && \
    grep -F 'observe(*print.get_object(0), name);' probe/slice.cpp && cmake --build build -j1

FROM mesh AS classic
COPY wasm/mesh.sha256 walls/extract.sh .
RUN --network=none sha256sum -c mesh.sha256 && sh extract.sh && \
    em++ @flags -c src/libslic3r/ClipperUtils.cpp src/libslic3r/ExPolygon.cpp \
        src/libslic3r/ElephantFootCompensation.cpp grid.cpp
RUN --network=none em++ @flags -c src/libslic3r/BoundingBox.cpp src/libslic3r/Point.cpp \
    src/libslic3r/Geometry.cpp src/libslic3r/Line.cpp src/libslic3r/Circle.cpp \
    src/libslic3r/Polyline.cpp src/libslic3r/ExtrusionEntity.cpp
COPY walls/walls.cpp .
RUN --network=none em++ @flags mesh.cpp walls.cpp *.o --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 \
    -sALLOW_MEMORY_GROWTH=0 -sINITIAL_MEMORY=16777216 -sSTACK_SIZE=1048576 \
    -sMALLOC=emmalloc -sEXPORTED_FUNCTIONS=_input,_output,_slice,_plan,_walls -o walls.wasm

FROM vendor AS wall_digests
WORKDIR /candidate
COPY --from=observer /tmp/build/pipeline observer
COPY --from=classic /mesh/walls.wasm .
RUN --network=none sha256sum observer walls.wasm && wc -c observer walls.wasm

FROM wall_digests AS checked
COPY walls/walls.sha256 .
RUN --network=none sha256sum -c walls.sha256

FROM project AS wall_project
COPY --from=checked /candidate/observer /bin/observer
COPY --from=checked /candidate/walls.sha256 /

FROM browser AS wall_browser
COPY --from=checked /candidate/walls.wasm /candidate/walls.sha256 ./
COPY walls/compare.mjs .
