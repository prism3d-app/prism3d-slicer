// Link separately, without LTO, so the compiler cannot fold the probe inputs.
#include <cmath>
#include <cstdio>

extern "C" float bead_width(double, float);
extern "C" float bead_spacing(float, float);
extern "C" float bead_area(float, float);
extern "C" double hit_y(double, double, double);

static void measure(float width, float spacing, double y)
{
    const float area = bead_area(width, 0.2f);
    const double feed = 12. / (area * 0.98) * 60.;
    std::printf("%a %a %a %a %a\n", width, area, feed, spacing, y);
}

int main()
{
    // #71 box, #78 crosshatch and west intersection, not #198 measurements.
    constexpr float h = 0.2f, corner = float(1. - 0.25 * 3.141592653589793238);
    constexpr double t = 0x1.c85dbdff152e1p-1;
    measure(bead_width(377079, h), bead_spacing(0.45f, h), hit_y(9233985., t, -18467970.));
    // Explicit fused controls, including on processors without hardware FMA.
    measure(std::fma(h, corner, 377079.f * 1e-6f), std::fma(-h, corner, 0.45f),
            std::fma(t, -18467970., 9233985.));
}
