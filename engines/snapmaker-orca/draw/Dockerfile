FROM scan_observer AS draw_observer
COPY draw/draw.hpp draw/instrument.sh /tmp/probe/
RUN --network=none sh probe/instrument.sh /vendor/src/libslic3r/Fill FillRectilinear.cpp probe/draw.cpp && \
    printf '%s\n' \
        'list(REMOVE_ITEM units "${core}/Fill/FillRectilinear.cpp")' \
        'set_property(TARGET pipeline PROPERTY SOURCES ${units} project.cpp slice.cpp draw.cpp)' \
        'set_source_files_properties(draw.cpp PROPERTIES INCLUDE_DIRECTORIES "${core}/Fill")' \
        >> probe/CMakeLists.txt && \
    cmake --build build -j1

FROM monotonic AS draw_module
COPY draw/draw.hpp src/libslic3r/Fill/
COPY draw/instrument.sh .
RUN --network=none sh instrument.sh src/libslic3r/Fill mono.cpp src/libslic3r/Fill/draw.cpp && \
    em++ @flags scan.cpp src/libslic3r/Fill/draw.cpp *.o --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 \
        -sALLOW_MEMORY_GROWTH=0 -sINITIAL_MEMORY=16777216 -sSTACK_SIZE=1048576 \
        -sMALLOC=emmalloc -sEXPORTED_FUNCTIONS=_input,_output,_scan,_draw -o draw.wasm

FROM checked_scan AS draw_digests
COPY --from=draw_observer /tmp/build/pipeline draw-observer
COPY --from=draw_module /mesh/draw.wasm .
RUN --network=none sha256sum draw-observer draw.wasm && wc -c draw-observer draw.wasm

FROM draw_digests AS checked_draw
COPY draw/draw.sha256 .
RUN --network=none sha256sum -c draw.sha256

FROM scan_project AS draw_project
COPY --from=checked_draw /candidate/draw-observer /bin/draw-observer
COPY --from=checked_draw /candidate/draw.sha256 /

FROM scan_browser AS draw_browser
COPY --from=checked_draw /candidate/draw.wasm /candidate/draw.sha256 ./
COPY draw/compare-draw.mjs .
