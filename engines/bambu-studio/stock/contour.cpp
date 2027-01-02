#include "Model.hpp"
#include "Slicing.hpp"
#include "TriangleMeshSlicer.hpp"
#include "project-settings.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <exception>
#include <stdexcept>
#include <tbb/global_control.h>

namespace {
std::vector<float> slice_planes(const Slic3r::FullPrintConfig &config, double height)
{
    const auto parameters = Slic3r::SlicingParameters::create_from_config(config, config, height, {0});
    const auto profile = Slic3r::layer_height_profile_from_ranges(parameters, {});
    const auto layers = Slic3r::generate_object_layers(parameters, profile, config.precise_z_height.value);
    if (layers.size() != 10)
        throw std::runtime_error("expected five H3C layers");

    std::vector<float> planes;
    for (size_t i = 0; i < layers.size(); i += 2) {
        const auto plane = 0.5 * (layers[i] + layers[i + 1]);
        const auto expected = (i / 2 + 0.5) * 0.2;
        if (std::abs(plane - expected) > 1e-6)
            throw std::runtime_error("unexpected H3C layer plane");
        planes.push_back(static_cast<float>(plane));
    }
    return planes;
}

bool is_box_slice(const Slic3r::ExPolygons &contours)
{
    if (contours.size() != 1 || !contours.front().holes.empty())
        return false;
    const auto &polygon = contours.front().contour;
    const auto size = Slic3r::get_extents(polygon).size();
    const auto area = polygon.area() * SCALING_FACTOR * SCALING_FACTOR;
    const auto width = size.x() * SCALING_FACTOR;
    const auto depth = size.y() * SCALING_FACTOR;
    if (std::abs(width - 8.) <= 2 * SCALING_FACTOR &&
        std::abs(depth - 8.) <= 2 * SCALING_FACTOR && std::abs(area - 64.) <= 1e-6)
        return true;
    std::fprintf(stderr, "Unexpected contour: %.9g x %.9g mm, area %.9g mm2\n", width, depth, area);
    return false;
}

struct Cancelled : std::exception {};

bool observes_cancel(const indexed_triangle_set &mesh, const std::vector<float> &planes,
    const Slic3r::MeshSlicingParamsEx &options)
{
    try {
        Slic3r::slice_mesh_ex(mesh, planes, options, [] { throw Cancelled{}; });
        return false;
    } catch (const Cancelled &) {
        return true;
    }
}
}

int main()
{
    tbb::global_control limit(tbb::global_control::max_allowed_parallelism, 2);
    Slic3r::FullPrintConfig config;
    config.apply(project_fixture::h3c_settings(), true);
    const auto box = Slic3r::make_cube(8, 8, 1);
    const auto planes = slice_planes(config, box.stats().size.z());
    Slic3r::MeshSlicingParamsEx options;
    options.closing_radius = config.slice_closing_radius.value;

    const auto contours = Slic3r::slice_mesh_ex(box.its, planes, options);
    if (contours.size() != planes.size() || !std::all_of(contours.begin(), contours.end(), is_box_slice)) {
        std::fputs("Bambu H3C box slice did not produce the expected closed contours\n", stderr);
        return 1;
    }
    if (!observes_cancel(box.its, planes, options)) {
        std::fputs("Bambu contour slicing did not honor cancellation\n", stderr);
        return 2;
    }
    std::puts("Stock Bambu H3C contour slicing: 5 closed 64 mm2 contours; cancellation propagated");
}
