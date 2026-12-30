cmake_minimum_required(VERSION 3.25)
project(snapmaker_print LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(core /vendor/src/libslic3r)
set(deps /vendor/deps_src)
add_compile_definitions(BOOST_ALL_DYN_LINK NDEBUG USE_TBB TBB_USE_CAPTURED_EXCEPTION=0)
add_compile_options(-ffunction-sections -fdata-sections -fsigned-char -ffp-contract=off)
include_directories(/vendor/src ${core} ${deps} ${deps}/libigl ${deps}/libnest2d/include)
include_directories(SYSTEM /usr/include/eigen3 /usr/include/opencascade /cgal/usr/include)
foreach(dep glu-libtess miniz semver qoi)
    add_subdirectory(${deps}/${dep} ${dep})
endforeach()
file(GLOB mesh ${deps}/admesh/*.cpp)
add_library(geometry STATIC ${mesh} ${deps}/clipper/clipper_z.cpp)

# Draw FFF units from the manufacturer's own list, not a different distribution.
file(STRINGS ${core}/CMakeLists.txt units REGEX "^    [A-Za-z0-9_/]+\\.cpp$")
list(TRANSFORM units STRIP)
list(FILTER units EXCLUDE REGEX "^(SLA|Shape/|Format/|GCode/PostProcessor|SSWCPProtocol|AllowlistManager|ProjectTask|BlacklistedLibraryCheck)")
list(FILTER units EXCLUDE REGEX "^(Arrange|Orient|ModelArrange|CutUtils|Emboss|FlushVolCalc|Measure|TriangleMeshDeal|pchheader|Zipper|ExtrusionSimulator|QuadricEdgeCollapse|TriangulateWall)")
list(APPEND units Format/STL.cpp Format/bbs_3mf.cpp IntersectionPoints.cpp Triangulation.cpp)
list(TRANSFORM units PREPEND "${core}/")
add_executable(pipeline ${units} probe.cpp slice.cpp)
target_precompile_headers(pipeline PRIVATE ${core}/Print.hpp)
# Preserve native cereal registration and avoid OCCT Handle / CGAL and RGB collisions.
set_source_files_properties(${core}/Config.cpp ${core}/MixedFilament.cpp
    ${core}/Geometry/VoronoiUtilsCgal.cpp ${core}/IntersectionPoints.cpp
    ${core}/Triangulation.cpp PROPERTIES SKIP_PRECOMPILE_HEADERS ON)
target_compile_definitions(pipeline PRIVATE SNAPMAKER_PIPELINE)
target_link_options(pipeline PRIVATE -fuse-ld=/usr/bin/ld.lld-14 -Wl,--gc-sections,--threads=1,--as-needed)
target_link_libraries(pipeline PRIVATE geometry glu-libtess miniz semver qoi
    boost_log boost_log_setup boost_thread boost_filesystem boost_regex boost_locale
    boost_nowide boost_iostreams tbb tbbmalloc crypto jpeg png z noise gmp mpfr
    qhullcpp qhull_r nlopt expat)
