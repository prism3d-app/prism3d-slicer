#pragma once

#include "mesh.hpp"
#include <libslic3r/Fill/FillRectilinear.hpp>
#include <libslic3r/Surface.hpp>
#include <libslic3r/Thread.hpp>
#include <tbb/parallel_pipeline.h>

namespace prism3d::prusa {

// Fixed internal surfaces, not PrintObject's classification or presets.
// Use the same partitioned loops and ordered filters as Print and GCode.
class Infill : public Contours {
    std::vector<Slic3r::Polylines> paths;

    template<class Check>
    Slic3r::Polylines fill(size_t index, Check check)
    {
        using namespace Slic3r;
        const auto &regions = layers[index];
        Polylines result;
        tbb::parallel_for(tbb::blocked_range<size_t>(0, regions.size()), [&](auto range) {
            for (size_t i = range.begin(); i < range.end(); ++i) {
                if (auto error = check())
                    throw *error;
                Surface surface(stInternal, regions[i]);
                FillRectilinear generator;
                generator.layer_id = index;
                generator.z = (index + 1) / 5.0;
                generator.spacing = 0.3;
                generator.angle = 0;
                FillParams params;
                params.density = 0.5f;
                auto lines = generator.fill_surface(&surface, params);
                if (lines.empty())
                    throw std::runtime_error("empty region");
                append(result, std::move(lines));
            }
        }, tbb::simple_partitioner{});
        return result;
    }

public:
    template<class Check>
    bool slice(Check check)
    {
        Slic3r::name_tbb_thread_pool_threads_set_locale();
        if (!Contours::slice(check))
            return false;
        size_t next = 0;
        using Slic3r::Polylines;
        constexpr auto order = tbb::filter_mode::serial_in_order;
        const auto source = tbb::make_filter<void, size_t>(order, [&](tbb::flow_control &control) {
            if (next == layers.size()) {
                control.stop();
                return size_t{};
            }
            return next++;
        });
        const auto generate = tbb::make_filter<size_t, Polylines>(order, [&](size_t index) {
            return fill(index, check);
        });
        const auto collect = tbb::make_filter<Polylines, void>(order, [&](Polylines lines) {
            paths.push_back(std::move(lines));
        });
        try {
            Slic3r::TBBLocalesSetter locales;
            tbb::parallel_pipeline(12, source & generate & collect);
        } catch (slic3r::OutputError) {
            return false;
        }
        return paths.size() == layers.size();
    }

    template<class Write>
    bool export_to(Write write)
    {
        const auto word = [&](int32_t value) {
            return write(reinterpret_cast<const char *>(&value), sizeof(value));
        };
        return in_order(paths, [&](const auto &layer) {
            return word(layer.size()) && in_order(layer, [&](const auto &line) {
                return word(line.points.size()) && in_order(line.points, [&](const auto &p) {
                    return word(p.x()) && word(p.y());
                });
            });
        });
    }
};

} // namespace prism3d::prusa
