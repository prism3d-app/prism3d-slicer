#include "PrintConfig.hpp"
#include "TriangleMesh.hpp"
#include "TriangleMeshSlicer.hpp"

using namespace Slic3r;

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

// Only the control's 8 x 8 x 1 mm solids, constant height and regular mode.
// Use the same slicing-plane parameters as PrintObjectSlice.cpp:200-218.
void check_mesh(const DynamicPrintConfig &config, int slot)
{
    const double h = config.opt_float("layer_height");
    if (h != 0.2 || config.opt_float("initial_layer_print_height") != h ||
        config.option("slicing_mode")->serialize() != "regular")
        throw std::runtime_error("Unsupported box settings");
    MeshSlicingParamsEx params;
    params.closing_radius = config.opt_float("slice_closing_radius");
    params.resolution = config.opt_float("resolution") <= 0.001 ? 0.0 : 0.0025;
    const int x = 124 + slot * 18;
    params.trafo.translate(Vec3d(x, 128, 0));
    std::vector<float> zs;
    for (int i = 0; i < 5; ++i)
        zs.push_back((i + 0.5) * h);
    const auto mesh = its_make_cube(8, 8, 1);
    const auto layers = slice_mesh_ex(mesh, zs, params);
    if (layers.size() != zs.size())
        throw std::runtime_error("Missing layer");
    for (const auto &layer : layers)
        check_contour(layer, x);
    check_cancel(mesh, zs, params);
}
