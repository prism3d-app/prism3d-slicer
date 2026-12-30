FROM fill_observer AS scan_observer
COPY scan/observe.hpp /tmp/probe/observe_scan.hpp
RUN --network=none sed -i '/^#include "observe_fill.hpp"/a#include "observe_scan.hpp"' probe/slice.cpp && \
    sed -i '/^    observe_fill(.*name);/a\    observe_scan(*print.get_object(0), name);' probe/slice.cpp && \
    grep -F 'observe_scan(*print.get_object(0), name);' probe/slice.cpp && cmake --build build -j1

FROM domains AS monotonic
COPY scan/scan.cpp scan/extract.sh .
RUN --network=none sh extract.sh && \
    em++ @flags scan.cpp src/libslic3r/Fill/mono.cpp *.o --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 \
        -sALLOW_MEMORY_GROWTH=0 -sINITIAL_MEMORY=16777216 -sSTACK_SIZE=1048576 \
        -sMALLOC=emmalloc -sEXPORTED_FUNCTIONS=_input,_output,_scan -o scan.wasm

FROM checked_fill AS scan_digests
COPY --from=scan_observer /tmp/build/pipeline scan-observer
COPY --from=monotonic /mesh/scan.wasm .
RUN --network=none sha256sum scan-observer scan.wasm && wc -c scan-observer scan.wasm

FROM scan_digests AS checked_scan
COPY scan/scan.sha256 .
RUN --network=none sha256sum -c scan.sha256

FROM fill_project AS scan_project
COPY --from=checked_scan /candidate/scan-observer /bin/scan-observer
COPY --from=checked_scan /candidate/scan.sha256 /

FROM fill_browser AS scan_browser
COPY --from=checked_scan /candidate/scan.wasm /candidate/scan.sha256 ./
COPY scan/compare-scan.mjs .
