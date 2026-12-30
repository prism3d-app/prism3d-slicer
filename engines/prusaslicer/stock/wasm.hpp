#pragma once

#include "fixture.hpp"
#include "plan.hpp"

namespace prism3d::prusa::stock_plan {

// Only verified settings cross the worker boundary. Generate the fixed box
// locally and use the family adapter's triangle placement and bounded writer.
inline int plan(Request request, const Slic3r::DynamicPrintConfig &config,
                size_t budget, std::string &result)
{
    const auto box = Slic3r::its_make_cube(width, depth, height);
    std::vector<float> vertices;
    for (const auto &face : box.indices)
        for (int i = 0; i < 3; ++i) {
            const auto &v = box.vertices[face[i]];
            vertices.insert(vertices.end(), v.data(), v.data() + 3);
        }
    const slic3r::Geometry geometry{vertices.data(), vertices.size(),
        {1,0,0,double(request.x()), 0,1,0,y, 0,0,1,0}};
    const StockMesh input{Mesh{{Mesh::Part{geometry}}}, config};
    slic3r::testing::Host host;
    try {
        auto answer = slic3r::run<Plan>(input, budget, host);
        if (auto *bytes = std::get_if<std::string>(&answer)) {
            result = std::move(*bytes);
            return int(result.size());
        }
        auto *error = std::get_if<slic3r::OutputError>(&answer);
        return error && *error == slic3r::OutputError::limit_exceeded ? -2 : -1;
    } catch (const OutsideStockBed &) {
        return -3;
    }
}

} // namespace prism3d::prusa::stock_plan
