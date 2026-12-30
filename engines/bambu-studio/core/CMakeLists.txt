cmake_minimum_required(VERSION 3.25)
project(bambu_factory LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(src /vendor/src)
set(core ${CMAKE_CURRENT_BINARY_DIR}/libslic3r)
file(COPY ${src}/libslic3r DESTINATION ${CMAKE_CURRENT_BINARY_DIR}
    PATTERN "Model.hpp" EXCLUDE PATTERN "Model.cpp" EXCLUDE PATTERN "bbs_3mf.cpp" EXCLUDE
    PATTERN "GCode.cpp" EXCLUDE PATTERN "PrintConfig.cpp" EXCLUDE)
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

function(replace_once unit before after)
    string(FIND "${${unit}}" "${before}" first)
    string(FIND "${${unit}}" "${before}" last REVERSE)
    if(first LESS 0 OR NOT first EQUAL last)
        message(FATAL_ERROR "Review ${unit}: ${before}")
    endif()
    string(REPLACE "${before}" "${after}" changed "${${unit}}")
    set(${unit} "${changed}" PARENT_SCOPE)
endfunction()

# Keep the upstream backup guards and the empty delete hook. Never start the
# desktop backup manager, even if the in-memory-only fixture regresses.
file(READ ${src}/libslic3r/Format/bbs_3mf.cpp archive)
foreach(call "add_object_mesh(object)" "remove_backup(model, removeAll)")
    replace_once(archive "_BBS_Backup_Manager::get().${call};" "std::abort();")
endforeach()
file(CONFIGURE OUTPUT ${core}/Format/bbs_3mf.cpp CONTENT "${archive}" @ONLY)

# The H3C toolchange moves Y and Z but not X. The parser only writes axes
# it finds. Seed it with the writer position, not an uninitialized Vec3f.
file(READ ${src}/libslic3r/GCode.cpp gcode)
replace_once(gcode "Vec3f gcode_last_pos;"
    "Vec3f gcode_last_pos = gcodegen.writer().get_position().cast<float>();")
file(CONFIGURE OUTPUT ${core}/GCode.cpp CONTENT "${gcode}" @ONLY)

# Variant selection must preserve nullable booleans (nil = 255). Reading a
# byte through bool& converts nil into a filament override on Clang/ARM64.
file(READ ${src}/libslic3r/PrintConfig.cpp config)
section(PrintConfig.cpp "void DynamicPrintConfig::update_values_to_printer_extruders_for_multiple_filaments("
    "void DynamicPrintConfig::update_filament_config_values_for_multiple_extruders(" select_variants)
set(original "${select_variants}")
replace_once(select_variants "ConfigOptionBools * opt = this->option<ConfigOptionBools>(key);"
    "auto *opt = dynamic_cast<ConfigOptionVector<unsigned char> *>(this->option(key));")
string(REPLACE "${original}" "${select_variants}" config "${config}")
file(CONFIGURE OUTPUT ${core}/PrintConfig.cpp CONTENT "${config}" @ONLY)
set_source_files_properties(${core}/FuzzySkin.cpp PROPERTIES INCLUDE_DIRECTORIES /usr/include/libnoise)

section(LogSink.cpp "namespace {\n// True while" "LogSinkBackend::LogSinkBackend(" guard)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/LogGuard.cpp
    "#include \"LogSink.hpp\"\nnamespace Slic3r {\n${guard}\n}\n")
section(../slic3r/Utils/ColorSpaceConvert.cpp "void RGB2HSV(" "float DeltaE00(" hsv)
section(../slic3r/GUI/Plater.cpp "std::vector<int> get_min_flush_volumes(" "// Sidebar / public" minimum)
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/Purge.inc "${hsv}\nnamespace Slic3r::GUI {\n${minimum}\n}\n")

set(LIBDIR ${src})
add_subdirectory(${src}/qhull qhull)
add_subdirectory(${src}/miniz miniz)
add_subdirectory(${src}/glu-libtess tess)
# Use upstream's FFF implementations, not the script runner or desktop units.
file(STRINGS ${core}/CMakeLists.txt units REGEX "^    (Arachne|Fill|GCode|Interlocking|Support)/[A-Za-z0-9_/]+\\.cpp$")
list(TRANSFORM units STRIP)
list(FILTER units EXCLUDE REGEX "^GCode/PostProcessor")
list(TRANSFORM units PREPEND "${core}/")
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
    ${src}/clipper2/Clipper2Lib/src/clipper.offset.cpp
    ${src}/clipper2/Clipper2Lib/src/clipper.rectclip.cpp
    ${src}/clipper2/Clipper2Lib/src/clipper2_z.cpp
    ${core}/PrintApply.cpp ${core}/Layer.cpp ${core}/LayerRegion.cpp
    ${core}/Extruder.cpp ${core}/BuildVolume.cpp ${core}/ByObjectPrintData.cpp
    ${core}/Brim.cpp ${core}/MultiMaterialSegmentation.cpp ${core}/SupportMergePlan.cpp
    ${core}/GCode.cpp ${core}/GCodeReader.cpp ${core}/GCodeWriter.cpp ${core}/CustomGCode.cpp
    ${core}/ArcFitter.cpp ${core}/Thread.cpp ${core}/Time.cpp ${core}/Timer.cpp
    ${core}/TriangleSelector.cpp ${core}/TriangleSetSampling.cpp ${core}/AABBMesh.cpp
    ${core}/InternalBridgeDetector.cpp ${core}/RegionExpansion.cpp ${core}/ExPolygonsIndex.cpp
    ${core}/FilamentGroup.cpp ${core}/FilamentGroupUtils.cpp ${core}/MultiNozzleUtils.cpp
    ${core}/Geometry/Circle.cpp ${core}/Geometry/ConvexHull.cpp ${core}/Geometry/VoronoiUtilsCgal.cpp
    ${core}/Triangulation.cpp ${core}/IntersectionPoints.cpp ${core}/MinAreaBoundingBox.cpp
    ${core}/MutablePolygon.cpp ${core}/PolygonTrimmer.cpp ${core}/MinimumSpanningTree.cpp
    ${core}/PNGReadWrite.cpp ${core}/miniz_extension.cpp ${core}/Color.cpp ${core}/Platform.cpp
    ${core}/Format/AssemblyStepsJson.cpp ${core}/Format/AssemblyTreeJson.cpp ${core}/NSVGUtils.cpp
    ${core}/Calib.cpp ${core}/ParameterUtils.cpp ${core}/ShortEdgeCollapse.cpp
    ${core}/Tesselate.cpp ${core}/PrincipalComponents2D.cpp ${core}/NormalUtils.cpp
    ${units} ${src}/semver/semver.c probe.cpp mesh.cpp slice.cpp)
set_source_files_properties(${core}/MinAreaBoundingBox.cpp ${core}/Support/TreeSupport.cpp
    PROPERTIES INCLUDE_DIRECTORIES ${src}/libnest2d/include)
target_compile_definitions(factory PRIVATE BOOST_ALL_DYN_LINK NDEBUG USE_TBB TBB_USE_CAPTURED_EXCEPTION=0)
target_compile_options(factory PRIVATE -ffunction-sections -fdata-sections -fsigned-char -ffp-contract=off)
target_include_directories(factory PRIVATE ${CMAKE_CURRENT_BINARY_DIR} ${src} ${core}
    ${src}/clipper2/Clipper2Lib/include ${src}/eigen ${src}/libigl ${src}/miniz)
target_include_directories(factory SYSTEM PRIVATE /cgal/usr/include)
target_precompile_headers(factory PRIVATE "$<$<COMPILE_LANGUAGE:CXX>:${core}/Print.hpp>")
# Config owns cereal registration. Log.cpp and LogGuard need Boost's trivial
# header before the manufacturer's logging macros in Print.hpp.
set_source_files_properties(${core}/Config.cpp ${core}/Log.cpp ${CMAKE_CURRENT_BINARY_DIR}/LogGuard.cpp
    ${core}/Triangulation.cpp ${core}/IntersectionPoints.cpp
    ${core}/Geometry/VoronoiUtilsCgal.cpp PROPERTIES SKIP_PRECOMPILE_HEADERS ON)
target_link_options(factory PRIVATE -fuse-ld=/usr/bin/ld.lld-14 -Wl,--gc-sections,--threads=1,--as-needed)
target_link_libraries(factory PRIVATE boost_log boost_log_setup boost_thread boost_filesystem
    boost_regex boost_locale boost_nowide boost_iostreams tbb tbbmalloc crypto qhull noise
    miniz glu-libtess gmp mpfr nlopt expat jpeg png z)

if(BAMBU_OBSERVER)
    include(observer.cmake)
    set_target_properties(factory PROPERTIES OUTPUT_NAME observer)
endif()
