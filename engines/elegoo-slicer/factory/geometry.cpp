// Closed v1.5.3.5 fixture: one untransformed, single-region STL per logical tool.
// Emit comparison traces only, not a printable G-code stream.
#include "ClipperUtils.hpp"
#include "ElephantFootCompensation.hpp"
#include "GCodeWriter.hpp"
#include "PerimeterGenerator.hpp"
#include "Slicing.hpp"
#include "TriangleMesh.hpp"
#include "TriangleMeshSlicer.hpp"

#include <fstream>
#include <tbb/global_control.h>

#include "paths.hpp"
#ifdef PATHS
#include "Fill/FillBase.hpp"
#include "Geometry.hpp"
#endif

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

// PrintRegion::flow for walls and solid surfaces.
static Flow flow(const FullPrintConfig &cfg, const LayerSlice &layer, FlowRole role)
{
    auto width = role == frExternalPerimeter ? cfg.outer_wall_line_width :
                 role == frPerimeter ? cfg.inner_wall_line_width :
                 role == frTopSolidInfill ? cfg.top_surface_line_width : cfg.internal_solid_infill_line_width;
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
                                            const std::vector<LayerSlice> &layers, size_t i,
                                            SurfaceCollection &fill, ExPolygons &overlap)
{
    const auto &layer = layers[i];
    ExtrusionEntityCollection loops, gaps;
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

#ifdef PATHS
static void require_solid_skins(const FullPrintConfig &cfg)
{
    if (cfg.ironing_type != IroningType::NoIroning ||
        cfg.top_shell_layers.value < 1 || cfg.bottom_shell_layers.value < 1 ||
        cfg.top_surface_density.value != 100 || cfg.bottom_surface_density.value != 100)
        throw std::runtime_error("expected solid top and bottom without ironing");
}

static float skin_angle(const FullPrintConfig &cfg)
{
    if (!cfg.solid_infill_rotate_template.value.empty() || cfg.align_infill_direction_to_model)
        throw std::runtime_error("unsupported infill orientation");
    return Geometry::deg2rad(cfg.solid_infill_direction.value);
}

static void write_skin(std::ostream &out, GCodeWriter &writer, const FullPrintConfig &cfg,
                       Polylines &paths, const Point &center, double volume)
{
    const auto offset = cfg.extruder_offset.values.front();
    const double e = writer.filament()->e_per_mm(volume);
    for (auto &path : paths) {
        path.translate(center);
        if (&path != &paths.front())
            out << writer.travel_to_xy(path.first_point().cast<double>() * SCALING_FACTOR - offset);
        for (const auto &line : path.lines())
            out << writer.extrude_to_xy(line.b.cast<double>() * SCALING_FACTOR - offset,
                                        e * unscale_(line.length()));
    }
}

static void emit_skin(std::ostream &out, GCodeWriter &writer, const FullPrintConfig &cfg,
                      const LayerSlice &layer, size_t i, SurfaceCollection &fill)
{
    if (fill.surfaces.size() != 1)
        throw std::runtime_error("expected a single solid skin");
    auto &surface = fill.surfaces.front();
    const bool top = i != 0;
    surface.surface_type = top ? stTop : stBottom;
    FillParams params;
    params.pattern = top ? cfg.top_surface_pattern.value : cfg.bottom_surface_pattern.value;
    params.flow = flow(cfg, layer, top ? frTopSolidInfill : frSolidInfill);
    params.extrusion_role = top ? erTopSolidInfill : erBottomSurface;
    params.config = &cfg;
    params.resolution = cfg.resolution.value;
    params.layer_height = layer.height;
    params.density = 1;
    params.dont_adjust = false;
    std::unique_ptr<Fill> generator(Fill::new_from_type(params.pattern));
    // PrintObject centers its slices before fill rotation. Restore instance XY
    // only after generation; rounding in plate space can reverse entire lines.
    auto box = get_extents(layer.contours);
    const Point center = box.center();
    box.translate(-center);
    surface.expolygon.translate(-center);
    generator->set_bounding_box(box);
    generator->layer_id = i;
    generator->z = layer.z;
    generator->angle = skin_angle(cfg);
    generator->print_config = &cfg;
    generator->print_object_config = &cfg;
    generator->spacing = params.flow.spacing();
    // Stop at monotonic polylines, before the CGAL-backed gap-fill pass.
    // The comparison still requires every release skin XY and XY/E move.
    auto paths = generator->fill_surface(&surface, params);
    if (paths.empty())
        throw std::runtime_error("empty skin");
    out << ExtrusionEntity::role_to_string(params.extrusion_role) << "\n";
    const double ratio = top ? cfg.top_solid_infill_flow_ratio.value : cfg.bottom_solid_infill_flow_ratio.value;
    const auto actual = params.flow.with_spacing(generator->spacing);
    write_skin(out, writer, cfg, paths, center, actual.mm3_per_mm() * cfg.print_flow_ratio.value * ratio);
}
#endif

static ObjectLayers emit_object(std::ostream &trace, GCodeWriter &writer, const FullPrintConfig &cfg,
                                const char *file, unsigned tool)
{
    require_placement(cfg, tool);
    writer.toolchange(tool);
    const auto layers = slice_mesh_layers(cfg, load_box(file), tool);
    ObjectLayers object;
    for (size_t i = 0; i < layers.size(); ++i) {
        std::ostringstream out;
        out << "T" << tool << " Z" << layers[i].z << "\n";
        SurfaceCollection fill;
        ExPolygons overlap;
        auto loops = perimeters(cfg, layers, i, fill, overlap);
        for (auto *entity : loops)
            emit_wall(out, writer, cfg, dynamic_cast<ExtrusionLoop &>(*entity));
        const auto &layer = layers[i];
        trace << out.str();
#ifdef PATHS
        if (i == 0 || i + 1 == layers.size())
            emit_skin(out, writer, cfg, layer, i, fill);
#endif
        object.push_back({layer.z, layer.height, layer.contours.front().contour.area(), out.str()});
    }
    return object;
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
#ifdef PATHS
    require_solid_skins(cfg);
#endif
    GCodeWriter writer;
    writer.apply_print_config(cfg);
    writer.set_extruders(dual ? std::vector<unsigned>{0, 1} : std::vector<unsigned>{0});
    std::ofstream out(target + (cool ? "_cool.walls" : "_textured.walls"));
    out.exceptions(std::ios::failbit | std::ios::badbit);
    std::vector<ObjectLayers> objects;
    objects.push_back(emit_object(out, writer, cfg, dual ? "left.stl" : "black.stl", 0));
    if (dual)
        objects.push_back(emit_object(out, writer, cfg, "white.stl", 1));
#ifdef PATHS
    std::ofstream paths(target + (cool ? "_cool.paths" : "_textured.paths"));
    paths.exceptions(std::ios::failbit | std::ios::badbit);
    write_paths(cfg, project, objects, paths);
#endif
}
