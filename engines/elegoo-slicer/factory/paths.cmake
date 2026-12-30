# Restrict the pattern factory to monotonic and narrow solid fills. The upstream
# static bridge-flow cache instantiates *every* pattern; no bridges here.
file(READ ${core}/Fill/FillBase.cpp source)
omit_between("#include \"FillConcentric.hpp\"" "#include \"FillRectilinear.hpp\"")
omit_between("#include \"FillAdaptive.hpp\"" "#include \"FillConcentricInternal.hpp\"")
omit_between("#include \"FillCrossHatch.hpp\"" "namespace Slic3r {")
omit_between("case ipConcentric:" "case ipMonotonic:")
omit_between("case ipLine:" "case ipConcentricInternal:")
omit_between("case ipZigZag:" "default: throw")
omit_between("static bool use_bridge_flow_initializer" "Polylines Fill::fill_surface(")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/FillBase.cpp "${source}")
set_source_files_properties(${CMAKE_CURRENT_BINARY_DIR}/FillBase.cpp
    PROPERTIES INCLUDE_DIRECTORIES ${core}/Fill)

# The narrow-region detector and its input structs don't require Layer or Print.
file(READ ${core}/Fill/Fill.cpp source)
omit_between("#include" "struct SurfaceFillParams")
string(FIND "${source}" "std::vector<SurfaceFill> group_fills(" end)
string(SUBSTRING "${source}" 0 ${end} split)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/split.inc "namespace Slic3r {\n${split}\n}\n")

# Bind the Type 2 tower's shared brim helper and the exporter's XY transform
# without linking the desktop print pipeline.
file(READ ${core}/GCode/WipeTower.cpp source)
omit_between("#include" "float WipeTower::get_auto_brim_by_height(")
string(FIND "${source}" "Vec2f WipeTower::move_box_inside_box(" end)
string(SUBSTRING "${source}" 0 ${end} brim)
file(READ ${core}/GCode.cpp source)
omit_between("#include" "std::string WipeTowerIntegration::post_process_wipe_tower_moves(")
string(FIND "${source}" "std::string WipeTowerIntegration::prime(" end)
string(SUBSTRING "${source}" 0 ${end} transform)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/tower.inc "${brim}\n${transform}")

# Preserve the upstream rotation and closing retries. Refuse to continue
# with an invalid diagram where upstream logs an error and falls through.
file(READ ${core}/Geometry/MedialAxis.cpp source)
string(REPLACE "BOOST_LOG_TRIVIAL(error) << \"MedialAxis - Invalid Voronoi diagram even after morphological closing.\";"
    "throw std::runtime_error(\"invalid medial-axis Voronoi diagram\");" source "${source}")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/MedialAxis.cpp "${source}")
set_source_files_properties(${CMAKE_CURRENT_BINARY_DIR}/MedialAxis.cpp
    PROPERTIES INCLUDE_DIRECTORIES ${core}/Geometry)
set_source_files_properties(geometry.cpp PROPERTIES COMPILE_DEFINITIONS PATHS INCLUDE_DIRECTORIES ${deps}/libigl)
set_source_files_properties(${core}/Geometry/VoronoiUtilsCgal.cpp PROPERTIES
    INCLUDE_DIRECTORIES /CGAL-5.6.3/include COMPILE_OPTIONS "-frounding-math")
target_link_libraries(factory PRIVATE gmp mpfr)
file(GLOB_RECURSE arachne ${core}/Arachne/*.cpp)
target_sources(factory PRIVATE paths.cpp ${core}/GCode/ToolOrderUtils.cpp
    ${arachne} ${core}/Fill/FillConcentricInternal.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/MedialAxis.cpp ${core}/Geometry/Voronoi.cpp ${core}/Geometry/VoronoiOffset.cpp
    ${core}/Geometry/VoronoiUtils.cpp ${core}/Geometry/VoronoiUtilsCgal.cpp
    ${core}/GCode/WipeTower2.cpp ${core}/Fill/FillRectilinear.cpp
    ${core}/ArcFitter.cpp ${core}/Clipper2Utils.cpp
    ${deps}/clipper2/Clipper2Lib/src/clipper.engine.cpp
    ${deps}/clipper2/Clipper2Lib/src/clipper.offset.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/FillBase.cpp)
