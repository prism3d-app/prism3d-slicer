#pragma once

#include "mesh.hpp"
#include <libslic3r/Layer.hpp>
#include <libslic3r/Print.hpp>

#ifdef PRUSA_SURFACE_TRACE
#include "surface-trace.hpp"
#endif

namespace prism3d::prusa {

#ifdef PRUSA_STOCK_PLAN
struct StockMesh : Mesh {
    const Slic3r::DynamicPrintConfig &settings;
};
struct OutsideStockBed {};
#endif

// One synthetic plate, not an arbitrary config loader or an exporter.
class Plan : public Contours {
    Slic3r::DynamicPrintConfig config;
    Slic3r::Model model;
    Slic3r::Print print;

#ifdef PRUSA_SURFACE_TRACE
    friend class SurfacePlan;
#endif

    bool attach()
    {
        using namespace Slic3r;
        if (!prepare_solid())
            return false;
        TriangleMesh solid(std::move(mesh));
        const auto &bounds = solid.stats();
        // Contours rejects negative coordinates. The default bed is
        // an origin-aligned rectangle and the fixture spans exactly 3 mm.
        const auto &corner = config.option<ConfigOptionPoints>("bed_shape")->values.at(2);
#ifdef PRUSA_STOCK_PLAN
        if (!bounds.manifold() || bounds.min.z() != 0 || bounds.max.z() != 3 ||
            bounds.max.z() > config.opt_float("max_print_height"))
            return false;
        if (bounds.max.x() > corner.x() || bounds.max.y() > corner.y())
            throw OutsideStockBed{};
#else
        if (!bounds.manifold() || bounds.min.z() != 0 || bounds.max.z() != 3 ||
            bounds.max.x() > corner.x() || bounds.max.y() > corner.y())
            return false;
#endif
        model.add_object("fixture", "", std::move(solid))->add_instance();
        return true;
    }

    template<class Check>
    bool process(Check check)
    {
        print.set_status_callback([this, check](const auto &) {
            if (check())
                print.cancel();
        });
        print.apply(model, config);
        if (print.empty() || !print.validate().empty() || check())
            return false;
        print.process();
        return !check();
    }

    bool complete() const
    {
        using namespace Slic3r;
        for (unsigned i = 0; i < posCount; ++i)
            if (!print.is_step_done(static_cast<PrintObjectStep>(i)))
                return false;
        return print.is_step_done(psAlertWhenSupportsNeeded) && print.is_step_done(psToolOrdering) &&
               print.is_step_done(psSkirtBrim) && print.objects().size() == 1 &&
               print.objects().front()->instances().size() == 1 &&
               print.objects().front()->layers().size() == 15;
    }

public:
#ifdef PRUSA_STOCK_PLAN
    bool setup(const StockMesh &input)
    {
        config = input.settings;
        return !config.opt_bool("complete_objects") && Contours::setup(input);
    }
#else
    bool setup(const Mesh &input)
    {
        config = Slic3r::DynamicPrintConfig::full_print_config();
        config.set_deserialize_strict("layer_height", "0.2");
        config.set_deserialize_strict("first_layer_height", "0.2");
        config.normalize_fdm();
        return config.validate().empty() && !config.opt_bool("complete_objects") && Contours::setup(input);
    }
#endif

    template<class Check>
    bool slice(Check check)
    {
        if (!attach() || check())
            return false;
        try {
            return process(check) && complete();
        } catch (const Slic3r::CanceledException &) {
            return false;
        }
    }

    template<class Write>
    bool export_to(Write write)
    {
        const auto *object = print.objects().front();
        const auto shift = object->instances().front().shift;
        const auto word = [&](int32_t value) {
            return write(reinterpret_cast<const char *>(&value), sizeof(value));
        };
        const auto paths = [&](const Slic3r::ExtrusionEntityCollection &entities) {
            const auto lines = entities.as_polylines();
            return word(std::lround(entities.total_volume() * 1000)) && word(lines.size()) &&
                in_order(lines, [&](const auto &line) {
                    return word(line.points.size()) && in_order(line.points, [&](const auto &p) {
                        return word(p.x() + shift.x()) && word(p.y() + shift.y());
                    });
                });
        };
        return in_order(object->layers(), [&](const auto *layer) {
            if (layer->regions().size() != 1)
                return false;
            const auto *region = layer->regions().front();
            return word(std::lround(layer->print_z * 1000)) &&
                   paths(region->perimeters()) && paths(region->fills());
        });
    }
};

#ifdef PRUSA_SURFACE_TRACE
// Keep the normal serializer intact: the suffix must still reproduce
// every byte from the separately pinned compiler plan.
class SurfacePlan : public Plan {
public:
    template<class Check>
    bool slice(Check check)
    {
        surface_trace::reset();
        return Plan::slice(check);
    }

    template<class Write>
    bool export_to(Write write)
    {
        const auto &shift = print.objects().front()->instances().front().shift;
        return surface_trace::emit(write, shift) && Plan::export_to(write);
    }
};
#endif

} // namespace prism3d::prusa
