#include "BuildVolume.hpp"
#include "Format/bbs_3mf.hpp"
#include "Print.hpp"
#include "Utils.hpp"
#include <nlohmann/json.hpp>
#include <tbb/task_arena.h>

using namespace Slic3r;

namespace {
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
    if (print.empty() || print.objects().size() != model.objects.size())
        throw std::runtime_error("Unexpected printable objects");
}

// Bambu groups exclusion vertices in fours. Never process the altered plate.
void check_exclusion(const Model &model, DynamicPrintConfig config)
{
    config.option<ConfigOptionPoints>("bed_exclude_area")->values =
        {{125, 129}, {131, 129}, {131, 135}, {125, 135}};
    Print print;
    apply(print, model, config);
    std::vector<StringObjectException> warnings;
    const auto error = print.validate(&warnings);
    if (error.type != STRING_EXCEPT_OBJECT_COLLISION_IN_LAYER_PRINT || !warnings.empty())
        throw std::runtime_error("Expected exclusion collision, got: " + error.string);
    std::cout << "exclusion: " << error.string << std::endl;
}

// BambuStudio.cpp:9163-9209. Use the processor's time rather than reading
// an uninitialized first_layer_time from the CLI's calibration metadata.
PlateBBoxData bounds(Print &print, const PlateData &plate, float initial_time)
{
    PlateBBoxData data{};
    data.first_layer_time = initial_time;
    data.first_extruder = print.get_tool_ordering().first_extruder();
    data.nozzle_diameter = print.config().nozzle_diameter.get_at(data.first_extruder);
    data.bed_type = bed_type_to_gcode_string(print.config().curr_bed_type);
    BoundingBoxf all;
    auto add = [&](BBoxData part, const BoundingBox &scaled) {
        const auto box = unscaled(scaled);
        all.merge(box);
        part.bbox = {box.min.x(), box.min.y(), box.max.x(), box.max.y()};
        data.bbox_objs.push_back(std::move(part));
    };
    for (auto *object : print.objects()) {
        BBoxData part{};
        const auto box = object->get_first_layer_bbox(part.area, part.layer_height, part.name);
        part.area *= SCALING_FACTOR * SCALING_FACTOR;
        part.id = object->id().id;
        add(part, box);
    }
    if (print.has_wipe_tower()) {
        const auto corners = print.first_layer_wipe_tower_corners();
        if (!corners.empty()) {
            BBoxData tower{};
            tower.id = 1000;
            tower.name = "wipe_tower";
            add(tower, {corners.at(0), corners.at(2)});
        }
    }
    data.bbox_all = {all.min.x(), all.min.y(), all.max.x(), all.max.y()};
    for (const auto &info : plate.slice_filaments_info) {
        data.filament_ids.push_back(info.id);
        data.filament_colors.push_back(info.color);
    }
    return data;
}

// PartPlate.cpp:7539-7568 and BambuStudio.cpp:8617-8629, without a GUI.
PlateData plate_data(Model &model, DynamicPrintConfig &config, const std::string &model_id,
                     Print &print, GCodeProcessorResult &result)
{
    PlateData plate;
    plate.plate_index = 0;
    for (size_t i = 0; i < model.objects.size(); ++i)
        plate.objects_and_instances.emplace_back(i, 0);
    plate.printer_model_id = model_id;
    plate.nozzle_diameters = config.option("nozzle_diameter")->serialize();
    plate.gcode_file = result.filename;
    plate.is_sliced_valid = true;
    plate.gcode_prediction = std::to_string(int(result.print_statistics.modes[
        size_t(PrintEstimatedStatistics::ETimeMode::Normal)].time));
    plate.gcode_weight = (boost::format("%.2f") % print.print_statistics().total_weight).str();
    plate.first_layer_time = std::to_string(result.initial_layer_time);
    plate.toolpath_outside = result.toolpath_outside;
    plate.timelapse_warning_code = result.timelapse_warning_code;
    plate.is_label_object_enabled = result.label_object_enabled;
    for (const auto *key : {"filament_map_mode", "filament_map", "filament_volume_map"})
        plate.config.set_key_value(key, config.option(key)->clone());
    plate.filament_maps = plate.config.option<ConfigOptionInts>("filament_map")->values;
    plate.limit_filament_maps = result.limit_filament_maps;
    plate.layer_filaments = result.layer_filaments;
    plate.filament_change_sequence = result.filament_change_sequence;
    plate.nozzle_change_sequence = result.nozzle_change_sequence;
    plate.optimal_assignment = result.optimal_assignment;
    plate.pause_printing = result.pause_printing;
    plate.is_support_used = print.is_support_used();
    plate.support_material_on_wipe_tower = print.support_material_on_wipe_tower();
    plate.parse_filament_info(&result);
    for (auto &info : plate.slice_filaments_info) {
        std::string display;
        info.type = config.get_filament_type(display, info.id);
        info.color = config.opt_string("filament_colour", unsigned(info.id));
        info.filament_id = config.opt_string("filament_ids", unsigned(info.id));
    }
    return plate;
}

void store(Model &model, DynamicPrintConfig &config, const std::string &name,
           PlateData &plate, PlateBBoxData &box)
{
    const auto path = name + ".3mf";
    StoreParams params;
    params.path = path.c_str();
    params.model = &model;
    params.config = &config;
    params.id_bboxes = {&box};
    params.plate_data_list = {&plate};
    params.strategy = SaveStrategy::Silence | SaveStrategy::WithGcode | SaveStrategy::SplitModel |
                      SaveStrategy::UseLoadedId | SaveStrategy::ShareMesh;
    // The writer stages project_settings.config in Model's scratch directory.
    // Clean up synchronously instead of dispatching to the desktop manager.
    model.set_backup_path("/tmp/" + name + ".work");
    ScopeGuard cleanup([&] { model.remove_backup_path_if_exist(); });
    if (!store_bbs_3mf(params))
        throw std::runtime_error("3MF export failed");
}

void validate_plate(Print &print)
{
    std::vector<StringObjectException> warnings;
    const auto error = print.validate(&warnings);
    for (const auto &warning : warnings)
        std::cerr << "validation: " << warning.string << std::endl;
    if (!error.string.empty() || !warnings.empty())
        throw std::runtime_error("Validation: " + error.string);
}

void process(Model &model, DynamicPrintConfig &config, const std::string &name, const std::string &model_id)
{
    check_exclusion(model, config);
    Print print;
    apply(print, model, config);
    validate_plate(print);
    print.set_BBL_Printer(true);
    Model::setExtruderParams(config, model.objects.size());
    Model::setPrintSpeedTable(config, print.config());
    print.process();
    if (!print.get_conflict_string().empty())
        throw std::runtime_error(print.get_conflict_string());
    GCodeProcessorResult result;
    print.export_gcode("/tmp/" + name + ".gcode", &result);
    if (!print.finished() || result.moves.empty() || result.toolpath_outside ||
        result.filament_printable_reuslt.has_value())
        throw std::runtime_error("Incomplete or outside G-code");
    auto report = nlohmann::json::array();
    for (const auto &item : result.warnings)
        report.push_back({item.level, item.error_code, item.msg, item.params});
    std::cout << name << " moves: " << result.moves.size() << " warnings: " << report << std::endl;
    auto plate = plate_data(model, config, model_id, print, result);
    auto box = bounds(print, plate, result.initial_layer_time);
    store(model, config, name, plate, box);
}
}

void slice_boxes(Model &model, DynamicPrintConfig config, const std::string &name, const std::string &model_id)
{
    set_temporary_dir("/tmp");
    BuildVolume bed(config.option<ConfigOptionPoints>("printable_area")->values,
                    config.opt_float("printable_height"),
                    config.option<ConfigOptionPointsGroups>("extruder_printable_area")->values,
                    config.option<ConfigOptionFloatsNullable>("extruder_printable_height")->values);
    if (model.update_print_volume_state(bed) != model.objects.size())
        throw std::runtime_error("Wrong build volume");
    if (name != "P1S") {
        // Match the explicit dense H3C rack and no-AMS selection in the CLI.
        config.option<ConfigOptionInts>("extruder_nozzle_slot")->values.clear();
        config.option<ConfigOptionInts>("ams_nozzle_idx")->values = {-1};
    }
    tbb::task_arena(1).execute([&] { process(model, config, name, model_id); });
}
