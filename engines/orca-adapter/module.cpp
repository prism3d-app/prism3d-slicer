#include "binding.hpp"
#include "conformance.hpp"

#include <emscripten.h>
#include <cerrno>

namespace {
using namespace prism3d::orca;
using namespace prism3d::slic3r;
EM_JS(void, notify, (int percent, const char *code, const char *text), {
    Module["report"](percent, code ? UTF8ToString(code) : "", text ? UTF8ToString(text) : "");
});

struct Events : muon::JobReporter {
    bool testing = false;
    int last = 0;
    void progress(unsigned n) {
        if (!testing && int(n) > last)
            notify(last = int(n), nullptr, nullptr);
    }
    void progress(int n, const std::string &) override {
        progress(n < 80 ? 30 + std::clamp(n, 0, 79) * 54 / 80 : 85 + std::min(n-80, 19) * 14 / 19);
    }
    void warning(const muon::EngineWarning &w) override {
        if (!testing)
            notify(-1, w.kind.c_str(), w.message.c_str());
    }
    std::optional<OutputError> check() { return std::nullopt; }
};

// Single-use worker. Stage only the bounded, already checked plate projection.
Events host;
muon::GcodeStats stats;
std::string output, resolved;
Plate plate{0, 0, {}, &stats, &resolved, &host};
std::array<float, max_triangles * 9> points;
std::array<double, 12> placement;
std::array<char, 129> label;
size_t used = 0;

bool clean()
{
    return boost::filesystem::is_empty("/tmp/orca-engine");
}

// A work admission envelope, not a prediction of actual sliced layers.
// Use transformed Z for every instance, including shared meshes.
bool within_height_budget(const Plate &job)
{
    for (const auto &part : job.parts) {
        const auto &g = part.geometry;
        for (size_t i = 0; i < g.floats; i += 3) {
            const auto z = place(g.xyz + i, g.transform)[2];
            if (!std::isfinite(z) || z > 700 * job.layer)
                return false;
        }
    }
    return true;
}

int complete(Result result)
{
    if (auto error = std::get_if<BindingError>(&result))
        return *error == BindingError::unsupported ? -1 : 0;
    if (auto error = std::get_if<OutputError>(&result))
        return *error == OutputError::limit_exceeded || *error == OutputError::allocation_failed ? -2 : 0;
    if (!clean())
        return 0;
    output = std::get<std::string>(std::move(result));
    return int(output.size());
}
}

extern "C" {
EMSCRIPTEN_KEEPALIVE float *mesh() { return points.data() + used; }
EMSCRIPTEN_KEEPALIVE double *transform() { return placement.data(); }
EMSCRIPTEN_KEEPALIVE char *object_id() { return label.data(); }
EMSCRIPTEN_KEEPALIVE int no_space() { return ENOSPC; }
EMSCRIPTEN_KEEPALIVE const char *gcode() { return output.data(); }
EMSCRIPTEN_KEEPALIVE const char *settings() { return resolved.c_str(); }
EMSCRIPTEN_KEEPALIVE double grams() { return stats.filament_g.value_or(-1); }
EMSCRIPTEN_KEEPALIVE double seconds() { return stats.print_time_seconds.value_or(-1); }

EMSCRIPTEN_KEEPALIVE int add(size_t count, size_t material)
{
    if (!count || count % 9 || count > points.size() - used || plate.parts.size() >= max_objects)
        return 0;
    label.back() = 0;
    plate.parts.push_back({{mesh(), count, placement}, label.data(), material});
    used += count;
    return 1;
}

EMSCRIPTEN_KEEPALIVE int execute(size_t target, double layer, size_t limit)
{
    try {
        if (!output.empty() || limit > max_bytes)
            return -2;
        Slic3r::set_resources_dir("/resources");
        Slic3r::set_temporary_dir("/tmp");
        Slic3r::set_logging_level(0);
        plate.selection = target;
        plate.layer = layer;
        if (!within_height_budget(plate))
            return -2;
        return complete(run<Binding>(plate, limit, host));
    } catch (const std::bad_alloc &) {
        return -2;
    } catch (const std::exception &) {
        return 0;
    }
}

// Test entry point on the exact bound artifact, never selected by protocol data.
EMSCRIPTEN_KEEPALIVE int conformance()
{
    if (output.empty())
        return 0;
    host.testing = true;
    try {
        auto bad = plate;
        bad.selection = catalog().size();
        testing::conformance<Binding>(plate, bad, output.size(), clean, [](const auto &retry) {
            const auto body = [](const auto &text) { return text.substr(text.find('\n', text.find('\n') + 1)); };
            return body(retry) == body(output);
        });
        return 1;
    } catch (const std::exception &) {
        return 0;
    }
}
}
