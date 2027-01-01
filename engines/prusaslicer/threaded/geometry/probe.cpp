#include "../cgal-interval.hpp"
#include "libslic3r/Triangulation.hpp"

#include <algorithm>
#include <array>
#include <cinttypes>
#include <cmath>
#include <cstdio>
#include <set>

namespace {
using Slic3r::Point;
using Slic3r::Points;
using Slic3r::Triangulation;
using Triangle = std::array<int, 3>;

std::int64_t twice_area(const Point &a, const Point &b, const Point &c)
{
    return std::int64_t(b.x() - a.x()) * (c.y() - a.y()) -
           std::int64_t(b.y() - a.y()) * (c.x() - a.x());
}

std::int64_t face_area(const Points &points, const Triangle &vertices)
{
    if (std::any_of(vertices.begin(), vertices.end(), [&](int index) {
        return index < 0 || std::size_t(index) >= points.size();
    }))
        return 0;
    return twice_area(points[vertices[0]], points[vertices[1]], points[vertices[2]]);
}

bool record(const char *name, const Points &points, const Triangulation::HalfEdges &boundary,
            std::size_t count, std::int64_t area)
{
    const auto faces = Triangulation::triangulate(points, boundary);
    std::set<Triangle> triangles;
    std::int64_t total = 0;
    for (const auto &face : faces) {
        Triangle vertices{face[0], face[1], face[2]};
        const auto value = face_area(points, vertices);
        if (value <= 0)
            return false;
        total += value;
        std::sort(vertices.begin(), vertices.end());
        triangles.insert(vertices);
    }
    if (faces.size() != count || triangles.size() != count || total != area)
        return false;

    std::printf("%s: double-area=%" PRId64 "; triangles", name, total);
    for (const auto &triangle : triangles)
        std::printf(" %d,%d,%d", triangle[0], triangle[1], triangle[2]);
    std::putchar('\n');
    return true;
}
} // namespace

int main()
{
    const auto interval = halfway_sum();
    if (!(interval.inf() <= 1.0 && interval.sup() >= std::nextafter(1.0, 2.0)))
        return 1;

    // Counterclockwise exterior, clockwise hole, sorted directed constraints.
    if (!record("hole", {{0, 0}, {64, 0}, {65, 52}, {0, 56}, {13, 12}, {14, 32}, {32, 34}, {36, 14}},
            {{0, 1}, {1, 2}, {2, 3}, {3, 0}, {4, 5}, {5, 6}, {6, 7}, {7, 4}}, 8, 6142))
        return 2;

    // The positive determinant is exactly 1 despite subtracting ~10^18 terms.
    constexpr int n = 1'000'000'000;
    if (!record("near-collinear", {{0, 0}, {n, n - 1}, {n + 1, n}}, {{0, 1}, {1, 2}, {2, 0}}, 1, 1))
        return 3;
    return 0;
}
