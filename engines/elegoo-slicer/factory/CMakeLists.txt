cmake_minimum_required(VERSION 3.25)
project(factory LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(core /vendor/src/libslic3r)
set(deps /vendor/deps_src)
include(/vendor/version.inc)
set(ORCA_CHECK_GCODE_PLACEHOLDERS 0)
set(ELEGOO_INTERNAL_TESTING 0)
set(ELEGOO_ENABLE_DEBUG_OUTPUT 0)
configure_file(${core}/libslic3r_version.h.in libslic3r_version.h @ONLY)

# Model pulls in STEP/OCCT. Include the owner of EnforcerBlockerType directly.
file(READ ${core}/PresetBundle.cpp bundle)
string(REPLACE "#include \"Model.hpp\"" "#include \"TriangleSelector.hpp\"" bundle "${bundle}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/PresetBundle.cpp "${bundle}")
# Keep the placeholder parser's width calculations, not PrintObject support flows.
file(READ ${core}/Flow.cpp flow)
string(FIND "${flow}" "Flow support_material_flow(" end)
string(SUBSTRING "${flow}" 0 ${end} flow)
string(REPLACE "#include \"Print.hpp\"" "#include \"PrintConfig.hpp\"" flow "${flow}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/Flow.cpp "${flow}\n}\n")
# Compile only the two pure helpers from the wx translation units.
function(extract_function file start stop output)
    file(READ /vendor/src/slic3r/${file}.cpp source)
    string(FIND "${source}" "${start}" begin)
    string(FIND "${source}" "${stop}" end)
    math(EXPR length "${end} - ${begin}")
    string(SUBSTRING "${source}" ${begin} ${length} body)
    file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/${output}.inc "${body}")
endfunction()
extract_function(Utils/ColorSpaceConvert "void RGB2HSV(" "float DeltaE00(" hsv)
extract_function(GUI/Plater "std::vector<int> get_min_flush_volumes(" "// Sidebar / public" minimum)

# Boost 1.81 exposes this test as a free function.
file(READ ${core}/FlushVolumeRules.cpp rules)
string(REPLACE "entry.is_directory()" "boost::filesystem::is_directory(entry.path())" rules "${rules}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/FlushVolumeRules.cpp "${rules}")

add_executable(factory
    ${core}/Config.cpp ${core}/PrintConfig.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/PresetBundle.cpp ${core}/Preset.cpp
    ${core}/utils.cpp ${core}/Semver.cpp ${core}/LocalesUtils.cpp
    ${core}/GCode/Thumbnails.cpp ${core}/MaterialType.cpp
    ${core}/PlaceholderParser.cpp ${CMAKE_CURRENT_BINARY_DIR}/Flow.cpp
    ${core}/FlushVolCalc.cpp ${core}/FlushVolPredictor.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/FlushVolumeRules.cpp ${core}/StandardColorMatcher.cpp
    ${deps}/semver/semver.c probe.cpp)
target_compile_definitions(factory PRIVATE BOOST_ALL_DYN_LINK NDEBUG BBL_RELEASE_TO_PUBLIC=1)
target_compile_options(factory PRIVATE -ffunction-sections -fdata-sections -fsigned-char -ffp-contract=off)
target_include_directories(factory PRIVATE ${CMAKE_CURRENT_BINARY_DIR} /vendor/src
    ${core} ${deps} ${deps}/clipper2/Clipper2Lib/include /usr/include/eigen3)
set_source_files_properties(${core}/GCode/Thumbnails.cpp PROPERTIES INCLUDE_DIRECTORIES ${deps}/miniz)
target_link_options(factory PRIVATE -Wl,--gc-sections)
target_link_libraries(factory PRIVATE boost_log boost_log_setup boost_thread boost_filesystem
    boost_regex boost_locale boost_nowide tbb crypto)

if(GEOMETRY)
    include(geometry.cmake)
endif()
