#pragma once

#include "selection.hpp"
#include "output.hpp"

#include <libslic3r/GCode/GCodeProcessor.hpp>
#include <libslic3r/Model.hpp>
#include <libslic3r/PresetBundle.hpp>
#include <libslic3r/Print.hpp>
#include <libslic3r/Utils.hpp>
#include <tbb/global_control.h>

#include <filesystem>

namespace prism3d::prusa {

namespace native = Slic3r;

inline bool select(native::PresetCollection &collection, const std::string &name)
{
    collection.select_preset_by_name(name, true, true);
    const auto &selected = collection.get_edited_preset();
    return selected.is_system && selected.name == name;
}

inline bool compatible(const native::PresetBundle &bundle)
{
    const auto printer = bundle.printers.get_edited_preset_with_vendor_profile();
    const auto process = bundle.prints.get_edited_preset_with_vendor_profile();
    const auto filament = bundle.filaments.get_edited_preset_with_vendor_profile();
    return native::is_compatible_with_printer(process, printer) &&
           native::is_compatible_with_printer(filament, printer) &&
           native::is_compatible_with_print(filament, process, printer);
}

inline bool matches(const Presets &requested, const native::DynamicPrintConfig &config)
{
    const Presets resolved{config.opt_string("printer_model"), config.opt_string("printer_settings_id"),
                           config.opt_string("print_settings_id"), config.opt_string("filament_settings_id", 0u)};
    return resolved == requested && config.opt_float("nozzle_diameter", 0) == 0.4 &&
           config.option<native::ConfigOptionStrings>("post_process")->values.empty();
}

inline bool load(native::PresetBundle &bundle, const Presets &p)
{
    const auto loaded = bundle.load_configbundle("/profiles/PrusaResearch.ini",
        native::PresetBundle::LoadSystem, native::ForwardCompatibilitySubstitutionRule::Disable);
    return loaded.first.empty() && loaded.second && select(bundle.printers, p.printer) &&
           select(bundle.prints, p.process) && select(bundle.filaments, p.filament) && compatible(bundle);
}

inline bool configure(const Plate &plate, native::DynamicPrintConfig &config)
{
    native::PresetBundle bundle;
    const auto &p = plate.presets;
    if (!load(bundle, p))
        return false;
    bundle.update_multi_material_filament_presets();
    if (bundle.extruders_filaments.size() != 1)
        return false;
    bundle.set_filament_preset(0, p.filament);
    config = bundle.full_config_secure();
    config.option<native::ConfigOptionBool>("binary_gcode")->value = plate.format == Format::bgcode;
    config.normalize_fdm();
    return matches(p, config) && config.validate().empty();
}

inline bool fits(const native::TriangleMeshStats &bounds, const native::DynamicPrintConfig &config)
{
    // All three pinned beds are origin-aligned rectangles.
    const auto &corner = config.option<native::ConfigOptionPoints>("bed_shape")->values.at(2);
    return bounds.manifold() && bounds.min.z() == 0 && bounds.max.z() <= config.opt_float("max_print_height") &&
           bounds.max.x() <= corner.x() && bounds.max.y() <= corner.y();
}

struct Job {
    const Plate &plate;
    const std::vector<Part> &parts;
    Metadata &metadata;

    Job(const Plate &plate, Metadata &metadata) : plate(plate), parts(plate.parts), metadata(metadata) {}
};

class Binding {
    // One disposable process per plate. Keep native callbacks synchronous.
    tbb::global_control serial{tbb::global_control::max_allowed_parallelism, 1};
    native::DynamicPrintConfig config;
    native::Model model;
    native::Print print;
    indexed_triangle_set mesh;
    const Part *part = nullptr;
    Metadata *metadata = nullptr;
    std::string path;
    bool reflected = false;

    template<class State>
    void collect(const State &state)
    {
        for (const auto &warning : state.warnings)
            if (warning.current)
                metadata->warnings.push_back(warning.message);
    }

    bool estimates()
    {
        const auto &stats = print.print_statistics();
        metadata->grams = stats.total_weight;
        metadata->seconds = stats.normal_print_time_seconds;
        for (int i = 0; i < native::psCount; ++i)
            collect(print.step_state_with_warnings(static_cast<native::PrintStep>(i)));
        for (auto *object : print.objects())
            for (int i = 0; i < native::posCount; ++i)
                collect(object->step_state_with_warnings(static_cast<native::PrintObjectStep>(i)));
        return std::isfinite(metadata->grams) && metadata->grams > 0 &&
               std::isfinite(metadata->seconds) && metadata->seconds > 0;
    }

public:
    static bool supports(const Job &job) { return supported(job.plate); }

    bool setup(const Job &job)
    {
        // Prusa's locale initialization has a barrier for thread_count
        // participants. It must agree with the TBB limit in this process.
        native::thread_count = 1;
        metadata = &job.metadata;
        *metadata = {};
        if (!configure(job.plate, config))
            return false;
        if (!std::filesystem::create_directory("/tmp/job"))
            return false;
        path = job.plate.format == Format::bgcode ? "/tmp/job/plate.bgcode" : "/tmp/job/plate.gcode";
        return true;
    }

    ~Binding()
    {
        if (!path.empty()) {
            std::error_code ignored;
            std::filesystem::remove_all("/tmp/job", ignored);
        }
    }

    bool begin_part(const Part &input)
    {
        part = &input;
        const auto &m = part->geometry.transform;
        const double det = m[0]*(m[5]*m[10] - m[6]*m[9]) - m[1]*(m[4]*m[10] - m[6]*m[8])
                         + m[2]*(m[4]*m[9] - m[5]*m[8]);
        reflected = det < 0;
        return std::isfinite(det) && det != 0 && part->geometry.floats <= 9 * 100000;
    }

    bool triangle(slic3r::Point a, slic3r::Point b, slic3r::Point c)
    {
        const int first = static_cast<int>(mesh.vertices.size());
        if (reflected)
            std::swap(b, c);
        for (const auto &p : {a, b, c}) {
            if (std::any_of(p.begin(), p.end(), [](double v) { return v < 0 || v > 330; }))
                return false;
            mesh.vertices.emplace_back(p[0], p[1], p[2]);
        }
        mesh.indices.emplace_back(first, first + 1, first + 2);
        return true;
    }

    bool attach_solid()
    {
        native::its_merge_vertices(mesh);
        if (native::its_num_degenerate_faces(mesh) || native::its_volume(mesh) <= 0)
            return false;
        native::TriangleMesh solid(std::move(mesh));
        if (!fits(solid.stats(), config))
            return false;
        auto *object = model.add_object(part->object_id.c_str(), "", std::move(solid));
        object->volumes.front()->name = part->part_id;
        object->add_instance();
        return true;
    }

    template<class Check>
    bool slice(Check check)
    {
        if (!attach_solid() || check())
            return false;
        print.set_status_callback([this, check](const auto &) {
            if (check())
                print.cancel();
        });
        try {
            print.apply(model, config);
            if (print.empty() || !print.validate(&metadata->warnings).empty() || check())
                return false;
            print.process();
        } catch (const native::CanceledException &) {
            // Let run() return the original stop (including loss of access).
            return false;
        }
        return !check();
    }

    template<class Write>
    bool export_to(Write write)
    {
        Output output(write);
        native::GCodeProcessorResult result;
        try {
            if (print.export_gcode(path, &result) != path || !output.complete())
                return false;
            return !result.conflict_result && estimates();
        } catch (const std::exception &) {
            // Give the shared writer's sticky refusal priority.
            return false;
        }
    }
};

template<class Host>
Outcome slice(const Plate &plate, size_t limit, Host &host)
{
    Metadata metadata;
    try {
        auto result = slic3r::run<Binding>(Job(plate, metadata), limit, host);
        if (auto error = std::get_if<slic3r::BindingError>(&result))
            return *error;
        if (auto error = std::get_if<slic3r::OutputError>(&result))
            return *error;
        auto bytes = std::get<std::string>(std::move(result));
        const bool binary = plate.format == Format::bgcode;
        if (bytes.find(binary ? "GCDE" : "; generated by PrusaSlicer 2.9.8") != 0)
            return slic3r::OutputError::export_failed;
        return Artifact{plate.presets, plate.format, std::move(metadata), std::move(bytes)};
    } catch (const std::bad_alloc &) {
        return slic3r::OutputError::allocation_failed;
    } catch (const std::exception &) {
        return slic3r::BindingError::slice;
    }
}

} // namespace prism3d::prusa
