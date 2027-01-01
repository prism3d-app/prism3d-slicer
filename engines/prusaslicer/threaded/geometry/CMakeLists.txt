cmake_minimum_required(VERSION 3.16)
project(prusa_geometry_probe LANGUAGES CXX)

find_package(CGAL REQUIRED)
if(NOT CGAL_USE_GMP OR NOT CGAL_USE_MPFR OR NOT CGAL_WITH_GMPXX)
    message(FATAL_ERROR "The PrusaSlicer geometry probe requires GMP, GMPXX, and MPFR")
endif()
find_package(TBB CONFIG REQUIRED)

add_executable(prusa-geometry probe.cpp /upstream/src/libslic3r/Triangulation.cpp)
target_compile_features(prusa-geometry PRIVATE cxx_std_17)
target_include_directories(prusa-geometry PRIVATE
    /upstream/src /upstream/bundled_deps/localesutils /upstream/bundled_deps/admesh
    /upstream/bundled_deps/semver /upstream/bundled_deps/ankerl
    /work/eigen-3.3.7 /work/cereal-1.3.0/include /boost-headers /work/generated
)
target_link_libraries(prusa-geometry PRIVATE CGAL::CGAL TBB::tbbmalloc)
target_compile_options(prusa-geometry PRIVATE -ffunction-sections -fdata-sections)
target_link_options(prusa-geometry PRIVATE -Wl,--gc-sections)

if(EMSCRIPTEN)
    # CGAL's upstream interval mode for targets without directed rounding.
    # Limit this compatibility option to this disposable target.
    target_compile_definitions(prusa-geometry PRIVATE CGAL_ALWAYS_ROUND_TO_NEAREST)
    target_compile_options(prusa-geometry PRIVATE -pthread -fwasm-exceptions)
    target_link_options(prusa-geometry PRIVATE -pthread -fwasm-exceptions
        -sENVIRONMENT=web,worker -sMODULARIZE=1 -sEXPORT_ES6=1 -sPROXY_TO_PTHREAD=1
        -sPTHREAD_POOL_SIZE=1 -sEXIT_RUNTIME=1 -sINITIAL_MEMORY=67108864
    )
    set_target_properties(prusa-geometry PROPERTIES SUFFIX ".mjs")
endif()
