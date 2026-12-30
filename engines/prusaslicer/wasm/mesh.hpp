#pragma once

#include "families/slic3r/conformance.hpp"
#include "layers.hpp"

namespace prism3d::prusa {

struct Mesh {
    struct Part { slic3r::Geometry geometry; };
    std::array<Part, 1> parts;
};

// Contour experiment only. No profile projection, toolpaths or printer
// output. The mesh never goes through a file reader or repair pipeline.
class Contours {
protected:
    indexed_triangle_set mesh;

    bool prepare_solid()
    {
        Slic3r::its_merge_vertices(mesh);
        return !Slic3r::its_num_degenerate_faces(mesh) && !Slic3r::its_num_open_edges(mesh) &&
               Slic3r::its_volume(mesh) > 0;
    }

    Layers layers;

public:
    inline static unsigned active = 0;
    Contours() { ++active; }
    ~Contours() { --active; }

    static bool supports(const Mesh &input)
    {
        const auto &g = input.parts.front().geometry;
        return g.complete_triangles() && g.floats <= 9 * 1024;
    }
    bool setup(const Mesh &input)
    {
        mesh.indices.reserve(input.parts.front().geometry.floats / 9);
        return true;
    }
    bool begin_part(const Mesh::Part &part)
    {
        mesh.vertices.reserve(part.geometry.floats / 3);
        return true;
    }
    bool triangle(slic3r::Point a, slic3r::Point b, slic3r::Point c)
    {
        int n = mesh.vertices.size();
        for (const auto &p : {a, b, c}) {
            if (std::any_of(p.begin(), p.end(), [](double v) { return v < 0 || v > 330; }))
                return false;
            mesh.vertices.emplace_back(p[0], p[1], p[2]);
        }
        mesh.indices.emplace_back(n, n + 1, n + 2);
        return true;
    }

    template<class Check>
    bool slice(Check check)
    {
        if (!prepare_solid() || check())
            return false;
        Slic3r::MeshSlicingParamsEx params;
        params.closing_radius = 0.049f;
        std::vector<float> planes;
        for (int i = 0; i < 15; ++i)
            planes.push_back(float(2 * i + 1) / 10);
        try {
            layers = Slic3r::slice_mesh_ex(mesh, planes, params, [&] {
                if (auto error = check())
                    throw *error;
            });
        } catch (slic3r::OutputError) {
            return false; // run() retains the sticky refusal
        }
        return layers.size() == planes.size() &&
               std::none_of(layers.begin(), layers.end(), [](const auto &layer) { return layer.empty(); });
    }

    template<class Write>
    bool export_to(Write write) { return export_layers(layers, write); }
};

} // namespace prism3d::prusa
