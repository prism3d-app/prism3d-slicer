# Restrict the pattern factory to the two monotonic generators. The upstream
# static bridge-flow cache instantiates *every* pattern; no bridges here.
file(READ ${core}/Fill/FillBase.cpp source)
omit_between("#include \"FillConcentric.hpp\"" "#include \"FillRectilinear.hpp\"")
omit_between("#include \"FillAdaptive.hpp\"" "namespace Slic3r {")
omit_between("case ipConcentric:" "case ipMonotonic:")
omit_between("case ipLine:" "case ipMonotonicLine:")
omit_between("case ipZigZag:" "default: throw")
omit_between("static bool use_bridge_flow_initializer" "Polylines Fill::fill_surface(")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/FillBase.cpp "${source}")
set_source_files_properties(${CMAKE_CURRENT_BINARY_DIR}/FillBase.cpp
    PROPERTIES INCLUDE_DIRECTORIES ${core}/Fill)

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

set_source_files_properties(geometry.cpp PROPERTIES COMPILE_DEFINITIONS PATHS)
target_sources(factory PRIVATE paths.cpp ${core}/GCode/ToolOrderUtils.cpp
    ${core}/GCode/WipeTower2.cpp ${core}/Fill/FillRectilinear.cpp
    ${core}/ArcFitter.cpp ${core}/Clipper2Utils.cpp
    ${deps}/clipper2/Clipper2Lib/src/clipper.engine.cpp
    ${deps}/clipper2/Clipper2Lib/src/clipper.offset.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/FillBase.cpp)
