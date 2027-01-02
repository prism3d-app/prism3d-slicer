#!/bin/sh
# Compile the selected stock FFF units without editing source or supplying stubs.
set -eu
root=/upstream/src/libslic3r
mkdir slice-units
set -- @cad-bambu-flags.rsp -I/upstream/src/clipper2/Clipper2Lib/include -I/work/qhull-8.0.1/src \
    -I/work/math-prefix/include -I/work/libpng-1.6.35 -I/work/png-out \
    -I/upstream/src/glu-libtess/include -I/work/libnoise-1.0.0/src
for dir in /cgal/*/include; do
    set -- "$@" "-I$dir"
done

{
    # PressureEqualizer is not in upstream's FFF target; ThumbnailData is already built.
    find "$root/Fill" "$root/Arachne" "$root/Support" "$root/GCode" "$root/Interlocking" \
        -name '*.cpp' ! -name PressureEqualizer.cpp ! -name ThumbnailData.cpp -print
    for unit in \
        AABBMesh ArcFitter BridgeDetector Brim BuildVolume ByObjectPrintData Calib Circle Clipper2Utils \
        CustomGCode Desensitize EdgeGrid ElephantFootCompensation Extruder ExtrusionEntity ExtrusionEntityCollection \
        FilamentGroup FilamentGroupUtils FilamentMixer FilamentRemapper Flow FlushVolPredictor FuzzySkin \
        GCode GCodeReader GCodeWriter IntersectionPoints Layer LayerRegion Line MinimumSpanningTree \
        MultiMaterialSegmentation MutablePolygon NormalUtils OverhangDetector ParameterUtils PerimeterGenerator \
        PlaceholderParser PrincipalComponents2D Print PrintApply PrintBase PrintObject PrintObjectSlice PrintRegion \
        RegionExpansion SVG ShortEdgeCollapse ShortestPath SlicingAdaptive SupportMergePlan SupportRecommendedParams \
        Surface SurfaceCollection Tesselate Thread TriangleSelector TriangleSetSampling Triangulation VariableWidth \
        Algorithm/LineSegmentation/LineSegmentation Geometry/Circle Geometry/MedialAxis \
        Geometry/Voronoi Geometry/VoronoiOffset Geometry/VoronoiUtils; do
        printf '%s/%s.cpp\n' "$root" "$unit"
    done
} > slice-units.txt

# Expand the compiler arguments in each worker, not in the parent shell.
# shellcheck disable=SC2016
xargs -a slice-units.txt -P4 -I UNIT sh -c '
    source=$1; shift
    case "$source" in
        */LineSegmentation.cpp) set -- "$@" -include ExPolygon.hpp ;;
        */FillAdaptive.cpp|*/TreeSupport.cpp) set -- "$@" -Wno-missing-template-arg-list-after-template-kw ;;
        */Triangulation.cpp|*/IntersectionPoints.cpp) set -- "$@" -DCGAL_HEADER_ONLY=1 ;;
    esac
    stem=$(printf %s "${source#/upstream/src/libslic3r/}" | tr / _)
    em++ "$@" -c "$source" -o "slice-units/${stem%.cpp}.o"
' sh UNIT "$@"
