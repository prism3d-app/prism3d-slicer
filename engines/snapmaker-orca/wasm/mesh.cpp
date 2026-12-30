#include "TriangleMesh.hpp"
#include "TriangleMeshSlicer.hpp"

// Fixed fixture only: XYZ, triangle vertex indices and slice planes, all
// exactly representable as float32. Return counted XY rings in native units.
namespace {
constexpr int vertices = 8, faces = 12, layers = 15;
float data[3 * (vertices + faces) + layers];
int32_t rings[layers * (1 + 2 * faces)];

bool valid(float value) { return std::isfinite(value) && value >= 0 && value <= 270; }

bool read_mesh(indexed_triangle_set &mesh)
{
    const float *p = data;
    for (int i = 0; i < vertices; ++i, p += 3)
        mesh.vertices.emplace_back(p[0], p[1], p[2]);
    for (int i = 0; i < faces; ++i, p += 3) {
        for (int j = 0; j < 3; ++j)
            if (p[j] >= vertices || int(p[j]) != p[j])
                return false;
        mesh.indices.emplace_back(int(p[0]), int(p[1]), int(p[2]));
    }
    return true;
}

int write_rings(const std::vector<Slic3r::Polygons> &slices)
{
    if (slices.size() != layers)
        return 0;
    int n = 0;
    for (const auto &layer : slices) {
        if (layer.size() != 1)
            return 0;
        const auto &points = layer.front().points;
        if (points.size() < 3 || points.size() > faces || n + 1 + 2 * points.size() > std::size(rings))
            return 0;
        rings[n++] = int(points.size());
        for (const auto &point : points) {
            rings[n++] = point.x();
            rings[n++] = point.y();
        }
    }
    return n;
}
}

extern "C" {
float *input() { return data; }
int32_t *output() { return rings; }

int slice(int count)
{
    if (count != std::size(data) || !std::all_of(std::begin(data), std::end(data), valid))
        return 0;
    indexed_triangle_set mesh;
    std::vector<float> planes(std::end(data) - layers, std::end(data));
    if (!read_mesh(mesh) || !std::is_sorted(planes.begin(), planes.end()))
        return 0;
    return write_rings(Slic3r::slice_mesh(mesh, planes, Slic3r::MeshSlicingParams{}));
}
}
