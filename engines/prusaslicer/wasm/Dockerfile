# Appended to the native recipe by verify.sh. Use its verified sources,
# generated headers and Debian header dependencies, never native objects.
# Emscripten 6.0.10: pin both platform manifests, not a mutable tag.
FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS sdk-arm64
FROM emscripten/emsdk@sha256:d4d9b9a07e28f8795ebca83b4b3bf98febb65f956e1364ac32483eea3d99bd8f AS sdk-amd64
FROM sdk-${TARGETARCH} AS cross
ARG BUILDPLATFORM
ARG TARGETPLATFORM
ARG TARGETARCH
ENV EMCC_CORES=1 BINARYEN_CORES=1
WORKDIR /cross
RUN --network=none test "$BUILDPLATFORM" = "$TARGETPLATFORM" && \
    test "$(dpkg --print-architecture)" = "$TARGETARCH" && \
    test "$(em++ -dumpversion)" = 6.0.10 && \
    test "$(em++ -dumpmachine)" = wasm32-unknown-emscripten && em++ --version
COPY --from=configured /usr/include/boost include/boost/
COPY --from=configured /usr/include/cereal include/cereal/
COPY --from=configured /usr/include/eigen3/Eigen include/Eigen/
COPY --from=configured /usr/include/libqhullcpp include/libqhullcpp/
COPY --from=configured /usr/include/libqhull_r include/libqhull_r/
COPY --from=configured /build/src/libslic3r/libslic3r_version.h include/
COPY --from=configured /src/src/libslic3r src/libslic3r/
COPY --from=configured /src/src/clipper src/clipper/
COPY --from=configured /src/bundled_deps deps/
COPY --from=configured /src/libbgcode-*/src/LibBGCode bg/
COPY --from=configured /usr/local/include/LibBGCode/ include/LibBGCode/
COPY --from=configured /src/heatshrink-0.4.1 heatshrink/
COPY zlib.zip .
RUN --network=none echo '72af66d44fcc14c22013b46b814d5d2514673dda3d115e64b690c1ad636e7b17  zlib.zip' | sha256sum -c - && \
    unzip -q zlib.zip && \
    emcc -O2 -c heatshrink/heatshrink_encoder.c heatshrink/heatshrink_decoder.c && \
    cd zlib-1.3.1 && emcc -O2 -c adler32.c crc32.c deflate.c inflate.c inftrees.c inffast.c \
        trees.c zutil.c compress.c uncompr.c && mv *.o ..
RUN --network=none echo '-std=c++17 -O2 -DNDEBUG -fwasm-exceptions -I. -Isrc -Iinclude -Iinclude/LibBGCode -Ibg -Izlib-1.3.1 -Ideps/admesh -Ideps/ankerl -Ideps/localesutils -Ideps/semver -Ideps/int128 -Ideps/tcbspan -Ideps/fast_float' > flags && \
    em++ @flags -DLibBGCode_VERSION='"0.3.0"' -c bg/core/core.cpp bg/binarize/*.cpp bg/convert/convert.cpp
COPY wasm/serial.hpp .
RUN --network=none mkdir -p include/tbb include/oneapi && ln -s ../tbb include/oneapi/tbb && \
    for header in blocked_range concurrent_vector parallel_for parallel_reduce partitioner \
        scalable_allocator spin_mutex task_arena task_group; do \
        ln -s /cross/serial.hpp "include/tbb/$header.h"; done && \
    printf '%s\n' '#include <mutex>' 'namespace boost { using std::lock_guard; }' > include/boost/thread/lock_guard.hpp && \
    echo '#define BOOST_LOG_TRIVIAL(level) for (; false;) std::cerr' > include/boost/log/trivial.hpp
RUN --network=none em++ @flags -c src/libslic3r/TriangleMeshSlicer.cpp
RUN --network=none em++ @flags -c src/libslic3r/TriangleMesh.cpp
RUN --network=none em++ @flags -c src/libslic3r/clipper.cpp src/libslic3r/ClipperUtils.cpp
RUN --network=none em++ @flags -c src/libslic3r/ExPolygon.cpp src/libslic3r/Polygon.cpp \
    src/libslic3r/MultiPoint.cpp src/libslic3r/Point.cpp src/libslic3r/Polyline.cpp src/libslic3r/Line.cpp

FROM adapter AS comparator
COPY wasm/layers.hpp wasm/reference.cpp /port/
RUN --network=none printf '%s\n' \
        'add_executable(reference /port/reference.cpp)' \
        'target_link_libraries(reference PRIVATE libslic3r TBB::tbb)' \
        'target_link_options(reference PRIVATE -Wl,--gc-sections)' >> CMakeLists.txt && \
    cmake --build /build -j1 --target reference && sha256sum /build/reference

FROM native AS fixtures
COPY --from=comparator /build/reference /reference
COPY wasm/reference.sha256 wasm/fixtures.sh /
CMD ["sh", "/fixtures.sh"]

FROM cross AS schedule
COPY --from=configured /usr/local/include/nanosvg include/nanosvg/
COPY --from=configured /src/src/libseqarrange/include/ include/
COPY wasm/scheduler.hpp src/libslic3r/Thread.hpp
COPY wasm/pipeline.hpp include/tbb/parallel_pipeline.h
# Select the ordered oneAPI interface in GCode.cpp. Boost.Beast's
# thumbnail header transitively includes Asio; no thread or signal API.
RUN --network=none echo '#define TBB_VERSION_MAJOR 2021' > include/tbb/version.h && \
    echo '-Ideps/libigl -Ideps/agg -DBOOST_ASIO_DISABLE_THREADS' >> flags
# The compiler-only build changes the scheduler and planner C++ units
# together, including the precompiled header. Keep the original default.
ARG PLANNER_CXX_OPT=-O0
RUN --network=none case "$PLANNER_CXX_OPT" in -O0|-O2) ;; *) exit 2 ;; esac && \
    echo "Planner C++: $PLANNER_CXX_OPT" && mkdir print && \
    for unit in Print PrintApply PrintBase PrintObject PrintObjectSlice PrintConfig Config Model \
        PerimeterGenerator Fill/Fill SupportSpotsGenerator Support/SupportMaterial \
        Support/TreeModelVolumes Support/TreeSupport Support/OrganicSupport \
        Brim ArrangeHelper GCode/ConflictChecker GCode; do \
        em++ @flags "$PLANNER_CXX_OPT" -c "src/libslic3r/$unit.cpp" -o "print/${unit##*/}.o" || exit 1; done

FROM schedule AS planner
RUN --network=none cp flags schedule-flags && \
    echo "$PLANNER_CXX_OPT -Ideps/prusa_fdm_mixer" >> flags && \
    printf '%s\n' '#include <libslic3r/PrintConfig.hpp>' '#include <libslic3r/ExPolygon.hpp>' > common.hpp && \
    em++ @flags -x c++-header common.hpp -o common.pch && \
    echo '-include-pch common.pch' >> flags
RUN --network=none em++ @flags -c src/clipper/clipper_z.cpp src/libslic3r/BoundingBox.cpp \
    src/libslic3r/Flow.cpp src/libslic3r/Extruder.cpp src/libslic3r/ExtrusionEntity*.cpp \
    src/libslic3r/ExtrusionRole.cpp src/libslic3r/Surface*.cpp src/libslic3r/Layer*.cpp \
    src/libslic3r/PrintRegion.cpp src/libslic3r/MultipleBeds.cpp src/libslic3r/BuildVolume.cpp \
    src/libslic3r/EdgeGrid.cpp
RUN --network=none em++ @flags -c src/libslic3r/Geometry.cpp src/libslic3r/Geometry/ConvexHull.cpp \
    src/libslic3r/Geometry/MedialAxis.cpp src/libslic3r/Geometry/Voronoi.cpp \
    src/libslic3r/Geometry/VoronoiOffset.cpp src/libslic3r/Geometry/VoronoiUtils.cpp \
    src/libslic3r/Geometry/Circle.cpp src/libslic3r/ShortestPath.cpp src/libslic3r/Slicing*.cpp \
    src/libslic3r/BridgeDetector.cpp src/libslic3r/ElephantFootCompensation.cpp \
    src/libslic3r/MutablePolygon.cpp src/libslic3r/Algorithm/*.cpp
RUN --network=none em++ @flags -c src/libslic3r/Arachne/*.cpp src/libslic3r/Arachne/*/*.cpp
# Boost.QVM's runtime-index overload is not a template.
RUN --network=none sed -i 's/::template write_element_idx(/::write_element_idx(/' include/boost/qvm/quat_traits.hpp && \
    em++ @flags -c src/libslic3r/Fill/Fill?*.cpp src/libslic3r/InfillAboveBridges.cpp
COPY wasm/grid.hpp include/tbb/blocked_range2d.h
RUN --network=none for unit in src/libslic3r/Fill/Lightning/*.cpp; do \
        em++ @flags -c "$unit" -o "Lightning${unit##*/}.o" || exit 1; done
COPY --from=configured /usr/include/nlohmann include/nlohmann/
# No entropy or thread-ID source. Refuse a fuzzy extrusion rather than
# inventing random numbers or silently emitting an unfuzzed path.
RUN --network=none sed -i '/thread_local std::random_device rd;/,/return dist(gen);/c\    throw std::runtime_error("fuzzy skin unsupported");' src/libslic3r/Feature/FuzzySkin/FuzzySkin.cpp && \
    em++ @flags -c src/libslic3r/Support/*Common.cpp src/libslic3r/Support/SupportParameters.cpp \
    src/libslic3r/GCode/ExtrusionProcessor.cpp src/libslic3r/GCode/ToolOrdering.cpp \
    src/libslic3r/GCode/WipeTower.cpp src/libslic3r/TriangleSelector.cpp \
    src/libslic3r/MultiMaterialSegmentation.cpp src/libslic3r/Feature/*/*.cpp \
    src/libslic3r/Algorithm/LineSegmentation/LineSegmentation.cpp
RUN --network=none em++ @flags -Ideps/glu-libtess/include -c src/libslic3r/Tesselate.cpp \
    src/libslic3r/ObjectID.cpp src/libslic3r/CustomGCode.cpp src/libslic3r/Color.cpp \
    src/libslic3r/Semver.cpp deps/admesh/admesh/*.cpp deps/localesutils/LocalesUtils.cpp \
    deps/prusa_fdm_mixer/prusa_fdm_mixer.cpp && \
    cd deps/glu-libtess && emcc -DNDEBUG -fwasm-exceptions -I. -Iinclude -c src/dict.c src/geom.c \
        src/memalloc.c src/mesh.c src/normal.c src/priorityq.c src/render.c src/sweep.c src/tess.c \
        src/tessmono.c ../semver/semver.c && mv *.o ../..

FROM planner AS hull
COPY qhull.zip .
RUN --network=none echo 'a378e9a39e718e289102c20d45632f873bfdc58a7a5f924246ea4b176e185f1e  qhull.zip' | sha256sum -c - && \
    unzip -q qhull.zip && cd qhull-8.0.2 && \
    emcmake cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_C_FLAGS_RELEASE="-O0 -DNDEBUG -fwasm-exceptions" \
        -DCMAKE_CXX_FLAGS_RELEASE="-O0 -DNDEBUG -fwasm-exceptions" && \
    cmake --build build -j1 --target qhullstatic_r qhullcpp

FROM hull AS predicates
COPY --from=configured /usr/include/CGAL include/CGAL/
RUN --network=none em++ @flags -DCGAL_DISABLE_GMP -DCGAL_ALWAYS_ROUND_TO_NEAREST \
    -c src/libslic3r/Geometry/VoronoiUtilsCgal.cpp

FROM predicates AS process
# Initialize placeholders against a fixed UTC epoch and no external variables.
RUN --network=none echo '53f5c0dedef4fee3babec240f62a6ec523273dd43371da5cd196cdd3a5f36d78  src/libslic3r/PlaceholderParser.cpp' | sha256sum -c - && \
    sed -i '/this->apply_env_variables();/d; s/^    time(\&rawtime);/    rawtime = 0;/; s/localtime(\&rawtime)/gmtime(\&rawtime)/' src/libslic3r/PlaceholderParser.cpp && \
    em++ @flags -c src/libslic3r/PlaceholderParser.cpp
RUN --network=none em++ @flags -c src/libslic3r/PrincipalComponents2D.cpp src/libslic3r/CustomParametersHandling.cpp
# Use the upstream thumbnail validator without compression, and only the
# UTF-8 and duration helpers from the desktop utility translation unit.
RUN --network=none cd src/libslic3r && \
    echo '503ac3fd8feee4d32d48e44e9c7553f88dd21ee45ab989b6492363ba6cd91636  GCode/Thumbnails.cpp' | sha256sum -c - && \
    echo '15d58a8c05a819598b6a6d05d8c55c2523de44a58ed5f7d7606d4c7e9da05135  utils.cpp' | sha256sum -c - && \
    sed -i '7,9d;16d;22d;28,134d' GCode/Thumbnails.cpp && \
    sed -n '1,8p;19p;82p;215p;851,919p;1037,1090p;1296p' utils.cpp > portable.cpp && \
    sed -i 's@<boost/filesystem.hpp>@<filesystem>@;s/boost::filesystem/std::filesystem/g' PrintBase.cpp && \
    cd ../.. && mv print/ArrangeHelper.o print/GCode.o /tmp/ && \
    em++ @flags -c src/libslic3r/portable.cpp src/libslic3r/GCode/Thumbnails.cpp && \
    em++ @flags -c src/libslic3r/PrintBase.cpp -o print/PrintBase.o
RUN --network=none em++ @flags -c src/libslic3r/GCode/GCodeProcessor.cpp
COPY families/slic3r/*.hpp families/slic3r/
COPY wasm/layers.hpp wasm/mesh.hpp wasm/plan.hpp wasm/module.cpp wasm/deny.cpp wasm/offline.cpp ./
COPY wasm/link-plan.sh .
RUN --network=none em++ @flags -DPRUSA_PLANNER -c module.cpp deny.cpp offline.cpp && \
    sh link-plan.sh plan.wasm && sha256sum plan.wasm && wc -c plan.wasm

# Separate from the post-link experiment. Only inspect module metadata;
# do not instantiate an unreviewed build or serve it to the browser.
FROM process AS compiler
COPY wasm/plan.sha256 wasm/plan-optimized.sha256 ./
RUN --network=none test "$PLANNER_CXX_OPT" = -O2 && \
    mv plan.wasm plan-compiler.wasm && \
    node -e 'const assert = require("node:assert/strict"), { Module } = WebAssembly; \
        const read = require("node:fs").readFileSync; \
        const bytes = read("plan-compiler.wasm"); \
        const digest = require("node:crypto").createHash("sha256").update(bytes).digest("hex"); \
        for (const pin of ["plan.sha256", "plan-optimized.sha256"]) \
            assert.notEqual(digest, read(pin, "utf8").split(" ")[0]); \
        const surface = new Map(Module.exports(new Module(bytes)).map(e => [e.name, e.kind])); \
        assert.equal(surface.get("memory"), "memory"); \
        for (const name of ["_initialize", "input", "output", "exercise"]) \
            assert.equal(surface.get(name), "function");' && \
    sha256sum plan-compiler.wasm > proposed.sha256

FROM scratch AS compiler-digest
COPY --from=compiler /cross/proposed.sha256 /

# Reuse the verified compiler objects and offline link policy, not the
# planner entry. An archive lets the linker pull only needed dependencies.
FROM compiler AS config-wasm
COPY wasm/plan-compiler.sha256 selection.hpp ./
COPY config/module.cpp config/options.hpp config/reader.hpp config/record.hpp config/
RUN --network=none sha256sum plan-compiler.wasm && sha256sum -c plan-compiler.sha256 && \
    rm module.o && emar rcs config-core.a print/*.o ./*.o && \
    em++ @flags -c config/module.cpp -o config.o && \
    sh link-plan.sh config.wasm config.o deny.o offline.o config-core.a && \
    node -e 'const assert = require("node:assert/strict"), { Module } = WebAssembly; \
        const read = require("node:fs").readFileSync; \
        const surface = path => Module.exports(new Module(read(path))).map(e => [e.name, e.kind]).sort(); \
        assert.deepEqual(surface("config.wasm"), surface("plan-compiler.wasm"));' && \
    wc -c config.wasm && sha256sum config.wasm > proposed.sha256

FROM scratch AS config-wasm-digest
COPY --from=config-wasm /cross/proposed.sha256 /

# Uninstrumented compiler planner. Replace only the first index expression
# in the pinned unit, not the orientation draw or subsequent trial logic.
FROM compiler AS singleton
COPY wasm/plan-compiler.sha256 wasm/singleton.hpp ./
RUN --network=none sha256sum plan-compiler.wasm && sha256sum -c plan-compiler.sha256 && \
    unit=src/libslic3r/Fill/FillRectilinear.cpp && \
    echo "653ba1750d6edc678fc5ed96a413270de79c295c586ccdfffb20110528c30087  $unit" | sha256sum -c - && \
    sed -i -e '17a#include "singleton.hpp"' \
        -e '2438c\            int first_idx = prism3d::prusa::first_region_index(queue.size(), rng);' "$unit" && \
    echo "0dfa37de84b7d51da5b7d0d710c9be351029a205676466707f6f8de212d218ac  $unit" | sha256sum -c - && \
    em++ @flags -c "$unit" -o FillRectilinear.o && \
    sh link-plan.sh plan-singleton.wasm && \
    node -e 'const assert = require("node:assert/strict"), { Module } = WebAssembly; \
        const read = require("node:fs").readFileSync; \
        const original = read("plan-compiler.wasm"), candidate = read("plan-singleton.wasm"); \
        assert(!original.equals(candidate), "unchanged planner"); \
        const surface = bytes => Module.exports(new Module(bytes)).map(e => [e.name, e.kind]).sort(); \
        assert.deepEqual(surface(candidate), surface(original));' && \
    wc -c plan-compiler.wasm plan-singleton.wasm && sha256sum plan-singleton.wasm > proposed.sha256

FROM scratch AS singleton-digest
COPY --from=singleton /cross/proposed.sha256 /

# Extend only the verified native resolver and singleton planner. The two
# digest targets export no executable and neither candidate is run here.
FROM config-observer AS stock-plan-native
COPY config-reference.sha256 /
RUN --network=none cd /build && sha256sum -c /config-reference.sha256
COPY stock/fixture.hpp stock/reference.cpp /port/stock/
RUN --network=none sh /port/build-reference.sh stock-reference stock/reference.cpp && \
    cd /build && ! cmp -s stock-reference config-reference && \
    wc -c stock-reference && sha256sum stock-reference > proposed.sha256

FROM scratch AS stock-plan-native-digest
COPY --from=stock-plan-native /build/proposed.sha256 /

FROM config-replay AS stock-replay
COPY --from=stock-plan-native /build/stock-reference /
COPY stock/stock-reference.sha256 /
COPY --chmod=0555 stock/run.sh /stock.sh
RUN --network=none sha256sum -c stock-reference.sha256

FROM singleton AS stock-plan-wasm
COPY --from=config-wasm /cross/config.wasm .
COPY --from=config-wasm /cross/config/ config/
COPY wasm/plan-singleton.sha256 config/config.sha256 selection.hpp ./
COPY stock/fixture.hpp stock/wasm.hpp stock/
RUN --network=none sha256sum plan-singleton.wasm config.wasm && \
    sha256sum -c plan-singleton.sha256 config.sha256 && \
    em++ @flags -DPRUSA_STOCK_PLAN -c config/module.cpp -o module.o && \
    sh link-plan.sh plan-stock.wasm && \
    node -e 'const assert = require("node:assert/strict"), { Module } = WebAssembly; \
        const read = require("node:fs").readFileSync; \
        const candidate = read("plan-stock.wasm"); \
        const surface = bytes => Module.exports(new Module(bytes)).map(e => [e.name, e.kind]).sort(); \
        for (const path of ["plan-singleton.wasm", "config.wasm"]) { \
            const control = read(path); \
            assert(!candidate.equals(control)); \
            assert.deepEqual(surface(candidate), surface(control)); \
        }' && \
    wc -c plan-stock.wasm && sha256sum plan-stock.wasm > proposed.sha256

FROM scratch AS stock-plan-wasm-digest
COPY --from=stock-plan-wasm /cross/proposed.sha256 /

# Retain Print::export_gcode only in strict link probes. No new imports,
# stubs, template evaluation or module execution. Only a bounded text report.
FROM stock-plan-wasm AS export-link
COPY stock/plan-stock.sha256 wasm/export_link.py ./
RUN --network=none --mount=type=tmpfs,target=/probe,size=134217728 \
    sha256sum -c plan-stock.sha256 && \
    em++ @flags -c src/libslic3r/GCode/GCodeWriter.cpp -o /probe/GCodeWriter.o && \
    em++ @flags -c src/libslic3r/GCodeReader.cpp -o /probe/GCodeReader.o && \
    python3 -B export_link.py > /probe/report && \
    test "$(wc -c < /probe/report)" -le 131072 && cp /probe/report /export-link.txt

FROM scratch AS export-link-report
COPY --from=export-link /export-link.txt /

# The source hash guards the classification, dispatch and completion
# hooks. Count each group's expolygons before thin fills are appended.
FROM configured AS surface-source
WORKDIR /src/src/libslic3r/Fill
RUN --network=none echo '6b10441f06f16c94dfe573fab6843fe7060a1876ca76f8454ae689e3f936fde7  Fill.cpp' | sha256sum -c - && \
    sed -i -e '1i#include "/port/surface-trace.hpp"' \
        -e '484i\    auto *trace = prism3d::prusa::surface_trace::begin_layer(*this);' \
        -e '555i\            if (trace) trace->pattern(\&surface_fill - surface_fills.data(), surface_fill, *f, params);' \
        -e '618i\    if (trace) trace->finish(surface_fills);' Fill.cpp

FROM comparator AS surface-native
COPY wasm/reference.sha256 /
RUN --network=none cp /build/reference /reference && sha256sum -c /reference.sha256
COPY wasm/surface-trace.hpp /port/
COPY --from=surface-source /src/src/libslic3r/Fill/Fill.cpp src/libslic3r/Fill/
RUN --network=none rm /build/src/libslic3r/CMakeFiles/libslic3r.dir/Fill/Fill.cpp.o && \
    echo 'target_compile_definitions(reference PRIVATE PRUSA_SURFACE_TRACE)' >> CMakeLists.txt && \
    cmake --build /build -j1 --target reference && \
    cd /build && mv reference surface-reference && ! cmp -s /reference surface-reference && \
    wc -c surface-reference && sha256sum surface-reference > proposed.sha256

FROM scratch AS surface-native-digest
COPY --from=surface-native /build/proposed.sha256 /

FROM fixtures AS surface-fixtures
COPY --from=surface-native /build/surface-reference /
COPY wasm/surface.sha256 /
RUN --network=none grep -Ex '[0-9a-f]{64}  surface-reference' surface.sha256 | sha256sum -c -
CMD ["sh", "/fixtures.sh", "--surface"]

FROM compiler AS surface-wasm
COPY wasm/plan-compiler.sha256 .
RUN --network=none sha256sum -c plan-compiler.sha256
COPY wasm/surface-trace.hpp /port/
COPY --from=surface-source /src/src/libslic3r/Fill/Fill.cpp src/libslic3r/Fill/
# Fill.cpp was built in schedule, before the planner precompiled header.
RUN --network=none em++ @schedule-flags "$PLANNER_CXX_OPT" -c src/libslic3r/Fill/Fill.cpp -o print/Fill.o && \
    em++ @flags -I/port -DPRUSA_PLANNER -DPRUSA_SURFACE_TRACE -c module.cpp && \
    sh link-plan.sh plan-surface.wasm && ! cmp -s plan-compiler.wasm plan-surface.wasm && \
    wc -c plan-surface.wasm && sha256sum plan-surface.wasm > proposed.sha256

FROM scratch AS surface-wasm-digest
COPY --from=surface-wasm /cross/proposed.sha256 /

# Pattern diagnostics. Check the already instrumented pair
# before extending it; the original surface drivers remain runnable.
FROM surface-source AS pattern-source
COPY wasm/instrument-pattern.sh .
RUN --network=none sh instrument-pattern.sh

FROM surface-native AS pattern-native
COPY wasm/surface.sha256 /build/
RUN --network=none cd /build && grep -Ex '[0-9a-f]{64}  surface-reference' surface.sha256 | sha256sum -c -
COPY wasm/pattern-trace.hpp /port/
COPY --from=pattern-source /src/src/libslic3r/Fill/Fill.cpp /src/src/libslic3r/Fill/FillRectilinear.cpp src/libslic3r/Fill/
RUN --network=none rm /build/src/libslic3r/CMakeFiles/libslic3r.dir/Fill/Fill.cpp.o \
        /build/src/libslic3r/CMakeFiles/libslic3r.dir/Fill/FillRectilinear.cpp.o && \
    echo 'target_compile_definitions(reference PRIVATE PRUSA_PATTERN_TRACE)' >> CMakeLists.txt && \
    cmake --build /build -j1 --target reference && \
    cd /build && mv reference pattern-reference && ! cmp -s surface-reference pattern-reference && \
    wc -c pattern-reference && sha256sum pattern-reference > proposed.sha256

FROM scratch AS pattern-native-digest
COPY --from=pattern-native /build/proposed.sha256 /

FROM surface-fixtures AS pattern-fixtures
COPY --from=pattern-native /build/pattern-reference /
COPY wasm/pattern.sha256 /
RUN --network=none grep -Ex '[0-9a-f]{64}  pattern-reference' pattern.sha256 | sha256sum -c -
CMD ["sh", "/fixtures.sh", "--pattern"]

FROM surface-wasm AS pattern-wasm
COPY wasm/surface.sha256 .
RUN --network=none grep -Ex '[0-9a-f]{64}  plan-surface\.wasm' surface.sha256 | sha256sum -c -
COPY wasm/pattern-trace.hpp /port/
COPY --from=pattern-source /src/src/libslic3r/Fill/Fill.cpp /src/src/libslic3r/Fill/FillRectilinear.cpp src/libslic3r/Fill/
RUN --network=none em++ @schedule-flags "$PLANNER_CXX_OPT" -c src/libslic3r/Fill/Fill.cpp -o print/Fill.o && \
    em++ @flags -c src/libslic3r/Fill/FillRectilinear.cpp -o FillRectilinear.o && \
    em++ @flags -I/port -DPRUSA_PLANNER -DPRUSA_SURFACE_TRACE -DPRUSA_PATTERN_TRACE -c module.cpp && \
    sh link-plan.sh plan-pattern.wasm && ! cmp -s plan-surface.wasm plan-pattern.wasm && \
    wc -c plan-pattern.wasm && sha256sum plan-pattern.wasm > proposed.sha256

FROM scratch AS pattern-wasm-digest
COPY --from=pattern-wasm /cross/proposed.sha256 /

# Opt-in post-link experiment. Use the pinned SDK's Binaryen on the
# verified planner, without fast math or assumptions about trapping.
FROM process AS optimized
COPY wasm/plan.sha256 .
RUN --network=none sha256sum -c plan.sha256 && \
    /emsdk/upstream/bin/wasm-opt --version && \
    /emsdk/upstream/bin/wasm-opt plan.wasm -O2 --enable-exception-handling \
        --enable-bulk-memory --enable-mutable-globals --enable-sign-ext \
        --enable-nontrapping-float-to-int --enable-multivalue --enable-reference-types --enable-extended-const \
        -o plan-optimized.wasm && \
    node -e 'const assert = require("node:assert/strict"), { Module } = WebAssembly; \
        const read = require("node:fs").readFileSync; \
        const original = read("plan.wasm"), optimized = read("plan-optimized.wasm"); \
        assert(!original.equals(optimized), "unchanged planner"); \
        const candidate = new Module(optimized); \
        const surface = m => Module.exports(m).map(e => [e.name, e.kind]).sort(); \
        assert.deepEqual(Module.imports(candidate), []); \
        assert.deepEqual(surface(candidate), surface(new Module(original)));' && \
    wc -c plan.wasm plan-optimized.wasm && \
    sha256sum plan-optimized.wasm > proposed.sha256

# No candidate module in the output. No instance, fixtures or runtime.
FROM scratch AS optimized-digest
COPY --from=optimized /cross/proposed.sha256 /

FROM schedule AS module
RUN --network=none em++ @flags -c src/libslic3r/GCode/GCodeProcessor.cpp
# Only defer the eager bridge-flow cache warmup (which instantiates
# every pattern). Leave Fill::use_bridge_flow and its lazy lookup intact.
RUN --network=none echo 'bed5d505c1f6c841951d515dc0d8e6ed05a59d68ee0ae733bd2c6f495e5695af  src/libslic3r/Fill/FillBase.cpp' | sha256sum -c - && \
    sed -i '/^static bool use_bridge_flow_initializer = Fill::use_bridge_flow(ipGrid);$/d' src/libslic3r/Fill/FillBase.cpp && \
    em++ @flags -c src/libslic3r/BoundingBox.cpp src/libslic3r/Fill/FillBase.cpp src/libslic3r/Fill/FillRectilinear.cpp
COPY families/slic3r/*.hpp families/slic3r/
COPY wasm/layers.hpp wasm/mesh.hpp wasm/infill.hpp wasm/codec.hpp wasm/module.cpp wasm/deny.cpp ./
RUN --network=none em++ @flags module.cpp deny.cpp *.o --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 \
    -Wl,--wrap=getenv,--wrap=__wasi_fd_write,--wrap=__wasi_fd_seek,--wrap=__wasi_fd_close \
    -sALLOW_MEMORY_GROWTH=0 -sINITIAL_MEMORY=16777216 -sSTACK_SIZE=1048576 \
    -sABORTING_MALLOC=0 -sMALLOC=emmalloc -sEXPORTED_FUNCTIONS=_input,_output,_exercise \
    -o probe.wasm && sha256sum probe.wasm && wc -c probe.wasm && \
    node -e 'require("assert").deepStrictEqual(WebAssembly.Module.imports(new WebAssembly.Module(require("fs").readFileSync("probe.wasm"))), [])'

# Build-only standard library controls. Keep both planner binaries untouched.
FROM configured AS native-choice
COPY wasm/first-choice.cpp .
RUN --network=none clang++ -std=c++17 -O0 -DNDEBUG first-choice.cpp -o choice && ./choice > /native-choice.txt

FROM cross AS wasm-choice
COPY wasm/first-choice.cpp .
RUN --network=none em++ -std=c++17 -O0 -DNDEBUG -fwasm-exceptions first-choice.cpp -o choice.js && \
    node choice.js > /wasm-choice.txt

FROM mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 AS browser-runtime
WORKDIR /test
COPY node_modules/ node_modules/
COPY wasm/run-worker.mjs ./
ENV HOME=/tmp

FROM browser-runtime AS browser-config
COPY --from=config-wasm /cross/config.wasm .
COPY config/config.sha256 config/snapshots.json config/measurements.json ./
COPY config/browser.mjs config/worker.mjs config/verify.mjs ./
RUN --network=none sha256sum -c config.sha256
USER pwuser
CMD ["timeout", "120", "node", "browser.mjs"]

FROM browser-config AS browser-stock
COPY --from=stock-plan-wasm /cross/plan-stock.wasm .
COPY stock/plan-stock.sha256 ./
COPY stock/compare.mjs stock/
COPY wasm/plan-trace.mjs wasm/
RUN --network=none sha256sum -c plan-stock.sha256
CMD ["timeout", "120", "node", "browser.mjs", "--stock-plan"]

FROM browser-runtime AS browser-base
COPY --from=module /cross/probe.wasm .
COPY wasm/module.sha256 .
RUN --network=none sha256sum -c module.sha256
COPY --from=native-choice /native-choice.txt .
COPY --from=wasm-choice /wasm-choice.txt .
COPY wasm/browser.mjs wasm/worker.mjs wasm/plan-trace.mjs ./
CMD ["sh", "-ec", "mkdir /tmp/data; tar xf - --no-same-owner -C /tmp/data; timeout 120 node browser.mjs"]

# Bind the same offline route and worker digest check to the reviewed
# planner, never the proposal. The observer runs only after its control.
FROM browser-base AS browser-compiler
COPY --from=compiler /cross/plan-compiler.wasm .
COPY wasm/plan-compiler.sha256 .
RUN --network=none sha256sum -c plan-compiler.sha256 && \
    ln -s plan-compiler.wasm plan.wasm && ln -s plan-compiler.sha256 plan.sha256
USER pwuser

FROM browser-compiler AS browser-surface
COPY --from=surface-wasm /cross/plan-surface.wasm .
COPY wasm/surface.sha256 wasm/surface-trace.mjs ./
RUN --network=none grep -Ex '[0-9a-f]{64}  plan-surface\.wasm' surface.sha256 | sha256sum -c -
ENV PRUSA_SURFACE=1

FROM browser-surface AS browser-pattern
COPY --from=pattern-wasm /cross/plan-pattern.wasm .
COPY wasm/pattern.sha256 wasm/pattern-trace.mjs ./
RUN --network=none grep -Ex '[0-9a-f]{64}  plan-pattern\.wasm' pattern.sha256 | sha256sum -c -
ENV PRUSA_PATTERN=1

# Keep plan.wasm and plan.sha256 bound to the original compiler control.
FROM browser-pattern AS browser-singleton
COPY --from=singleton /cross/plan-singleton.wasm .
COPY wasm/plan-singleton.sha256 wasm/singleton.mjs ./
RUN --network=none sha256sum -c plan-singleton.sha256
ENV PRUSA_SINGLETON=1

FROM browser-base AS browser-optimized
COPY --from=optimized /cross/plan-optimized.wasm .
COPY wasm/plan-optimized.sha256 .
RUN --network=none sha256sum -c plan-optimized.sha256 && \
    ln -s plan-optimized.wasm plan.wasm && ln -s plan-optimized.sha256 plan.sha256
USER pwuser

FROM browser-base AS browser
COPY --from=process /cross/plan.wasm .
COPY wasm/plan.sha256 .
RUN --network=none sha256sum -c plan.sha256
USER pwuser
