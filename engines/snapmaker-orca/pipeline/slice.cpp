#include "BuildVolume.hpp"
#include "Format/STL.hpp"
#include "Layer.hpp"
#include "Print.hpp"
#include "Utils.hpp"
#include <cmath>
#include <nlohmann/json.hpp>
#include <tbb/task_arena.h>
#include <fstream>
#ifdef SNAPMAKER_PROJECT
#include "TriangleMeshSlicer.hpp"
#endif

using namespace Slic3r;
using nlohmann::json;

namespace {
void load(Model &model, const std::string &path, const DynamicPrintConfig &config, int dx)
{
    if (!load_stl(path.c_str(), &model) || model.objects.size() != 1)
        throw std::runtime_error("expected one STL object");
    model.curr_plate_index = 0;
    model.add_default_instances();
    auto &object = *model.objects.front();
    object.ensure_on_bed();
    if (object.instances.size() != 1 || object.facets_count() != 12)
        throw std::runtime_error("unexpected box topology");
    object.instances.front()->use_loaded_id_for_label = true;
    const auto bounds = object.instance_bounding_box(0);
    if (bounds.min != Vec3d(33 + dx, 27, 0) || bounds.max != Vec3d(43 + dx, 35, 3))
        throw std::runtime_error("unexpected box placement");
    BuildVolume bed(config.option<ConfigOptionPoints>("printable_area")->values,
                    config.opt_float("printable_height"));
    if (model.update_print_volume_state(bed) != 1)
        throw std::runtime_error("expected exactly one printable instance");
}

void apply(Print &print, const Model &model, const DynamicPrintConfig &config)
{
    print.set_status_callback([](const PrintBase::SlicingStatus &status) {
        using Status = PrintBase::SlicingStatus;
        if (status.warning_step != -1 || status.message_type != PrintStateBase::SlicingDefaultNotification ||
            (status.flags & (Status::UPDATE_PRINT_STEP_WARNINGS | Status::UPDATE_PRINT_OBJECT_STEP_WARNINGS)))
            std::cerr << "status: " << status.warning_step << " " << int(status.warning_level)
                      << " " << int(status.message_type) << " " << status.text << std::endl;
    });
    print.set_plate_origin(Vec3d::Zero());
    print.set_plate_index(0);
    print.apply(model, config);
    print.set_no_check_flag(false);
    if (print.empty() || print.objects().size() != 1 || print.extruders() != std::vector<unsigned>{0})
        throw std::runtime_error("unexpected print or tool mapping");
    if (!Print::check_multi_filaments_compatibility({print.config().filament_type.get_at(0)}))
        throw std::runtime_error("incompatible material");
}

// A validation-only positive control. Never process or export the altered bed.
void collision(const Model &model, DynamicPrintConfig config)
{
    config.option<ConfigOptionPoints>("bed_exclude_area")->values = {{34, 28}, {40, 28}, {34, 34}};
    Print print;
    apply(print, model, config);
    StringObjectException warning;
    const auto error = print.validate(&warning);
    if (!warning.string.empty() || error.type != STRING_EXCEPT_OBJECT_COLLISION_IN_LAYER_PRINT)
        throw std::runtime_error("unexpected collision result: " + error.string + warning.string);
    std::cout << "collision control: " << error.string << std::flush;
}

json geometry(const PrintObject &object)
{
    json layers = json::array();
    for (const auto *layer : object.layers()) {
        if (layer->lslices.size() != 1 || !layer->lslices.front().holes.empty())
            throw std::runtime_error("expected one solid island");
        layers.push_back({{"zNm", std::llround(scale_(layer->print_z))},
                          {"areaNm2", layer->lslices.front().area()}});
    }
    return layers;
}

void export_plate(Print &print, const std::string &name)
{
    const auto layers = geometry(*print.get_object(0));
    GCodeProcessorResult result;
    print.export_gcode("/tmp/" + name + ".gcode", &result, nullptr);
    if (result.moves.empty() || result.toolpath_outside || !result.bed_match_result.match)
        throw std::runtime_error("empty toolpath, outside or bed mismatch");
    json warnings = json::array();
    for (const auto &item : result.warnings)
        warnings.push_back({{"level", item.level}, {"code", item.error_code},
                            {"message", item.msg}, {"params", item.params}});
    std::cout << name << " processor warnings: " << warnings << std::endl;
    std::ofstream(name + ".json") << json{{"layers", layers}, {"moves", result.moves.size()},
                                         {"timelapseCode", result.timelapse_warning_code},
                                         {"warnings", warnings}};
}

#ifdef SNAPMAKER_PROJECT
// Feed the same repaired, world-space mesh and actual Print planes to the
// native multi-plane slicer and the browser. No contour simplification.
void contours(const PrintObject &object, const std::string &name)
{
    TriangleMesh mesh;
    if (!mesh.ReadSTLFile(("/in/" + name + ".stl").c_str()))
        throw std::runtime_error("could not read reference mesh");
    json vertices = json::array(), indices = json::array(), layers = json::array();
    for (const auto &v : mesh.its.vertices)
        vertices.push_back({v.x(), v.y(), v.z()});
    for (const auto &f : mesh.its.indices)
        indices.push_back({f.x(), f.y(), f.z()});
    std::vector<float> planes;
    for (const auto *layer : object.layers())
        planes.push_back(float(layer->slice_z));
    for (const auto &rings : slice_mesh(mesh.its, planes, MeshSlicingParams{})) {
        if (rings.size() != 1)
            throw std::runtime_error("expected a single contour");
        json points = json::array();
        for (const auto &p : rings.front().points)
            points.push_back({p.x(), p.y()});
        layers.push_back(points);
    }
    std::ofstream(name + ".contours.json") << json{{"vertices", vertices}, {"indices", indices},
                                                   {"planes", planes}, {"layers", layers}};
}
#endif

void slice(const DynamicPrintConfig &config, const std::string &name, int dx)
{
    Model model;
    load(model, "/in/" + name + ".stl", config, dx);
    if (!dx)
        collision(model, config);
    Print print;
    apply(print, model, config);
    print.full_print_config().save_to_json(name + ".applied.json", "project_settings",
                                           "project", Snapmaker_VERSION);
    StringObjectException warning;
    const auto error = print.validate(&warning);
    if (!error.string.empty() || !warning.string.empty())
        throw std::runtime_error("validation: " + error.string + warning.string);
    print.is_BBL_printer() = false;
    Model::setExtruderParams(config, 1);
    Model::setPrintSpeedTable(config, print.config());
    print.process();
    if (!print.get_conflict_string().empty())
        throw std::runtime_error(print.get_conflict_string());
#ifdef SNAPMAKER_PROJECT
    contours(*print.get_object(0), name);
#endif
    export_plate(print, name);
}
}

void slice_boxes(const DynamicPrintConfig &config)
{
    set_temporary_dir("/tmp");
    const auto errors = DynamicPrintConfig(config).validate(true);
    if (!errors.empty())
        throw std::runtime_error("invalid project: " + json(errors).dump());
    // Thread.cpp waits for every slot in the current arena. A global worker
    // cap alone can strand that barrier. Leave upstream's export arena intact.
    tbb::task_arena(1).execute([&] {
        slice(config, "original", 0);
        slice(config, "moved", 30);
    });
}
