# Use the same verified vendor tree and toolchain as the settings-only probe.
# Keep these edits in the build directory; reject a changed upstream boundary.
function(omit_between start stop)
    string(FIND "${source}" "${start}" begin)
    string(FIND "${source}" "${stop}" end)
    if(begin LESS 0 OR end LESS_EQUAL begin)
        message(FATAL_ERROR "Missing source boundary: ${start} ... ${stop}")
    endif()
    string(SUBSTRING "${source}" 0 ${begin} before)
    string(SUBSTRING "${source}" ${end} -1 after)
    set(source "${before}${after}" PARENT_SCOPE)
endfunction()

# Neither adaptive layer editing nor print-instance ordering is used here.
file(READ ${core}/Slicing.cpp source)
string(REPLACE "#include \"Model.hpp\"" "" source "${source}")
omit_between("std::vector<double> layer_height_profile_adaptive(" "bool adjust_layer_series_to_align_object_height(")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/Slicing.cpp "${source}")
file(READ ${core}/ShortestPath.cpp source)
string(REPLACE "#include \"Print.hpp\"" "#include \"BoundingBox.hpp\"\n#include \"ExPolygon.hpp\"" source "${source}")
omit_between("std::vector<const PrintInstance*> chain_print_object_instances(" "Polylines chain_lines(")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/ShortestPath.cpp "${source}")

# Drop unused transitive dependencies on model cutting and debug PNG output.
file(READ ${core}/TriangleMesh.cpp source)
string(REPLACE "#include \"CutUtils.hpp\"" "" source "${source}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/TriangleMesh.cpp "${source}")
file(READ ${core}/EdgeGrid.cpp source)
string(REPLACE "#include <png.h>" "" source "${source}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/EdgeGrid.cpp "${source}")

# No multi-region fuzzy skin or libnoise. Only accept the disabled setting.
file(READ ${core}/PerimeterGenerator.cpp source)
string(REPLACE "#include \"Print.hpp\"" "" source "${source}")
string(REPLACE "group_region_by_fuzzify(*this);"
    "if (config->fuzzy_skin.value != FuzzySkinType::Disabled_fuzzy) throw std::runtime_error(\"fuzzy skin\");"
    source "${source}")
string(REPLACE "apply_fuzzy_skin(loop.polygon, perimeter_generator, loop.depth, loop.is_contour)"
    "loop.polygon" source "${source}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/PerimeterGenerator.cpp "${source}")

# Only the scheduled build links the manufacturer's medial axis and CGAL
# validation. Keep the standalone wall probe fail-closed without them.
file(READ ${core}/ExPolygon.cpp source)
if(NOT PATHS)
    string(REPLACE "Slic3r::Geometry::MedialAxis ma("
        "throw std::runtime_error(\"medial axis not supported\");\n    Slic3r::Geometry::MedialAxis ma("
        source "${source}")
endif()
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/ExPolygon.cpp "${source}")

# The writer references the processor's tool-change tags even in automatic mode.
file(READ ${core}/GCode/GCodeProcessor.cpp source)
omit_between("#include" "const std::vector<std::string> GCodeProcessor::Reserved_Tags =")
string(FIND "${source}" "static void set_option_value(" end)
string(SUBSTRING "${source}" 0 ${end} tags)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/tags.cpp
    "#include \"GCode/GCodeProcessor.hpp\"\nnamespace Slic3r {\n${tags}\n}\n")

set_source_files_properties(probe.cpp PROPERTIES COMPILE_DEFINITIONS GEOMETRY)
set_source_files_properties(${core}/PlaceholderParser.cpp PROPERTIES COMPILE_OPTIONS
    "--param=ggc-min-expand=10;--param=ggc-min-heapsize=32768")
set_source_files_properties(${CMAKE_CURRENT_BINARY_DIR}/PerimeterGenerator.cpp ${core}/BridgeDetector.cpp
    ${core}/PrincipalComponents2D.cpp PROPERTIES INCLUDE_DIRECTORIES ${deps}/libigl)
set_source_files_properties(${CMAKE_CURRENT_BINARY_DIR}/TriangleMesh.cpp
    PROPERTIES INCLUDE_DIRECTORIES ${deps}/qhull/src)
target_sources(factory PRIVATE
    ${core}/libslic3r.cpp ${core}/Extruder.cpp ${core}/GCodeWriter.cpp ${CMAKE_CURRENT_BINARY_DIR}/tags.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/TriangleMesh.cpp ${core}/TriangleMeshSlicer.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/Slicing.cpp ${CMAKE_CURRENT_BINARY_DIR}/EdgeGrid.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/ShortestPath.cpp ${CMAKE_CURRENT_BINARY_DIR}/PerimeterGenerator.cpp
    ${core}/ElephantFootCompensation.cpp ${core}/ClipperUtils.cpp ${core}/clipper.cpp
    ${core}/BoundingBox.cpp ${core}/Point.cpp ${core}/Line.cpp ${core}/MultiPoint.cpp
    ${core}/Polygon.cpp ${core}/Polyline.cpp ${CMAKE_CURRENT_BINARY_DIR}/ExPolygon.cpp ${core}/Geometry.cpp
    ${core}/SurfaceCollection.cpp ${core}/BridgeDetector.cpp ${core}/VariableWidth.cpp
    ${core}/ExtrusionEntity.cpp ${core}/ExtrusionEntityCollection.cpp
    ${core}/Geometry/ConvexHull.cpp ${core}/PrincipalComponents2D.cpp ${core}/Circle.cpp
    ${deps}/clipper/clipper_z.cpp ${deps}/admesh/connect.cpp ${deps}/admesh/normals.cpp
    ${deps}/admesh/shared.cpp ${deps}/admesh/stlinit.cpp ${deps}/admesh/util.cpp ${deps}/admesh/stl_io.cpp
    geometry.cpp)
target_link_libraries(factory PRIVATE tbbmalloc)

if(PATHS)
    include(paths.cmake)
endif()
