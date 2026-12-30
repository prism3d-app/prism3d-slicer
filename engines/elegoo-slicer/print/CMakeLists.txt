cmake_minimum_required(VERSION 3.25)
project(centauri_print LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(core ${CMAKE_CURRENT_BINARY_DIR}/libslic3r)
set(deps /vendor/deps_src)
include(/vendor/version.inc)
set(ORCA_CHECK_GCODE_PLACEHOLDERS 0)
set(ELEGOO_INTERNAL_TESTING 0)
set(ELEGOO_ENABLE_DEBUG_OUTPUT 0)
file(COPY /vendor/src/libslic3r DESTINATION ${CMAKE_CURRENT_BINARY_DIR})
configure_file(${core}/libslic3r_version.h.in libslic3r_version.h @ONLY)

# Keep the complete Model implementation except the unrelated STEP/OCCT reader.
function(omit_step file start stop)
    file(READ ${core}/${file} source)
    string(FIND "${source}" "${start}" begin)
    string(FIND "${source}" "${stop}" end)
    if(begin LESS 0 OR end LESS_EQUAL begin)
        message(FATAL_ERROR "Review STEP boundaries in ${file}")
    endif()
    string(SUBSTRING "${source}" 0 ${begin} before)
    string(SUBSTRING "${source}" ${end} -1 after)
    string(REPLACE "#include \"Format/STEP.hpp\"" "" before "${before}")
    file(WRITE ${core}/${file} "${before}${after}")
endfunction()
omit_step(Model.hpp "    static Model read_from_step(" "    //BBS: add part plate related logic")
omit_step(Model.cpp "Model Model::read_from_step(" "Model Model::read_from_file(")

add_library(lifecycle OBJECT
    carbon.cpp
    ${core}/PrintApply.cpp ${core}/Print.cpp ${core}/PrintObject.cpp
    ${core}/PrintObjectSlice.cpp ${core}/PrintBase.cpp ${core}/PrintRegion.cpp
    ${core}/GCode.cpp ${core}/GCode/GCodeProcessor.cpp
    ${core}/GCode/ElegooGCodeProcessorHelper.cpp
    ${core}/Model.cpp ${core}/BuildVolume.cpp ${core}/Format/STL.cpp
    ${core}/TriangleMesh.cpp ${core}/TriangleMeshSlicer.cpp
    ${core}/PresetBundle.cpp ${core}/Preset.cpp ${core}/Config.cpp ${core}/PrintConfig.cpp)
add_library(guards OBJECT EXCLUDE_FROM_ALL backup.cpp)
# Writer, reader and the layer filters selected in GCode::process_layers.
# No desktop post-processing script runner or substituted methods.
add_library(gcode_io OBJECT EXCLUDE_FROM_ALL
    ${core}/Extruder.cpp ${core}/GCodeWriter.cpp ${core}/GCodeReader.cpp
    ${core}/GCode/CoolingBuffer.cpp ${core}/GCode/FanMover.cpp
    ${core}/GCode/SpiralVase.cpp ${core}/GCode/PressureEqualizer.cpp
    ${core}/GCode/AdaptivePAProcessor.cpp ${core}/GCode/AdaptivePAInterpolator.cpp
    ${core}/GCode/PchipInterpolatorHelper.cpp)
# Use the vendor's native geometry and both in-tree clipping implementations.
add_library(planar OBJECT EXCLUDE_FROM_ALL
    ${core}/Point.cpp ${core}/Line.cpp ${core}/BoundingBox.cpp ${core}/MultiPoint.cpp
    ${core}/Polygon.cpp ${core}/Polyline.cpp ${core}/ExPolygon.cpp
    ${core}/Geometry.cpp ${core}/Geometry/ConvexHull.cpp ${core}/Geometry/Circle.cpp
    ${core}/Circle.cpp ${core}/ArcFitter.cpp
    ${core}/ClipperUtils.cpp ${core}/clipper.cpp ${deps}/clipper/clipper_z.cpp
    ${core}/Clipper2Utils.cpp ${deps}/clipper2/Clipper2Lib/src/clipper.engine.cpp
    ${deps}/clipper2/Clipper2Lib/src/clipper.offset.cpp)
# Keep the entire manufacturer's Flow and ShortestPath units, including
# support flows and print-instance ordering, unlike the scheduled-path probe.
add_library(entities OBJECT EXCLUDE_FROM_ALL
    ${core}/libslic3r.cpp ${core}/ObjectID.cpp ${core}/Flow.cpp
    ${core}/Surface.cpp ${core}/SurfaceCollection.cpp
    ${core}/ExtrusionEntity.cpp ${core}/ExtrusionEntityCollection.cpp ${core}/ShortestPath.cpp)
foreach(target lifecycle guards gcode_io planar entities)
    target_compile_definitions(${target} PRIVATE BOOST_ALL_DYN_LINK NDEBUG BBL_RELEASE_TO_PUBLIC=1
        USE_TBB TBB_USE_CAPTURED_EXCEPTION=0)
    target_compile_options(${target} PRIVATE -ffunction-sections -fdata-sections -fsigned-char -ffp-contract=off)
    target_include_directories(${target} PRIVATE ${CMAKE_CURRENT_BINARY_DIR} ${core} ${deps}
        ${deps}/clipper2/Clipper2Lib/include ${deps}/libigl ${deps}/miniz ${deps}/expat
        ${deps}/qhull/src /usr/include/eigen3)
endforeach()

# Keep only sections reachable from this plate. Intentionally not an executable.
add_custom_target(partial ALL
    COMMAND ${CMAKE_LINKER} -r --gc-sections -u main -o carbon.o $<TARGET_OBJECTS:lifecycle>
    DEPENDS lifecycle COMMAND_EXPAND_LISTS VERBATIM)

# Only build.py requests this after verifying the original object and inventory.
add_custom_target(isolated
    COMMAND ${CMAKE_LINKER} -r --gc-sections -u main -o isolated.o
        $<TARGET_OBJECTS:lifecycle> $<TARGET_OBJECTS:guards>
    DEPENDS lifecycle guards COMMAND_EXPAND_LISTS VERBATIM)

add_custom_target(export_filters
    COMMAND ${CMAKE_LINKER} -r --gc-sections -u main -o export.o
        $<TARGET_OBJECTS:lifecycle> $<TARGET_OBJECTS:guards> $<TARGET_OBJECTS:gcode_io>
    DEPENDS lifecycle guards gcode_io COMMAND_EXPAND_LISTS VERBATIM)

add_custom_target(geometry
    COMMAND ${CMAKE_LINKER} -r --gc-sections -u main -o geometry.o
        $<TARGET_OBJECTS:lifecycle> $<TARGET_OBJECTS:guards> $<TARGET_OBJECTS:gcode_io>
        $<TARGET_OBJECTS:planar>
    DEPENDS lifecycle guards gcode_io planar COMMAND_EXPAND_LISTS VERBATIM)

add_custom_target(extrusion
    COMMAND ${CMAKE_LINKER} -r --gc-sections -u main -o extrusion.o
        $<TARGET_OBJECTS:lifecycle> $<TARGET_OBJECTS:guards> $<TARGET_OBJECTS:gcode_io>
        $<TARGET_OBJECTS:planar> $<TARGET_OBJECTS:entities>
    DEPENDS lifecycle guards gcode_io planar entities COMMAND_EXPAND_LISTS VERBATIM)
