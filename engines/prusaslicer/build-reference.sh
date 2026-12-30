#!/bin/sh
# Use identical targets and link options for the locked and proposal builds.
set -eu
printf '%s\n' \
    "add_executable($1 /port/$2)" \
    "target_include_directories($1 PRIVATE /port)" \
    "target_link_libraries($1 PRIVATE libslic3r TBB::tbb)" \
    "target_link_options($1 PRIVATE -Wl,--gc-sections)" >> CMakeLists.txt
cmake --build /build -j1 --target "$1"
