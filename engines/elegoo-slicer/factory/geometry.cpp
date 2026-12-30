// Closed v1.5.3.5 fixture: one untransformed, single-region STL per logical tool.
// Only wall extrusions are emitted. This is not a printable G-code stream.
#include "ClipperUtils.hpp"
#include "ElephantFootCompensation.hpp"
#include "GCodeWriter.hpp"
#include "PerimeterGenerator.hpp"
#include "Slicing.hpp"
#include "TriangleMesh.hpp"
#include "TriangleMeshSlicer.hpp"

#include <fstream>
#include <tbb/global_control.h>

using namespace Slic3r;

static void require_process(const FullPrintConfig &cfg)
{
    if (cfg.wall_generator != PerimeterGeneratorType::Classic || cfg.slicing_mode != SlicingMode::Regular ||
        cfg.zaa_enabled || cfg.spiral_mode || cfg.enable_support || cfg.raft_layers.value)
        throw std::runtime_error("expected regular classic slicing without support or raft");
}

static void require_flow(const FullPrintConfig &cfg)
{
    if (cfg.set_other_flow_ratios || cfg.thick_bridges || cfg.bridge_flow.value != 1 ||
        !cfg.use_relative_e_distances || cfg.nozzle_diameter.values.size() != 1)
        throw std::runtime_error("unsupported flow or extrusion mode");
}

static void require_placement(const FullPrintConfig &cfg, unsigned tool)
{
    if (cfg.xy_contour_compensation.value || cfg.xy_hole_compensation.value ||
        cfg.filament_shrink.get_at(tool) != 100 || cfg.filament_shrinkage_compensation_z.get_at(tool) != 100 ||
        cfg.elefant_foot_compensation_layers.value != 1 || cfg.filament_map.values.at(tool) != 1)
        throw std::runtime_error("unexpected compensation or nozzle mapping");
}

struct LayerSlice {
    double z, height;
    ExPolygons contours;
    SurfaceCollection region;
};

// PrintRegion::flow for the three roles needed by LayerRegion::make_perimeters.
static Flow flow(const FullPrintConfig &cfg, const LayerSlice &layer, FlowRole role)
{
    auto width = role == frExternalPerimeter ? cfg.outer_wall_line_width :
                 role == frPerimeter ? cfg.inner_wall_line_width : cfg.internal_solid_infill_line_width;
    if (layer.z == layer.height && cfg.initial_layer_line_width.value > 0)
        width = cfg.initial_layer_line_width;
    if (width.value == 0)
        width = cfg.line_width;
    return Flow::new_from_config_width(role, width, cfg.nozzle_diameter.values.front(), layer.height);
}

static TriangleMesh load_box(const char *file)
{
    TriangleMesh mesh;
    const auto &stats = mesh.stats();
    if (!mesh.ReadSTLFile(file) || !stats.manifold() || stats.number_of_facets != 12 ||
        stats.number_of_parts != 1 || stats.min.z() != 0 || stats.size.z() != 1 || stats.volume != 64)
        throw std::runtime_error("invalid box mesh");
    return mesh;
}

static std::vector<ExPolygons> intersect_planes(const FullPrintConfig &cfg, const TriangleMesh &mesh,
                                              const std::vector<coordf_t> &bounds)
{
    std::vector<float> planes;
    for (size_t i = 0; i < bounds.size(); i += 2)
        planes.push_back(0.5 * (bounds[i] + bounds.at(i + 1)));

    MeshSlicingParamsEx options;
    options.closing_radius = cfg.slice_closing_radius.value;
    options.resolution = cfg.resolution <= 0.001 ? 0.0 : 0.0025;
    auto slices = slice_mesh_ex(mesh.its, planes, options);
    if (slices.size() != planes.size() || slices.size() != 5)
        throw std::runtime_error("unexpected object layer count");
    return slices;
}

static std::vector<LayerSlice> slice_mesh_layers(const FullPrintConfig &cfg, const TriangleMesh &mesh, unsigned tool)
{
    const auto params = SlicingParameters::create_from_config(cfg, cfg, mesh.stats().max.z(), {tool}, Vec3d::Ones());
    const auto profile = layer_height_profile_from_ranges(params, {});
    const auto bounds = generate_object_layers(params, profile, cfg.precise_z_height);
    auto slices = intersect_planes(cfg, mesh, bounds);
    std::vector<LayerSlice> layers;
    for (size_t i = 0; i < slices.size(); ++i) {
        if (slices[i].size() != 1 || !slices[i].front().holes.empty())
            throw std::runtime_error("expected one solid island");
        const double z = bounds[2 * i + 1];
        LayerSlice layer{z, z - bounds[2 * i], std::move(slices[i]), {}};
        // As in PrintObjectSlice, preserve uncompensated lower islands for overhang detection.
        if (i == 0)
            layer.region.set(union_ex(elephant_foot_compensation(layer.contours,
                flow(cfg, layer, frExternalPerimeter), cfg.elefant_foot_compensation.value)), stInternal);
        else
            layer.region.set(layer.contours, stInternal);
        layers.emplace_back(std::move(layer));
    }
    return layers;
}

static ExtrusionEntityCollection perimeters(const FullPrintConfig &cfg,
                                            const std::vector<LayerSlice> &layers, size_t i)
{
    const auto &layer = layers[i];
    ExtrusionEntityCollection loops, gaps;
    SurfaceCollection fill;
    ExPolygons overlap;
    LayerRegionPtrs regions;
    PerimeterGenerator g(&layer.region, &regions, layer.height, layer.z - layer.height / 2,
                         flow(cfg, layer, frPerimeter), &cfg, &cfg, &cfg, false, 0,
                         &loops, &gaps, &fill, &overlap);
    g.layer_id = i;
    g.upper_slices_same_region = nullptr;
    if (i > 0)
        g.lower_slices = &layers[i - 1].contours;
    if (i + 1 < layers.size()) {
        g.upper_slices = &layers[i + 1].contours;
        g.upper_slices_same_region = &layers[i + 1].region;
    }
    g.ext_perimeter_flow = flow(cfg, layer, frExternalPerimeter);
    g.solid_infill_flow = flow(cfg, layer, frSolidInfill);
    const auto nozzle = cfg.nozzle_diameter.values.front();
    g.overhang_flow = Flow(cfg.bridge_line_width.get_abs_value(nozzle), layer.height, nozzle);
    g.process_classic();
    if (!gaps.empty())
        throw std::runtime_error("unexpected gap fill");
    return loops.flatten();
}

static void emit_wall(std::ostream &out, GCodeWriter &writer, const FullPrintConfig &cfg, ExtrusionLoop &loop)
{
    if (loop.role() != erExternalPerimeter && loop.role() != erPerimeter)
        throw std::runtime_error("not an ordinary wall");
    out << (loop.role() == erExternalPerimeter ? "Outer wall\n" : "Inner wall\n");
    // Fix the seam at the upper right of these squares. No SeamPlacer in this build.
    loop.make_counter_clockwise();
    if (!loop.split_at_vertex(get_extents(loop.polygon()).max))
        throw std::runtime_error("missing corner seam");
    ExtrusionPaths paths;
    loop.clip_end(scale_(cfg.seam_gap.get_abs_value(cfg.nozzle_diameter.values.front())), &paths);
    const auto offset = cfg.extruder_offset.values.at(writer.filament()->extruder_id());
    for (const auto &path : paths) {
        const double e = writer.filament()->e_per_mm(path.mm3_per_mm * cfg.print_flow_ratio.value);
        for (const auto &line : path.polyline.lines()) {
            const Vec2d xy = line.b.to_point().cast<double>() * SCALING_FACTOR - offset;
            out << writer.extrude_to_xy(xy, e * unscale_(line.length()));
        }
    }
}

static void emit_object(std::ostream &out, GCodeWriter &writer, const FullPrintConfig &cfg,
                        const char *file, unsigned tool)
{
    require_placement(cfg, tool);
    writer.toolchange(tool);
    const auto layers = slice_mesh_layers(cfg, load_box(file), tool);
    for (size_t i = 0; i < layers.size(); ++i) {
        out << "T" << tool << " Z" << layers[i].z << "\n";
        auto loops = perimeters(cfg, layers, i);
        for (auto *entity : loops)
            emit_wall(out, writer, cfg, dynamic_cast<ExtrusionLoop &>(*entity));
    }
}

void slice_walls(DynamicPrintConfig project, const std::string &target, bool cool)
{
    tbb::global_control serial(tbb::global_control::max_allowed_parallelism, 1);
    const bool dual = target == "ECC2";
    const unsigned count = dual ? 2 : 1;
    project.normalize_fdm_1();
    project.normalize_fdm_2(count, count);
    if (!project.validate(true).empty())
        throw std::runtime_error("invalid print settings");
    FullPrintConfig cfg;
    cfg.apply(project, true);
    require_process(cfg);
    require_flow(cfg);
    GCodeWriter writer;
    writer.apply_print_config(cfg);
    writer.set_extruders(dual ? std::vector<unsigned>{0, 1} : std::vector<unsigned>{0});
    std::ofstream out(target + (cool ? "_cool.walls" : "_textured.walls"));
    out.exceptions(std::ios::failbit | std::ios::badbit);
    emit_object(out, writer, cfg, dual ? "left.stl" : "black.stl", 0);
    if (dual)
        emit_object(out, writer, cfg, "white.stl", 1);
}
