// Included only by the fill module. Capture the classic generator's last
// offset directly, before wall traversal and world-coordinate conversion.
namespace fill {
constexpr int words_per_layer = 16; // two four-corner contours, XY in nm
int32_t output[layers * words_per_layer];

struct Settings {
    ConfigOptionPercent infill_wall_overlap{15};
    ConfigOptionPercent top_bottom_infill_wall_overlap{25};
};

bool write_ring(const ExPolygons &polygons, Point shift, int32_t *out)
{
    if (polygons.size() != 1 || !polygons.front().holes.empty())
        return false;
    const auto &ring = polygons.front().contour;
    if (ring.points.size() != 4 || !ring.is_counter_clockwise())
        return false;
    for (const auto &p : ring.points) {
        *out++ = p.x() + shift.x();
        *out++ = p.y() + shift.y();
    }
    return true;
}

struct Domain {
    int layer_id;
    Point shift;
    const ExPolygon *upper_slices;
    double m_scaled_resolution;
    coord_t solid_infill_spacing;
    const Settings *config;

    bool compute(ExPolygons &last, int loop_number, coord_t ext_perimeter_spacing,
                 coord_t perimeter_spacing) const
    {
#include "domain.inc"
        auto *out = output + layer_id * words_per_layer;
        return write_ring(infill_exp, shift, out) && write_ring(polyWithoutOverlap, shift, out + 8);
    }
};
}

extern "C" const int32_t *domains() { return fill::output; }
