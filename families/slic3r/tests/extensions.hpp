#pragma once

#include "../adapter.hpp"

#include <cstdint>
#include <limits>

// Synthetic upstreams. Both export X bounds and a native spacing setting
// in micrometres, never printer instructions.
namespace fixture {
using namespace prism3d::slic3r;

struct Part {
    Geometry geometry;
};

struct Input {
    std::array<Part, 1> parts;
    int spacing;
};

using IntegerPoint = std::array<std::int32_t, 3>;

struct Microns {
    IntegerPoint operator()(Point point) const
    {
        IntegerPoint result{};
        for (std::size_t i = 0; i < 3; ++i) {
            if (std::abs(point[i]) > 1000)
                throw BindingError::model;
            result[i] = static_cast<std::int32_t>(std::round(point[i] * 1000));
        }
        return result;
    }
};

inline int active = 0;

template<class Vertex, int units_per_mm>
struct Bounds {
    int spacing = 0;
    double left = std::numeric_limits<double>::infinity();
    double right = -std::numeric_limits<double>::infinity();

    Bounds() { ++active; }
    ~Bounds() { --active; }

    static bool supports(const Input &input) { return input.spacing >= 1 && input.spacing <= 500; }
    bool setup(const Input &input) { spacing = input.spacing; return true; }
    bool begin_part(const Part &) { return true; }

    bool triangle(Vertex a, Vertex b, Vertex c)
    {
        for (const auto &vertex : {a, b, c}) {
            for (double n : vertex)
                if (std::abs(n) > 1000 * units_per_mm)
                    return false;
            left = std::min(left, double(vertex[0]));
            right = std::max(right, double(vertex[0]));
        }
        return true;
    }

    template<class Check>
    bool slice(Check check) { return !check() && left <= right; }

    template<class Write>
    bool export_to(Write write)
    {
        const auto emit = [&](double x) {
            const auto value = static_cast<std::int32_t>(std::round(x * (1000 / units_per_mm)));
            return write(reinterpret_cast<const char *>(&value), sizeof(value));
        };
        return emit(left) && emit(right) && write(reinterpret_cast<const char *>(&spacing), sizeof(spacing));
    }
};

using Default = Bounds<Point, 1>;
using Integer = Bounds<IntegerPoint, 1000>;

// Deliberately wrong: the native API takes micrometres but the port
// forwards the numerical millimetre values without scaling.
struct Broken {
    IntegerPoint operator()(Point point) const
    {
        return Microns{}({point[0] / 1000, point[1] / 1000, point[2] / 1000});
    }
};

} // namespace fixture
