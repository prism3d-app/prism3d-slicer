#pragma once

#include "adapter.hpp"
#include "final_output.hpp"
#include "session.hpp"
#include <nlohmann/json.hpp>
#include <fstream>
#include <functional>

namespace prism3d::orca {

using Json = nlohmann::json;
using namespace prism3d::slic3r;
constexpr size_t max_triangles = 4096;
constexpr size_t max_objects = 16;

struct Part {
    Geometry geometry;
    std::string object;
    size_t material;
};

struct Plate {
    size_t selection;
    double layer;
    std::vector<Part> parts;
    muon::GcodeStats *stats;
    std::string *resolved;
    muon::JobReporter *events;
};

inline std::string read(const std::string &path)
{
    std::ifstream file(path, std::ios::ate | std::ios::binary);
    const auto size = file.tellg();
    if (size <= 0 || size > 512 * 1024)
        throw std::runtime_error("missing or oversized resource");
    std::string data(size, '\0');
    file.seekg(0);
    if (!file.read(data.data(), size))
        throw std::runtime_error("short resource");
    return data;
}

inline const Json &catalog()
{
    static const auto data = Json::parse(read("/resources/catalog.json"));
    return data.at("targets");
}

inline std::string profile(const Json &pin)
{
    return read("/resources/profiles/" + pin.at("path").get<std::string>());
}

inline bool reflected(const std::array<double, 12> &m)
{
    return m[0]*(m[5]*m[10]-m[6]*m[9]) - m[1]*(m[4]*m[10]-m[6]*m[8]) +
           m[2]*(m[4]*m[9]-m[5]*m[8]) < 0;
}

struct Binding : muon::JobReporter {
    const Plate *input = nullptr;
    std::unique_ptr<muon::PlateSession> session;
    std::function<std::optional<OutputError>()> stopped;
    bool reverse = false;

    static bool supports(const Plate &plate)
    {
        if (plate.selection >= catalog().size() || plate.parts.size() > max_objects ||
            !(plate.layer >= 0.10 && plate.layer <= 0.20))
            return false;
        const size_t slots = catalog().at(plate.selection).at("filaments").size();
        size_t remaining = max_triangles * 9;
        std::set<size_t> used;
        for (const auto &part : plate.parts) {
            if (part.material >= slots || part.geometry.floats > remaining)
                return false;
            used.insert(part.material);
            remaining -= part.geometry.floats;
        }
        return used.size() == slots;
    }

    bool setup(const Plate &plate)
    {
        input = &plate;
        session = std::make_unique<muon::PlateSession>(*this);
        const auto &target = catalog().at(plate.selection);
        std::vector<std::string> filaments;
        for (const auto &pin : target.at("filaments")) {
            filaments.push_back(profile(pin));
            session->tools.push_back(int(filaments.size()));
        }
        const auto path = target.at("machine").at("path").get<std::string>();
        const auto vendor = path.substr(0, path.find('/'));
        const auto &bed_name = target.at("bed");
        if (bed_name != "Textured PEI Plate" && bed_name != "High Temp Plate")
            return false;
        const auto bed = bed_name == "Textured PEI Plate" ? Slic3r::btPTE : Slic3r::btPEI;
        session->prepared = muon::prepare_config(
            profile(target.at("machine")), profile(target.at("process")), filaments,
            session->job_dir.path(), vendor, bed, plate.layer);
        *plate.resolved = read(session->job_dir.path() + "/resolved.json");
        const auto &prepared = session->prepared;
        return prepared.printer_name == target.at("machine").at("id") &&
               prepared.extruder_count == target.at("tools") &&
               prepared.filament_count == int(filaments.size());
    }

    bool begin_part(const Part &part)
    {
        auto &object = session->request.objects.emplace_back();
        object.name = part.object;
        object.positions.reserve(part.geometry.floats);
        if (session->tools.size() > 1)
            object.config.emplace_back("extruder", std::to_string(part.material + 1));
        reverse = reflected(part.geometry.transform);
        return true;
    }

    bool triangle(Point a, Point b, Point c)
    {
        if (reverse)
            std::swap(b, c);
        auto &xyz = session->request.objects.back().positions;
        for (const auto &point : {a, b, c}) {
            for (double n : point) {
                if (std::abs(n) > 1000)
                    return false;
                xyz.push_back(static_cast<float>(n));
            }
        }
        return true;
    }

    void progress(int percentage, const std::string &message) override
    {
        input->events->progress(percentage, message);
    }
    void warning(const muon::EngineWarning &event) override { input->events->warning(event); }
    bool cancel_requested() override { return stopped && stopped().has_value(); }

    template<class Check>
    bool slice(Check check)
    {
        stopped = check;
        // Orca's STL path silently drops or raises floating models. Refuse
        // them here instead of silently changing a prepared placement.
        for (const auto &object : session->request.objects) {
            float bottom = 1000;
            for (size_t i = 2; i < object.positions.size(); i += 3)
                bottom = std::min(bottom, object.positions[i]);
            if (bottom != 0 || check())
                return false;
        }
        session->process();
        return !check();
    }

    template<class Write>
    bool export_to(Write write)
    {
        // The session owns the directory until after the SDK writer has
        // consumed the closed, post-processed file (including on refusal).
        size_t expected = 0;
        auto result = session->finish(expected);
        if (!read_final(result.gcode_path, expected, write))
            return false;
        *input->stats = std::move(result.stats);
        return true;
    }
};
} // namespace prism3d::orca
