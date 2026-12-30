#!/bin/sh
# Build all four combinations serially. Change just one object at a time.
set -eu
echo 'include(channel.cmake)' >> engine/CMakeLists.txt
variant() {
    cat > engine/channel.cmake <<EOF
set_source_files_properties(\${ORCA_SRC}/src/libslic3r/Flow.cpp
    PROPERTIES COMPILE_OPTIONS "-ffp-contract=$2")
set_source_files_properties(\${ORCA_SRC}/deps_src/clipper2/Clipper2Lib/src/clipper.engine.cpp
    TARGET_DIRECTORY Clipper2 PROPERTIES COMPILE_OPTIONS "-ffp-contract=$3")
EOF
    cmake --build native-build --target reference -j1
    cp native-build/reference "$1"
}
variant neither off off
variant clipping off on
variant both on on
variant spacing on off
