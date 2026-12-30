cmake_minimum_required(VERSION 3.25)
project(bambu_factory LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(src /vendor/src)
set(core ${CMAKE_CURRENT_BINARY_DIR}/libslic3r)
file(COPY ${src}/libslic3r DESTINATION ${CMAKE_CURRENT_BINARY_DIR}
    PATTERN "Model.hpp" EXCLUDE PATTERN "Model.cpp" EXCLUDE PATTERN "bbs_3mf.cpp" EXCLUDE)
set(BBL_RELEASE_TO_PUBLIC 1)
set(BBL_INTERNAL_TESTING 0)
include(/vendor/version.inc)
configure_file(${core}/libslic3r_version.h.in libslic3r_version.h @ONLY)

# Keep manufacturer definitions. Fail if a boundary moves.
function(section file start stop name)
    file(READ ${src}/libslic3r/${file} source)
    string(FIND "${source}" "${start}" first)
    string(FIND "${source}" "${stop}" last)
    if(first LESS 0 OR last LESS_EQUAL first)
        message(FATAL_ERROR "Missing ${name} in ${file}")
    endif()
    math(EXPR length "${last} - ${first}")
    string(SUBSTRING "${source}" ${first} ${length} text)
    set(${name} "${text}" PARENT_SCOPE)
endfunction()
# Model stores the import tree by value, but only read_from_step needs the CAD reader.
section(Format/STEP.hpp "struct StepImportTreeNode" "struct NamedSolid" tree)
file(CONFIGURE OUTPUT ${core}/Format/StepTree.hpp CONTENT "#pragma once\nnamespace Slic3r {\n${tree}\n}\n" @ONLY)
section(Model.hpp "    static Model read_from_step(" "    //BBS: add part plate related logic" declaration)
section(Model.cpp "Model Model::read_from_step(" "static void add_textured_mesh_to_model" reader)
file(READ ${src}/libslic3r/Model.hpp header)
string(REPLACE "Format/STEP.hpp" "Format/StepTree.hpp" header "${header}")
string(REPLACE "${declaration}" "" header "${header}")
file(CONFIGURE OUTPUT ${core}/Model.hpp CONTENT "${header}" @ONLY)
file(READ ${src}/libslic3r/Model.cpp model)
string(REPLACE "${reader}" "" model "${model}")
file(CONFIGURE OUTPUT ${core}/Model.cpp CONTENT "${model}" @ONLY)

# Keep the upstream backup guards and the empty delete hook. Never start the
# desktop backup manager, even if the in-memory-only fixture regresses.
file(READ ${src}/libslic3r/Format/bbs_3mf.cpp archive)
foreach(call "add_object_mesh(object)" "remove_backup(model, removeAll)")
    set(hook "_BBS_Backup_Manager::get().${call};")
    string(FIND "${archive}" "${hook}" first)
    string(FIND "${archive}" "${hook}" last REVERSE)
    if(first LESS 0 OR NOT first EQUAL last)
        message(FATAL_ERROR "Review backup hook ${call}")
    endif()
    string(REPLACE "${hook}" "std::abort();" archive "${archive}")
endforeach()
file(CONFIGURE OUTPUT ${core}/Format/bbs_3mf.cpp CONTENT "${archive}" @ONLY)
set_source_files_properties(${core}/Format/bbs_3mf.cpp mesh.cpp PROPERTIES
    COMPILE_OPTIONS "--param=ggc-min-expand=10;--param=ggc-min-heapsize=32768")
set_source_files_properties(${core}/FuzzySkin.cpp PROPERTIES INCLUDE_DIRECTORIES /usr/include/libnoise)

section(LogSink.cpp "namespace {\n// True while" "LogSinkBackend::LogSinkBackend(" guard)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/LogGuard.cpp
    "#include \"LogSink.hpp\"\nnamespace Slic3r {\n${guard}\n}\n")
section(../slic3r/Utils/ColorSpaceConvert.cpp "void RGB2HSV(" "float DeltaE00(" hsv)
section(../slic3r/GUI/Plater.cpp "std::vector<int> get_min_flush_volumes(" "// Sidebar / public" minimum)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/Purge.inc "${hsv}\nnamespace Slic3r::GUI {\n${minimum}\n}\n")

set(LIBDIR ${src})
add_subdirectory(${src}/qhull qhull)
add_executable(factory
    ${core}/Model.cpp ${core}/TriangleMesh.cpp ${core}/Slicing.cpp ${core}/AdaptiveLayerMerge.cpp
    ${core}/Print.cpp ${core}/Format/bbs_3mf.cpp
    ${core}/PrintObject.cpp ${core}/PrintRegion.cpp
    ${core}/PerimeterGenerator.cpp ${core}/ElephantFootCompensation.cpp
    ${core}/ExtrusionEntity.cpp ${core}/ExtrusionEntityCollection.cpp
    ${core}/Surface.cpp ${core}/SurfaceCollection.cpp ${core}/EdgeGrid.cpp
    ${core}/Polyline.cpp ${core}/ShortestPath.cpp ${core}/VariableWidth.cpp
    ${core}/FuzzySkin.cpp ${core}/Algorithm/LineSegmentation/LineSegmentation.cpp
    ${core}/Geometry/MedialAxis.cpp ${core}/Geometry/Voronoi.cpp ${core}/Geometry/VoronoiUtils.cpp
    ${core}/Geometry/VoronoiOffset.cpp ${core}/Circle.cpp ${core}/MeshDiagnostics.cpp ${core}/MeshRaycast.cpp
    ${core}/Clipper2Utils.cpp ${src}/clipper2/Clipper2Lib/src/clipper.engine.cpp
    ${core}/BridgeDetector.cpp ${core}/OverhangDetector.cpp ${core}/CurveAnalyzer.cpp
    ${src}/clipper/clipper_z.cpp
    ${core}/Geometry.cpp ${core}/ObjectID.cpp ${core}/PrintBase.cpp
    ${core}/Config.cpp ${core}/PrintConfig.cpp ${core}/PresetBundle.cpp ${core}/Preset.cpp
    ${core}/utils.cpp ${core}/Semver.cpp ${core}/LocalesUtils.cpp
    ${core}/PlaceholderParser.cpp ${core}/Flow.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/LogGuard.cpp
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
    ${src}/clipper2/Clipper2Lib/include ${src}/eigen ${src}/libigl ${src}/miniz)
target_link_options(factory PRIVATE -Wl,--gc-sections)
target_link_libraries(factory PRIVATE boost_log boost_log_setup boost_thread boost_filesystem
    boost_regex boost_locale boost_nowide tbb crypto qhull noise)
