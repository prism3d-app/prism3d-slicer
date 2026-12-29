// Single-use #1589 fixture. Only checked triangles cross the worker's Wasm boundary.
#include "model_input.hpp"
#include "slice_job.hpp"
#include <libslic3r/Utils.hpp>

#include <emscripten.h>
#include <fstream>
#include <stdexcept>

namespace {
constexpr size_t max_triangles = 20'000;
constexpr size_t max_output = 512 * 1024;
float positions[max_triangles * 9];
std::string output;

std::string read(const std::string &path)
{
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    const auto size = file.tellg();
    if (size <= 0 || size > max_output)
        throw std::runtime_error("Missing or oversized file");
    std::string bytes(size, '\0');
    file.seekg(0);
    if (!file.read(bytes.data(), size))
        throw std::runtime_error("Short read");
    return bytes;
}

// Emit only increasing numeric milestones, never upstream text or model data.
EM_JS(void, report, (int percent), { postMessage(percent); });

struct Reporter : muon::JobReporter {
    int last = 0;
    void progress(int percent, const std::string &) override
    {
        if (percent > last) {
            last = percent;
            report(percent);
        }
    }
    void warning(const muon::EngineWarning &) override {}
};
}

extern "C" {
EMSCRIPTEN_KEEPALIVE float *mesh() { return positions; }
EMSCRIPTEN_KEEPALIVE const char *gcode() { return output.data(); }

EMSCRIPTEN_KEEPALIVE size_t slice(size_t triangles)
{
    if (!triangles || triangles > max_triangles || !output.empty())
        return 0;
    try {
        Slic3r::set_resources_dir("/resources");
        Slic3r::set_temporary_dir("/tmp");
        Slic3r::set_logging_level(0);
        const std::string root = "/resources/profiles/Snapmaker/";
        muon::SliceRequest job;
        job.machine_json = read(root + "machine/Snapmaker U1 (0.4 nozzle).json");
        job.process_json = read(root + "process/0.20 Standard @Snapmaker U1 (0.4 nozzle).json");
        job.filament_jsons = {read(root + "filament/Generic PLA @U1 0.4 nozzle.json")};
        auto &object = job.objects.emplace_back();
        object.name = "box.stl";
        object.positions.assign(positions, positions + 9 * triangles);
        job.want_toolpaths = false;
        Reporter reporter;
        auto result = muon::run_slice(std::move(job), reporter);
        muon::JobDirGuard cleanup(result.job_dir);
        output = read(result.gcode_path);
        return output.size();
    } catch (const std::exception &) {
        return 0;
    }
}
}
