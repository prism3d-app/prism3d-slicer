// Scalar reductions of Orca 2.5.5, not engine code. No headers or sysroot
// needed for -S. Keep operands dynamic: constant folding is not the test.
constexpr double corner = 1. - 0.25 * 3.141592653589793238;

// VariableWidth.cpp:78,148,217. Keep unscale in its own expression, as
// in libslic3r.h:138. Fusing the scale instead is a different operation.
static inline float unscale(double w)
{
    return float(w) * float(1e-6);
}

extern "C" float bead_width(double w, float height)
{
    return unscale(w) + height * float(corner);
}

// Flow.cpp:209 and the non-bridge branch at 232. The latter uses a
// double corner and rounds back to float only after the final product.
extern "C" float bead_spacing(float width, float height)
{
    return width - height * float(corner);
}

extern "C" float bead_area(float width, float height)
{
    return float(height * (width - height * corner));
}

// clipper.core.h:971, before truncation, with t already rounded.
extern "C" double hit_y(double start, double t, double dy)
{
    return start + t * dy;
}
