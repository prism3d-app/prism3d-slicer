// Include the owning unit once to call its file-local slice_volumes_inner.
#include "PrintObjectSlice.cpp"
#include "PerimeterGenerator.hpp"
#include "nlohmann/json.hpp"
#include <fstream>

using namespace Slic3r;
using nlohmann::json;

static_assert(SCALING_FACTOR == 0.00001, "Review the plate units in compare.py");

// Same private entry point as PrintApply.cpp:734.
namespace Slic3r {
PrintRegionConfig region_config_from_model_volume(const PrintRegionConfig &,
    const DynamicPrintConfig *, const ModelVolume &, size_t, std::vector<int> &);
}

static void check_contour(const ExPolygons &layer, int x)
{
    if (layer.size() != 1 || !layer.front().holes.empty())
        throw std::runtime_error("Unexpected topology");
    const auto &contour = layer.front().contour;
    const BoundingBox bounds(contour.points);
    const auto units = [](int mm) { return std::lround(scale_(mm)); };
    if (bounds.min != Point(units(x), units(128)) ||
        bounds.max != Point(units(x + 8), units(136)) ||
        contour.area() != double(units(8)) * units(8)) {
        std::cerr << bounds.min.transpose() << " -> " << bounds.max.transpose()
                  << " area " << std::fixed << contour.area() << "\n";
        throw std::runtime_error("Wrong box location or area");
    }
}

static void check_cancel(const indexed_triangle_set &mesh, const std::vector<float> &zs,
                         const MeshSlicingParamsEx &params)
{
    struct Cancelled {};
    try {
        slice_mesh_ex(mesh, zs, params, [] { throw Cancelled{}; });
        throw std::runtime_error("Cancellation ignored");
    } catch (const Cancelled &) {
        // Never publish a partial contour set.
    }
}

static void check_grid(const SlicingParameters &params, const DynamicPrintConfig &config)
{
    if (!params.valid || params.has_raft() || params.layer_height != 0.2 ||
        params.first_object_layer_height != 0.2 || layer_grid_subdivision(config) != 1)
        throw std::runtime_error("Unsupported layer grid");
}

static std::vector<double> schedule(const DynamicPrintConfig &config, const ModelObject &object,
                                    const PrintObjectConfig &settings)
{
    const auto params = PrintObject::slicing_parameters(config, object, object.bounding_box().max.z());
    check_grid(params, config);
    std::vector<double> profile;
    bool reset = false;
    PrintObject::update_layer_height_profile(object, params, profile, reset);
    const auto grid = generate_object_layers(params, profile, settings.precise_z_height.value);
    if (reset || grid.size() != 10 || grid.front() != 0. || grid.back() != 1.)
        throw std::runtime_error("Unexpected layer profile");
    return grid;
}

static std::vector<ExPolygons> contours(const ModelObject &object, const PrintConfig &print,
                                       const PrintObjectConfig &settings, const std::vector<double> &grid)
{
    const auto &volume = *object.volumes.at(0);
    PrintObjectRegions::LayerRangeRegions range;
    range.layer_height_range = {grid.front(), grid.back()};
    range.volumes.push_back({volume.id(), {}});
    std::vector<float> zs;
    for (size_t i = 0; i < grid.size(); i += 2)
        zs.push_back(0.5 * (grid[i] + grid[i + 1]));
    const auto &transform = object.instances.at(0)->get_matrix();
    MeshSlicingParamsEx params;
    params.trafo = transform * volume.get_matrix();
    check_cancel(volume.mesh().its, zs, params);
    auto result = slice_volumes_inner(print, settings, transform, object.volumes, {range}, zs, [] {});
    if (result.size() != 1 || result.front().volume_id != volume.id() ||
        result.front().slices.size() != zs.size())
        throw std::runtime_error("Missing volume or layer");
    return std::move(result.front().slices);
}

static json wall_bounds(const ExtrusionEntityCollection &loops, bool top)
{
    json walls = json::array();
    const auto flat = loops.flatten();
    if (flat.entities.size() != (top ? 1 : 2))
        throw std::runtime_error("Unexpected wall count");
    for (const auto *entity : flat.entities) {
        const auto role = entity->role();
        if (!entity->is_loop() || (role != erPerimeter && role != erExternalPerimeter))
            throw std::runtime_error("Unexpected wall");
        const auto line = entity->as_polyline();
        const BoundingBox box(line.points);
        walls.push_back({role == erPerimeter ? "Inner" : "Outer",
                         box.min.x(), box.min.y(), box.max.x(), box.max.y()});
    }
    return walls;
}

static SurfaceCollection surfaces(const ExPolygons &layer, const Flow &outer, double foot)
{
    SurfaceCollection slices;
    if (foot > 0)
        slices.set(union_ex(elephant_foot_compensation(layer, outer, foot)), stInternal);
    else
        slices.set(layer, stInternal);
    return slices;
}

// Narrow LayerRegion.cpp:138-205 and PrintRegion.cpp:21-60 to one unpainted
// region, one diameter, explicit widths and the classic wall generator.
static json make_walls(const PrintConfig &print, const PrintObjectConfig &settings,
                       const PrintRegionConfig &region, const std::vector<double> &grid,
                       const std::vector<ExPolygons> &layers, size_t i)
{
    const double z = grid[2 * i + 1], height = z - grid[2 * i];
    const float nozzle = nozzle_diameter_for_filament(print, region.wall_filament.value);
    auto flow = [&](FlowRole role, const ConfigOptionFloat &width) {
        const auto &first = role == frSolidInfill ? print.initial_layer_infill_line_width
                                                  : print.initial_layer_line_width;
        return Flow::new_from_config_width(role, i == 0 ? first : width, nozzle, nozzle, height, false);
    };
    const auto outer = flow(frExternalPerimeter, region.outer_wall_line_width);
    const auto slices = surfaces(layers[i], outer, i == 0 ? settings.elefant_foot_compensation.value : 0.);
    SurfaceCollection fill;
    ExtrusionEntityCollection loops, gaps;
    ExPolygons overlap;
    std::vector<LoopNode> nodes;
    PerimeterRegions regions;
    PerimeterGenerator generator(&slices, height, flow(frPerimeter, region.inner_wall_line_width),
        &region, &settings, &print, nozzle, false, false, &loops, &gaps, &fill, &overlap, &nodes);
    generator.lower_slices = i ? &layers[i - 1] : nullptr;
    generator.upper_slices = i + 1 < layers.size() ? &layers[i + 1] : nullptr;
    generator.layer_id = i;
    generator.starts_at_object_base = i == 0;
    generator.slice_z = z - height / 2;
    generator.ext_perimeter_flow = outer;
    generator.overhang_flow = generator.perimeter_flow.with_flow_ratio(region.bridge_flow);
    generator.solid_infill_flow = flow(frSolidInfill, region.internal_solid_infill_line_width);
    generator.perimeter_regions = &regions;
    generator.process_classic();
    if (!gaps.empty())
        throw std::runtime_error("Unexpected gap fill");
    return {{"z", std::lround(scale_(z))}, {"height", std::lround(scale_(height))},
            {"walls", wall_bounds(loops, i + 1 == layers.size())}};
}

static json check_object(const DynamicPrintConfig &config, const PrintConfig &print,
                         const PrintObjectConfig &settings, const PrintRegionConfig &defaults,
                         const ModelObject &object, size_t slot, size_t count)
{
    const auto &volume = *object.volumes.at(0);
    std::vector<int> variants;
    const auto region = region_config_from_model_volume(defaults, nullptr, volume, count, variants);
    const int filament = volume.extruder_id();
    if (filament != int(slot + 1) || region.wall_filament.value != filament ||
        region.solid_infill_filament.value != filament || print.filament_shrink.get_at(slot) != 100 ||
        nozzle_diameter_for_filament(print, filament) != 0.4f)
        throw std::runtime_error("Unsupported volume assignment");
    const auto grid = schedule(config, object, settings);
    const auto layers = contours(object, print, settings, grid);
    json results = json::array();
    for (size_t j = 0; j < layers.size(); ++j) {
        check_contour(layers[j], 124 + slot * 18);
        results.push_back(make_walls(print, settings, region, grid, layers, j));
    }
    return {{"filament", filament}, {"layers", results}};
}

static void check_box_settings(const PrintObjectConfig &settings)
{
    if (settings.enable_support || settings.thick_bridges ||
        settings.xy_hole_compensation.value != 0 || settings.xy_contour_compensation.value != 0 ||
        settings.slicing_mode.value != SlicingMode::Regular ||
        settings.wall_generator.value != PerimeterGeneratorType::Classic)
        throw std::runtime_error("Unsupported box settings");
}

void check_model(Model &model, const DynamicPrintConfig &config, const std::string &name, size_t count)
{
    PrintConfig print;
    PrintObjectConfig settings;
    PrintRegionConfig defaults;
    print.apply(config, true);
    settings.apply(config, true);
    defaults.apply(config, true);
    check_box_settings(settings);
    if (print.spiral_mode || multi_nozzle_diameter_mode_enabled(config))
        throw std::runtime_error("Unsupported print mode");
    for (size_t i = 0; i < count; ++i) {
        // Match the release's already-placed vertices, before Model centers
        // the volume. A late instance translation changes the scaled bounds.
        TriangleMesh mesh(its_make_cube(8, 8, 1));
        mesh.translate(124 + i * 18, 128, 0);
        auto *object = model.add_object("box", "", std::move(mesh));
        object->config.set_key_value("extruder", new ConfigOptionInt(int(i + 1)));
        object->add_instance();
    }
    json report = json::array();
    for (size_t i = 0; i < count; ++i)
        report.push_back(check_object(config, print, settings, defaults, *model.objects.at(i), i, count));
    std::ofstream(name + "_walls.json") << report;
}
