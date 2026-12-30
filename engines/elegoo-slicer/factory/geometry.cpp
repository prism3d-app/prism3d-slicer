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
#include "AABBTreeLines.hpp"
#include "Fill/FillBase.hpp"
#include "Geometry.hpp"
#include <queue>
#include <unordered_set>
#include "split.inc"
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

static TriangleMesh load_box(const std::string &file, float volume)
{
    TriangleMesh mesh;
    const auto &stats = mesh.stats();
    if (!mesh.ReadSTLFile(file.c_str()) || !stats.manifold() || stats.number_of_facets != 12 ||
        stats.number_of_parts != 1 || stats.min.z() != 0 || stats.size.z() != 1 ||
        stats.volume != volume)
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

struct Interior {
    SurfaceCollection fill;
    ExPolygons no_overlap;
    ExtrusionEntityCollection gaps;
};

static ExtrusionEntityCollection perimeters(const FullPrintConfig &cfg,
                                            const std::vector<LayerSlice> &layers, size_t i,
                                            Interior &inside)
{
    const auto &layer = layers[i];
    ExtrusionEntityCollection loops;
    LayerRegionPtrs regions;
    PerimeterGenerator g(&layer.region, &regions, layer.height, layer.z - layer.height / 2,
                         flow(cfg, layer, frPerimeter), &cfg, &cfg, &cfg, false, 0,
                         &loops, &inside.gaps, &inside.fill, &inside.no_overlap);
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
    return loops.flatten();
}

static Point emit_wall(std::ostream &out, GCodeWriter &writer, const FullPrintConfig &cfg, ExtrusionLoop &loop)
{
    if (loop.role() != erExternalPerimeter && loop.role() != erPerimeter)
        throw std::runtime_error("not an ordinary wall");
    out << (loop.role() == erExternalPerimeter ? "Outer wall\n" : "Inner wall\n");
    // Fix the seam at the upper right of these rectangles. No SeamPlacer in this build.
    loop.make_counter_clockwise();
    if (!loop.split_at_vertex(get_extents(loop.polygon()).max))
        throw std::runtime_error("missing corner seam");
    ExtrusionPaths paths;
    loop.clip_end(scale_(cfg.seam_gap.get_abs_value(cfg.nozzle_diameter.values.front())), &paths);
    if (paths.empty())
        throw std::runtime_error("empty clipped wall");
    const auto offset = cfg.extruder_offset.values.at(writer.filament()->extruder_id());
    for (const auto &path : paths) {
        const double e = writer.filament()->e_per_mm(path.mm3_per_mm * cfg.print_flow_ratio.value);
        for (const auto &line : path.polyline.lines()) {
            const Vec2d xy = line.b.to_point().cast<double>() * SCALING_FACTOR - offset;
            out << writer.extrude_to_xy(xy, e * unscale_(line.length()));
        }
    }
    return paths.back().last_point();
}

#ifdef PATHS
static void require_solid_shells(const FullPrintConfig &cfg)
{
    if (cfg.ironing_type != IroningType::NoIroning || cfg.is_infill_first ||
        cfg.top_shell_layers.value < 5 || cfg.bottom_shell_layers.value < 1 ||
        cfg.top_surface_density.value != 100 || cfg.bottom_surface_density.value != 100)
        throw std::runtime_error("expected five solid layers without ironing");
}

static void require_gap_and_travel_settings(const FullPrintConfig &cfg)
{
    if (!cfg.detect_narrow_internal_solid_infill || cfg.gap_fill_target != gftEverywhere ||
        cfg.elefant_foot_layers_density.get_abs_value(1.) != 1.)
        throw std::runtime_error("unexpected narrow-region, gap or density settings");
    if (cfg.reduce_crossing_wall || cfg.sparse_infill_density.value <= 0 ||
        cfg.z_hop_types.get_at(0) != int(ZHopType::zhtAuto))
        throw std::runtime_error("unsupported model travel");
}

static void require_object_filaments(const FullPrintConfig &cfg)
{
    if (cfg.internal_solid_filament_id.value || cfg.top_surface_filament_id.value ||
        cfg.bottom_surface_filament_id.value || cfg.outer_wall_filament_id.value || cfg.inner_wall_filament_id.value)
        throw std::runtime_error("expected object filament assignments");
}

static float solid_angle(const FullPrintConfig &cfg)
{
    if (!cfg.solid_infill_rotate_template.value.empty() || cfg.align_infill_direction_to_model)
        throw std::runtime_error("unsupported infill orientation");
    return Geometry::deg2rad(cfg.solid_infill_direction.value);
}

static void generate_fill(ExtrusionEntityCollection &entities, const FullPrintConfig &cfg,
                          const LayerSlice &layer, size_t i, const SurfaceFill &fill, const BoundingBox &box)
{
    FillParams params;
    params.pattern = fill.params.pattern;
    params.flow = fill.params.flow;
    params.extrusion_role = fill.params.extrusion_role;
    params.use_arachne = params.pattern == ipConcentricInternal;
    params.anchor_length = params.anchor_length_max = 1000;
    params.config = &cfg;
    params.resolution = cfg.resolution.value;
    params.layer_height = layer.height;
    params.density = 1;
    params.dont_adjust = false;
    std::unique_ptr<Fill> generator(Fill::new_from_type(params.pattern));
    generator->set_bounding_box(box);
    generator->layer_id = i;
    generator->z = layer.z;
    generator->angle = fill.params.angle;
    generator->print_config = &cfg;
    generator->print_object_config = &cfg;
    generator->loop_clipping = scale_(cfg.seam_gap.get_abs_value(params.flow.nozzle_diameter()));
    for (const auto &polygon : fill.expolygons) {
        generator->no_overlap_expolygons = intersection_ex(fill.no_overlap_expolygons,
                                                           ExPolygons{polygon}, ApplySafetyOffset::Yes);
        generator->spacing = fill.params.spacing;
        Surface surface(fill.surface.surface_type, polygon);
        generator->fill_surface_extrusion(&surface, params, entities.entities);
    }
}

static SurfaceFillParams solid_parameters(const FullPrintConfig &cfg, const LayerSlice &layer, SurfaceType type)
{
    SurfaceFillParams params{};
    if (type == stTop) {
        params.pattern = cfg.top_surface_pattern.value;
        params.extrusion_role = erTopSolidInfill;
    } else if (type == stBottom) {
        params.pattern = cfg.bottom_surface_pattern.value;
        params.extrusion_role = erBottomSurface;
    } else {
        params.pattern = cfg.internal_solid_infill_pattern.value;
        params.extrusion_role = erSolidInfill;
    }
    params.flow = flow(cfg, layer, type == stTop ? frTopSolidInfill : frSolidInfill);
    params.spacing = params.flow.spacing();
    params.angle = solid_angle(cfg);
    return params;
}

static ExPolygons split_narrow(size_t i, SurfaceFill &fill)
{
    if (!fill.surface.is_solid_infill())
        return {};
    ExPolygons normal, narrow;
    split_solid_surface(i, fill, normal, narrow);
    if (normal.empty() || narrow.empty())
        throw std::runtime_error("missing normal or narrow interior");
    fill.expolygons = std::move(normal);
    return narrow;
}

static ExtrusionEntityCollection solid_fill(const FullPrintConfig &cfg, const LayerSlice &layer,
                                            size_t i, Interior &inside, BoundingBox box)
{
    if (inside.fill.surfaces.size() != 1 || inside.no_overlap.empty())
        throw std::runtime_error("expected one solid fill surface with a gap mask");
    // For the fixed vertical prisms the top shell covers all five planes.
    const auto type = i == 0 ? stBottom : i == 4 ? stTop : stInternalSolid;
    SurfaceFill fill(solid_parameters(cfg, layer, type));
    fill.surface.surface_type = type;
    fill.expolygons.push_back(inside.fill.surfaces.front().expolygon);
    fill.no_overlap_expolygons = std::move(inside.no_overlap);
    // Rotate and split in object coordinates, not plate space.
    const Point center = box.center();
    box.translate(-center);
    translate(fill.expolygons, -center);
    translate(fill.no_overlap_expolygons, -center);
    auto narrow = split_narrow(i, fill);
    ExtrusionEntityCollection entities;
    generate_fill(entities, cfg, layer, i, fill, box);
    if (!narrow.empty()) {
        fill.expolygons = std::move(narrow);
        fill.params.pattern = ipConcentricInternal;
        generate_fill(entities, cfg, layer, i, fill, box);
    }
    return entities;
}

static void simplify(ExtrusionPath &path, const FullPrintConfig &cfg)
{
    const auto tolerance = scaled<double>(cfg.resolution.value);
    if (cfg.enable_arc_fitting) {
        path.simplify_by_fitting_arc(tolerance);
        for (auto &segment : path.polyline.fitting_result)
            if (segment.is_arc_move())
                throw std::runtime_error("unexpected fill arc");
    } else {
        path.simplify(tolerance);
    }
}

static std::string fill_travel(GCodeWriter &writer, const FullPrintConfig &cfg, const Vec2d &xy,
                               double z, const Line &travel, ExtrusionRole previous)
{
    // GCode::needs_retraction for straight moves inside one island.
    if (travel.length() < scale_(cfg.retraction_minimum_travel.get_at(0)) ||
        (previous == erSolidInfill && cfg.reduce_infill_retraction))
        return writer.travel_to_xy(xy);
    // On these short, clear hops the wipe already set travel F. Compare
    // the XYZ line, not the preceding retraction/wipe or following descent.
    GCodeG1Formatter hop;
    hop.emit_xyz(Vec3d(xy.x(), xy.y(), z + cfg.z_hop.get_at(0)));
    return hop.string();
}

static double fill_volume(const FullPrintConfig &cfg, const ExtrusionPath &path)
{
    const double volume = path.mm3_per_mm * cfg.print_flow_ratio.value;
    switch (path.role()) {
    case erTopSolidInfill: return volume * cfg.top_solid_infill_flow_ratio.value;
    case erBottomSurface: return volume * cfg.bottom_solid_infill_flow_ratio.value;
    case erSolidInfill:
    case erGapFill: return volume;
    default: throw std::runtime_error("unexpected fill role");
    }
}

static ExtrusionEntityCollection order_fill(ExtrusionEntityCollection &entities, const Point &last)
{
    // Both monotonic and internal concentric passes preserve their own
    // order. Only chain the collections (or the rib's single gap path).
    for (const auto *entity : entities)
        if (entity->is_collection() && entity->can_sort())
            throw std::runtime_error("unexpected sortable fill");
    chain_and_reorder_extrusion_entities(entities.entities, last);
    auto paths = entities.flatten();
    if (paths.empty())
        throw std::runtime_error("empty fill");
    return paths;
}

static void write_fill(std::ostream &out, GCodeWriter &writer, const FullPrintConfig &cfg,
                       ExtrusionEntityCollection &entities, const Point &center, Point last, double z)
{
    auto paths = order_fill(entities, last);
    const auto offset = cfg.extruder_offset.values.front();
    auto xy = [&](const Point &p) -> Vec2d { return (p + center).cast<double>() * SCALING_FACTOR - offset; };
    ExtrusionRole role = erExternalPerimeter;
    float width = 0;
    for (auto *entity : paths) {
        auto &path = dynamic_cast<ExtrusionPath &>(*entity);
        simplify(path, cfg);
        if (last != path.first_point())
            out << fill_travel(writer, cfg, xy(path.first_point()), z, Line(last, path.first_point()), role);
        if (role != path.role()) {
            role = path.role();
            out << ExtrusionEntity::role_to_string(role) << "\n";
        }
        if (width != path.width) {
            width = path.width;
            out << ";WIDTH:" << width << "\n";
        }
        const double e = writer.filament()->e_per_mm(fill_volume(cfg, path));
        for (const auto &line : path.polyline.lines())
            out << writer.extrude_to_xy(xy(line.b.to_point()), e * unscale_(line.length()));
        last = path.last_point();
    }
}

static void emit_interior(std::ostream &out, GCodeWriter &writer, const FullPrintConfig &cfg,
                          const LayerSlice &layer, size_t i, Interior &inside, const Point &last)
{
    if (!inside.gaps.empty()) {
        if (!inside.fill.empty() || inside.gaps.role() != erGapFill)
            throw std::runtime_error("expected only medial-axis gap fill");
        write_fill(out, writer, cfg, inside.gaps, Point(0, 0), last, layer.z);
    } else {
        const auto box = get_extents(layer.contours);
        auto fills = solid_fill(cfg, layer, i, inside, box);
        write_fill(out, writer, cfg, fills, box.center(), last - box.center(), layer.z);
    }
}
#endif

static ObjectLayers emit_object(GCodeWriter &writer, const FullPrintConfig &cfg,
                                const std::string &file, unsigned tool, bool rib, std::ostream *trace)
{
    require_placement(cfg, tool);
    writer.toolchange(tool);
    const auto layers = slice_mesh_layers(cfg, load_box(file, rib ? 10 : 64), tool);
    ObjectLayers object;
    for (size_t i = 0; i < layers.size(); ++i) {
        std::ostringstream out;
        writer.set_is_first_layer(i == 0);
        out << "T" << tool << " Z" << layers[i].z << "\n";
        Interior inside;
        auto loops = perimeters(cfg, layers, i, inside);
        if (loops.empty() || inside.gaps.size() != (rib ? 1 : 0))
            throw std::runtime_error("unexpected walls or gaps");
        Point last;
        for (auto *entity : loops)
            last = emit_wall(out, writer, cfg, dynamic_cast<ExtrusionLoop &>(*entity));
        const auto &layer = layers[i];
        if (trace)
            *trace << out.str();
#ifdef PATHS
        emit_interior(out, writer, cfg, layer, i, inside, last);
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
    require_solid_shells(cfg);
    require_gap_and_travel_settings(cfg);
    require_object_filaments(cfg);
#endif
    GCodeWriter writer;
    writer.apply_print_config(cfg);
    writer.set_extruders(dual ? std::vector<unsigned>{0, 1} : std::vector<unsigned>{0});
    const auto prefix = target + (cool ? "_cool" : "_textured");
    std::ofstream out(prefix + ".walls");
    out.exceptions(std::ios::failbit | std::ios::badbit);
    std::vector<ObjectLayers> objects;
    objects.push_back(emit_object(writer, cfg, dual ? "left.stl" : "black.stl", 0, false, &out));
    if (dual)
        objects.push_back(emit_object(writer, cfg, "white.stl", 1, false, &out));
#ifdef PATHS
    std::ofstream paths(prefix + ".paths");
    paths.exceptions(std::ios::failbit | std::ios::badbit);
    write_paths(cfg, project, objects, paths);
    objects.front() = emit_object(writer, cfg, target + ".stl", 0, true, nullptr);
    std::ofstream rib(prefix + ".rib");
    rib.exceptions(std::ios::failbit | std::ios::badbit);
    write_paths(cfg, project, objects, rib);
#endif
}
