cmake_minimum_required(VERSION 3.25)
project(factory LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(core /vendor/src/libslic3r)
set(deps /vendor/deps_src)
add_subdirectory(${deps}/glu-libtess glu-libtess)

# Model.hpp imports STEP/OCCT. Include the owner of EnforcerBlockerType directly.
file(READ ${core}/PresetBundle.cpp bundle)
string(REPLACE "#include \"Model.hpp\"" "#include \"TriangleSelector.hpp\"" bundle "${bundle}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/PresetBundle.cpp "${bundle}")

# The placeholder parser needs width calculations, not PrintObject support flows.
file(READ ${core}/Flow.cpp flow)
string(FIND "${flow}" "Flow support_material_flow(" end)
string(SUBSTRING "${flow}" 0 ${end} flow)
string(REPLACE "#include \"Print.hpp\"" "#include \"PrintConfig.hpp\"" flow "${flow}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/Flow.cpp "${flow}\n}\n")

add_executable(factory
    ${core}/Config.cpp ${core}/PrintConfig.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/PresetBundle.cpp ${core}/Preset.cpp
    ${core}/libslic3r.cpp ${core}/Polygon.cpp ${core}/Tesselate.cpp
    ${core}/FilamentColorLibrary.cpp
    ${core}/PresetFlowVariant.cpp ${core}/ProjectSchemaVersion.cpp
    ${core}/utils.cpp ${core}/Semver.cpp ${core}/LocalesUtils.cpp
    ${core}/GCode/Thumbnails.cpp ${core}/PlaceholderParser.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/Flow.cpp ${deps}/semver/semver.c probe.cpp)
target_compile_definitions(factory PRIVATE BOOST_ALL_DYN_LINK NDEBUG)
target_compile_options(factory PRIVATE -ffunction-sections -fdata-sections -fsigned-char -ffp-contract=off)
target_include_directories(factory PRIVATE ${CMAKE_CURRENT_BINARY_DIR} /vendor/src
    ${core} ${deps} ${deps}/libigl /usr/include/eigen3)
set_source_files_properties(${core}/GCode/Thumbnails.cpp PROPERTIES INCLUDE_DIRECTORIES ${deps}/miniz)
target_link_options(factory PRIVATE -Wl,--gc-sections)
target_link_libraries(factory PRIVATE boost_log boost_log_setup boost_thread boost_filesystem
    boost_regex boost_locale boost_nowide tbb tbbmalloc crypto glu-libtess)
