#include "binding.hpp"
#include "fixture.hpp"
#include <libslic3r/Layer.hpp>
#include <fstream>

namespace {
using namespace prism3d;
using namespace prusa;
namespace fixture = stock_plan;

// Direct native traversal, independent of the browser geometry adapter.
// Match the existing 15-layer plan wire, not G-code or preview data.
template<class Word>
bool write_paths(const native::ExtrusionEntityCollection &paths, const native::Point &shift, Word word)
{
    const auto lines = paths.as_polylines();
    if (!word(std::lround(paths.total_volume() * 1000)) || !word(lines.size()))
        return false;
    for (const auto &line : lines) {
        if (!word(line.points.size()))
            return false;
        for (const auto &p : line.points)
            if (!word(p.x() + shift.x()) || !word(p.y() + shift.y()))
                return false;
    }
    return true;
}

const native::PrintObject &single_object(const native::Print &print)
{
    if (print.objects().size() != 1)
        throw std::runtime_error("unexpected stock object count");
    const auto &object = *print.objects().front();
    if (object.instances().size() != 1 || object.layers().size() != 15)
        throw std::runtime_error("unexpected stock plan shape");
    return object;
}

std::string record(const native::Print &print)
{
    const auto &object = single_object(print);
    const auto &shift = object.instances().front().shift;
    auto bytes = slic3r::export_bounded(fixture::limit, [] { return std::optional<slic3r::OutputError>{}; },
        [&](auto write) {
            const auto word = [&](int32_t n) { return write(reinterpret_cast<const char *>(&n), sizeof(n)); };
            for (const auto *layer : object.layers()) {
                if (layer->regions().size() != 1 || !word(std::lround(layer->print_z * 1000)))
                    return false;
                const auto &region = *layer->regions().front();
                if (!write_paths(region.perimeters(), shift, word) || !write_paths(region.fills(), shift, word))
                    return false;
            }
            return true;
        });
    return std::get<std::string>(std::move(bytes));
}

bool crosses_mini_edge(const native::TriangleMeshStats &bounds, const native::DynamicPrintConfig &config)
{
    const auto &corner = config.option<native::ConfigOptionPoints>("bed_shape")->values.at(2);
    return bounds.manifold() && corner.x() == 180 && bounds.min.x() < corner.x() &&
           bounds.max.x() > corner.x() && bounds.max.y() <= corner.y() &&
           bounds.min.z() == 0 && bounds.max.z() <= config.opt_float("max_print_height");
}

void plan(fixture::Request request, const native::DynamicPrintConfig &config)
{
    auto solid = native::make_cube(fixture::width, fixture::depth, fixture::height);
    solid.translate(request.x(), fixture::y, 0);
    const auto &bounds = solid.stats();
    const bool expect_outside = request.edge() && request.presets().model == "MINIIS";
    if (!fits(bounds, config)) {
        if (expect_outside && crosses_mini_edge(bounds, config))
            return;
        throw std::runtime_error("unexpected stock bed refusal");
    }
    if (expect_outside)
        throw std::runtime_error("accepted outside MINI box");

    native::Model model;
    model.add_object("fixture", "", std::move(solid))->add_instance();
    native::Print print;
    print.set_status_callback([](const auto &) {});
    print.apply(model, config);
    if (print.empty() || !print.validate().empty())
        throw std::runtime_error("invalid stock print");
    print.process();
    const auto bytes = record(print);
    std::ofstream file("/tmp/stock-" + std::to_string(request.code) + ".plan", std::ios::binary);
    file.exceptions(std::ios::badbit | std::ios::failbit);
    file.write(bytes.data(), bytes.size());
    file.close();
}
} // namespace

int main()
try {
    tbb::global_control serial{tbb::global_control::max_allowed_parallelism, 1};
    native::thread_count = 1;
    // Selection only. Geometry is constructed directly by the native planner.
    const Part part{{nullptr, 0, {}}, "fixture", "box", 0};
    for (unsigned i = 0; i < fixture::selections; ++i) {
        const fixture::Request request{i};
        const Plate plate{request.presets(), request.format(), 400, {0}, {part}};
        native::DynamicPrintConfig config;
        if (!supported(plate) || !configure(plate, config) || config.opt_bool("complete_objects") ||
            config.opt_bool("binary_gcode") != (plate.format == Format::bgcode))
            return 1;
        plan(request, config);
        plan({i + fixture::selections}, config);
    }
    return 0;
} catch (...) {
    return 1;
}
