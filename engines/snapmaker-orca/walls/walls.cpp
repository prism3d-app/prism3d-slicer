// Fixed Snapmaker U1 boxes only. The .inc files are slices of the pinned
// manufacturer source, including the classic generator's shell and nesting loops.
#include "BoundingBox.hpp"
#include "ClipperUtils.hpp"
#include "ElephantFootCompensation.hpp"
#include "Flow.hpp"
#include "Surface.hpp"
#include <array>

namespace Slic3r {
#include "flow.inc"
}

namespace {
using namespace Slic3r;
#include "loop.inc"

// One layer count followed by one or two paths: role, width, height,
// mm³/mm and five XY pairs in nm (closed). Keep float/double values exact.
constexpr int layers = 15, path_size = 14;
double paths_out[layers * (1 + 2 * path_size)];

#ifdef SNAPMAKER_FILL
#include "fill.hpp"
#endif

struct Classic {
    Flow perimeter_flow, ext_perimeter_flow, smaller_ext_perimeter_flow;
    double m_mm3_per_mm, m_ext_mm3_per_mm, m_ext_mm3_per_mm_smaller_width;
    struct Settings { int wall_loops; bool only_one_wall_top; };
    const Settings *config;
    const ExPolygon *upper_slices;
    double layer_height;
    Point shift;
#ifdef SNAPMAKER_FILL
    fill::Domain domain;
#endif

    bool emit(const PerimeterGeneratorLoop &loop, double *&out) const
    {
        // One child at most, no holes: traverse_loops visits children first.
        if (loop.children.size() > 1 || !loop.is_contour || loop.is_smaller_width_perimeter)
            return false;
        for (const auto &child : loop.children)
            if (!emit(child, out))
                return false;
#include "roles.inc"
        const auto &perimeter_generator = *this;
        const auto &polygon = loop.polygon;
        double extrusion_mm3_per_mm = is_external ? m_ext_mm3_per_mm : m_mm3_per_mm;
        double extrusion_width = (is_external ? ext_perimeter_flow : perimeter_flow).width();
        ExtrusionPaths paths;
#include "path.inc"
        ExtrusionLoop wall(std::move(paths), loop_role);
        wall.make_counter_clockwise();
        return write(wall.paths.front(), out);
    }

    bool write(const ExtrusionPath &line, double *&out) const
    {
        if (line.polyline.points.size() != 5 || std::end(paths_out) - out < path_size)
            return false;
        *out++ = line.role();
        *out++ = line.width;
        *out++ = line.height;
        *out++ = line.mm3_per_mm;
        for (const auto &p : line.polyline.points) {
            *out++ = p.x() + shift.x();
            *out++ = p.y() + shift.y();
        }
        return true;
    }

    bool generate(const Surface &surface, double surface_simplify_resolution, double *&out)
    {
#include "spacing.inc"
#include "shells.inc"
            if (offsets.size() != 1 || !offsets.front().holes.empty() || !offsets_with_smaller_width.empty())
                return false;
#include "collect.inc"
            if (i == loop_number)
                break;
        }
#include "nest.inc"
        if (contours.front().size() != 1 || contours.front().front().children.size() != size_t(loop_number))
            return false;
#ifdef SNAPMAKER_FILL
        if (!domain.compute(last, loop_number, ext_perimeter_spacing, perimeter_spacing))
            return false;
#endif
        *out++ = loop_number + 1;
        return emit(contours.front().front(), out);
    }
};

ExPolygons read_islands(const int32_t *p)
{
    ExPolygons islands;
    for (int i = 0; i < layers; ++i) {
        Polygon ring;
        for (int n = *p++; n > 0; --n, p += 2)
            ring.points.emplace_back(p[0], p[1]);
        islands.emplace_back(std::move(ring));
    }
    return islands;
}

struct Project {
    double first, step, initial, outer, inner, compensation, resolution;

    bool supported() const
    {
        return std::array{first, step, initial, outer, inner, compensation, resolution} ==
               std::array{0.25, 0.2, 0.5, 0.42, 0.45, 0.15, 0.012};
    }

    bool layer(const ExPolygons &islands, int i, Point shift, double *&out) const
    {
        const Classic::Settings config{2, true};
        Classic g{};
        g.config = &config;
        g.shift = shift;
        g.upper_slices = i + 1 < layers ? &islands[i + 1] : nullptr;
        g.layer_height = i ? step : first;
        g.perimeter_flow = Flow(i ? inner : initial, g.layer_height, 0.4f);
        g.ext_perimeter_flow = Flow(i ? outer : initial, g.layer_height, 0.4f);
#ifdef SNAPMAKER_FILL
        const fill::Settings settings;
        const Flow solid(i ? 0.42 : initial, g.layer_height, 0.4f);
        g.domain = {i, shift, g.upper_slices, scale_(resolution), solid.scaled_spacing(), &settings};
#endif
        ExPolygons region{islands[i]};
        if (!i)
            region = union_ex(elephant_foot_compensation(region, g.ext_perimeter_flow, compensation));
        return region.size() == 1 && g.generate(Surface(stInternal, region.front()), scale_(resolution), out);
    }
};
}

// The module also links the existing mesh entry point. Plan from its own
// fresh slice, never from reference polygons or caller-supplied wall paths.
extern "C" {
int slice(int count);
int32_t *output();
double *walls() { return paths_out; }

int plan(int count, double first, double step, double initial, double outer,
         double inner, double compensation, double resolution)
{
    const Project project{first, step, initial, outer, inner, compensation, resolution};
    if (!project.supported() || !slice(count))
        return 0;
    ExPolygons islands = read_islands(output());
    // Match PrintObject's local XY frame during Clipper operations. These
    // boxes have constant section, zero rotation and one translated instance.
    const Point shift = get_extents(islands).center();
    translate(islands, -shift);
    auto *out = paths_out;
    for (int i = 0; i < layers; ++i)
        if (!project.layer(islands, i, shift, out))
            return 0;
    return int(out - paths_out);
}
}
