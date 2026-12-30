cmake_minimum_required(VERSION 3.25)
project(bambu_factory LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(src /vendor/src)
set(core ${src}/libslic3r)
set(BBL_RELEASE_TO_PUBLIC 1)
set(BBL_INTERNAL_TESTING 0)
include(/vendor/version.inc)
configure_file(${core}/libslic3r_version.h.in libslic3r_version.h @ONLY)

# Keep manufacturer definitions, not the unrelated STEP, print and HTTP dependencies
# of their translation units. Fail if a boundary moves.
function(section file start stop name)
    file(READ ${core}/${file} source)
    string(FIND "${source}" "${start}" first)
    string(FIND "${source}" "${stop}" last)
    if(first LESS 0 OR last LESS_EQUAL first)
        message(FATAL_ERROR "Missing ${name} in ${file}")
    endif()
    math(EXPR length "${last} - ${first}")
    string(SUBSTRING "${source}" ${first} ${length} text)
    set(${name} "${text}" PARENT_SCOPE)
endfunction()
section(Model.hpp "constexpr size_t MAX_PHYSICAL_FILAMENT_COUNT" "enum class ConversionType : int" limits)
file(READ ${core}/PresetBundle.cpp bundle)
string(REPLACE "#include \"Model.hpp\"" "namespace Slic3r {\n${limits}\n}" bundle "${bundle}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/PresetBundle.cpp "${bundle}")

section(Flow.cpp "#include \"Flow.hpp\"" "Flow support_material_flow(" flow)
string(REPLACE "#include \"Print.hpp\"" "#include \"PrintConfig.hpp\"" flow "${flow}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/Flow.cpp "${flow}\n}\n")
section(LogSink.cpp "namespace {\n// True while" "LogSinkBackend::LogSinkBackend(" guard)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/LogGuard.cpp
    "#include \"LogSink.hpp\"\nnamespace Slic3r {\n${guard}\n}\n")
section(TriangleMesh.cpp "struct EdgeToFace {" "int its_merge_vertices(" edges)
section(TriangleMesh.cpp "indexed_triangle_set its_make_cube(" "indexed_triangle_set its_make_prism(" box)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/Mesh.cpp
    "#include \"TriangleMesh.hpp\"\nnamespace Slic3r {\n${edges}\n${box}\n}\n")
section(../slic3r/Utils/ColorSpaceConvert.cpp "void RGB2HSV(" "float DeltaE00(" hsv)
section(../slic3r/GUI/Plater.cpp "std::vector<int> get_min_flush_volumes(" "// Sidebar / public" minimum)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/Purge.inc "${hsv}\nnamespace Slic3r::GUI {\n${minimum}\n}\n")

add_executable(factory
    ${core}/Config.cpp ${core}/PrintConfig.cpp ${CMAKE_CURRENT_BINARY_DIR}/PresetBundle.cpp ${core}/Preset.cpp
    ${core}/utils.cpp ${core}/Semver.cpp ${core}/LocalesUtils.cpp
    ${core}/PlaceholderParser.cpp ${CMAKE_CURRENT_BINARY_DIR}/Flow.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/LogGuard.cpp ${CMAKE_CURRENT_BINARY_DIR}/Mesh.cpp
    ${core}/TriangleMeshSlicer.cpp ${core}/Polygon.cpp ${core}/AppConfig.cpp
    ${core}/ExPolygon.cpp ${core}/ClipperUtils.cpp ${core}/clipper.cpp
    ${core}/MultiPoint.cpp ${core}/Line.cpp ${core}/Point.cpp ${core}/BoundingBox.cpp
    ${core}/Log.cpp ${core}/Desensitize.cpp ${core}/PerfTrace.cpp
    ${core}/FlushVolCalc.cpp ${core}/FlushVolPredictor.cpp
    ${core}/FilamentMixer.cpp ${core}/NozzleInventory.cpp ${core}/SupportRecommendedParams.cpp
    ${src}/semver/semver.c probe.cpp mesh.cpp)
target_compile_definitions(factory PRIVATE BOOST_ALL_DYN_LINK NDEBUG USE_TBB TBB_USE_CAPTURED_EXCEPTION=0)
target_compile_options(factory PRIVATE -ffunction-sections -fdata-sections -fsigned-char -ffp-contract=off)
target_include_directories(factory PRIVATE ${CMAKE_CURRENT_BINARY_DIR} ${src} ${core}
    ${src}/clipper2/Clipper2Lib/include ${src}/eigen ${src}/libigl)
target_link_options(factory PRIVATE -Wl,--gc-sections)
target_link_libraries(factory PRIVATE boost_log boost_log_setup boost_thread boost_filesystem
    boost_regex boost_locale boost_nowide tbb crypto)
