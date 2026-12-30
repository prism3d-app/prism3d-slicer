#include "ClipperUtils.hpp"
#include "Fill/FillRectilinear.hpp"
#include "Geometry.hpp"
#include "Surface.hpp"
#include <numeric>

namespace Slic3r {
#include "flow.inc"
#define L(message) message
#include "spacing-adjust.inc"
#undef L
#include "base.inc"

// No general region config, gap fill or Arachne. Call the actual pattern
// method directly and fail closed if the unported entry point is reached.
void Fill::fill_surface_extrusion(const Surface *, const FillParams &, ExtrusionEntitiesPtr &)
{
    throw InfillFailedException();
}
}

namespace {
using namespace Slic3r;
constexpr int max_vertices = 32;
int32_t vertices[2 * max_vertices];
double stream[2048];

bool write_path(ExtrusionPath &path, const Point &shift, double *&out)
{
    path.simplify(scaled<double>(0.012)); // LayerRegion::simplify_path, no arc fitting
    const auto &points = path.polyline.points;
    if (points.size() < 2 || 5 + 2 * points.size() > size_t(std::end(stream) - out))
        return false;
    *out++ = path.role();
    *out++ = path.width;
    *out++ = path.height;
    *out++ = path.mm3_per_mm;
    *out++ = points.size();
    for (const auto &p : points) {
        *out++ = p.x() + shift.x();
        *out++ = p.y() + shift.y();
    }
    return true;
}

int emit(Polylines lines, const Flow &flow, ExtrusionRole role, const Point &shift)
{
    ExtrusionEntitiesPtr entities;
    extrusion_entities_append_paths(entities, std::move(lines), role, flow.mm3_per_mm(), flow.width(), flow.height());
    double *out = stream;
    *out++ = entities.size();
    bool valid = !entities.empty();
    for (auto *entity : entities) {
        valid = valid && write_path(*static_cast<ExtrusionPath *>(entity), shift, out);
        delete entity;
    }
    return valid ? int(out - stream) : 0;
}

int generate(const ExPolygon &polygon, const Point &shift, int layer)
{
    const bool top = layer == 14;
    Surface surface(top ? stTop : stBottom, polygon);
    FillMonotonic bottom_pattern;
    FillMonotonicLines top_pattern;
    Fill &pattern = top ? static_cast<Fill &>(top_pattern) : static_cast<Fill &>(bottom_pattern);
    FillParams params;
    params.density = 1.f;
    params.dont_adjust = false;
    params.flow = top ? Flow(0.42f, 0.2f, 0.4f) : Flow(0.5f, 0.25f, 0.4f);
    params.extrusion_role = top ? erTopSolidInfill : erBottomSurface;
    params.pattern = top ? ipMonotonicLine : ipMonotonic;
    pattern.layer_id = layer;
    pattern.angle = float(Geometry::deg2rad(45.));
    pattern.spacing = params.flow.spacing();
    auto lines = pattern.fill_surface(&surface, params);
    if (top && !lines.empty())
        reorder_top_infill_polylines(lines, pattern.angle, params.flow.width() / 0.45f);
    return emit(std::move(lines), params.flow.with_spacing(float(pattern.spacing)), params.extrusion_role, shift);
}

bool valid_input(int layer, int count, int dx, int dy)
{
    return (layer == 0 || layer == 14) && count >= 3 && count <= max_vertices &&
           (dx == 38000000 || dx == 68000000) && dy == 31000000;
}
}

extern "C" {
int32_t *input() { return vertices; }
double *output() { return stream; }

int scan(int layer, int count, int dx, int dy)
{
    if (!valid_input(layer, count, dx, dy))
        return 0;
    Points points;
    for (int i = 0; i < count; ++i) {
        if (std::abs(double(vertices[2 * i])) > 5000000 || std::abs(double(vertices[2 * i + 1])) > 4000000)
            return 0;
        points.emplace_back(vertices[2 * i], vertices[2 * i + 1]);
    }
    const ExPolygon polygon(std::move(points));
    if (!polygon.contour.is_counter_clockwise())
        return 0;
    return generate(polygon, Point(dx, dy), layer);
}
}
