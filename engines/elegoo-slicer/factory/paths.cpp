// Closed one-nozzle, by-layer fixture. No Print, GUI, or release outputs.
#include "paths.hpp"
#include "GCode/ToolOrderUtils.hpp"
#include "GCode/WipeTower2.hpp"
#include "PlaceholderParser.hpp"

#include <iomanip>
#include <numeric>

namespace Slic3r {
// Only the state read by the extracted XY transform.
struct WipeTowerIntegration {
    bool m_single_extruder_multi_material;
    std::vector<Vec2d> m_extruder_offsets;
    std::string post_process_wipe_tower_moves(const WipeTower::ToolChangeResult &,
                                               const Vec2f &, float) const;
};
#include "tower.inc"
}

using namespace Slic3r;
using Tools = std::vector<unsigned>;
using Schedule = std::vector<Tools>;
using Change = WipeTower::ToolChangeResult;
using Tower = std::vector<std::vector<Change>>;

static void require_layer_sequence(const FullPrintConfig &cfg, size_t count)
{
    if (cfg.print_sequence != PrintSequence::ByLayer || cfg.other_layers_print_sequence_nums.value ||
        cfg.first_layer_print_sequence.values != std::vector<int>{0} ||
        cfg.filament_map.values != std::vector<int>(count, 1) ||
        cfg.enable_prime_tower.value != (count > 1))
        throw std::runtime_error("unexpected sequence, mapping or tower activation");
}

static void require_tower_mode(const FullPrintConfig &cfg)
{
    if (cfg.wipe_tower_type != WipeTowerType::Type2 || !cfg.single_extruder_multi_material ||
        cfg.single_extruder_multi_material_priming || cfg.wipe_tower_filament.value ||
        cfg.wipe_tower_no_sparse_layers || cfg.enable_wrapping_detection)
        throw std::runtime_error("unsupported wipe or priming mode");
}

static Schedule collect_layers(const std::vector<ObjectLayers> &objects, const Tools &tools)
{
    Schedule layers(objects.front().size());
    for (auto tool : tools) {
        const auto &object = objects[tool];
        if (object.size() != layers.size())
            throw std::runtime_error("different layer counts");
        for (size_t i = 0; i < layers.size(); ++i) {
            if (object[i].z != objects.front()[i].z || object[i].trace.empty())
                throw std::runtime_error("expected co-planar, populated layers");
            layers[i].push_back(tool);
        }
    }
    return layers;
}

static Schedule schedule(const FullPrintConfig &cfg, const std::vector<ObjectLayers> &objects)
{
    if (objects.size() != 1 && objects.size() != 2)
        throw std::runtime_error("expected one or two boxes");
    require_layer_sequence(cfg, objects.size());
    Tools tools(objects.size());
    std::iota(tools.begin(), tools.end(), 0);
    const auto layers = collect_layers(objects, tools);
    // ToolOrdering::generate_first_layer_tool_order: one large contour per
    // filament. Descending minimum area, one-based ID order for ties.
    auto first = [&](int layer, std::vector<int> &order) {
        if (layer != 0)
            return false;
        for (auto tool : tools)
            order.push_back(tool + 1);
        std::stable_sort(order.begin(), order.end(), [&](int a, int b) {
            return objects[a - 1].front().area > objects[b - 1].front().area;
        });
        return true;
    };
    // Type 2 with purge outside the tower uses prime volume for the solver,
    // not the directional purge matrix used by the filament-change macro.
    const float cost = cfg.prime_volume.value * cfg.flush_multiplier.get_at(0);
    FlushMatrix costs(tools.size(), std::vector<float>(tools.size(), cost));
    Schedule result;
    reorder_filaments_for_minimum_flush_volume(tools, std::vector<int>(tools.size(), 0),
                                                layers, {costs}, first, &result);
    return result;
}

static void require_order(const Schedule &order, size_t count, size_t layers)
{
    if (order.size() != layers)
        throw std::runtime_error("missing scheduled layer");
    Tools tools(count);
    std::iota(tools.begin(), tools.end(), 0);
    for (const auto &layer : order)
        if (!std::is_permutation(layer.begin(), layer.end(), tools.begin(), tools.end()))
            throw std::runtime_error("missing or extra scheduled tool");
}

static void plan(WipeTower2 &tower, const FullPrintConfig &cfg, const ObjectLayers &layers,
                 const Schedule &order)
{
    unsigned previous = order.front().front();
    for (size_t i = 0; i < layers.size(); ++i) {
        const auto &layer = layers[i];
        if (order[i].front() != previous)
            throw std::runtime_error("unexpected layer boundary change");
        tower.plan_toolchange(layer.z, layer.height, previous, previous);
        const unsigned next = order[i].back();
        float purge = cfg.flush_volumes_matrix.values.at(previous * order[i].size() + next);
        purge *= cfg.flush_multiplier.get_at(0);
        purge = std::max(0.f, purge - float(cfg.grab_length.get_at(0)) * 2.4f);
        tower.plan_toolchange(layer.z, layer.height, previous, next, cfg.prime_volume.value, purge);
        previous = next;
    }
}

static FlushMatrix tower_volumes(const FullPrintConfig &cfg, const Tools &tools)
{
    if (cfg.purge_in_prime_tower || cfg.flush_into_objects || cfg.flush_into_infill)
        throw std::runtime_error("expected separate purge");
    FlushMatrix wipe(tools.size(), std::vector<float>(tools.size()));
    for (auto a : tools)
        for (auto b : tools)
            if (cfg.flush_volumes_matrix.values.at(a * tools.size() + b) > 0)
                wipe[a][b] = cfg.prime_volume.value;
    return wipe;
}

static Tower generate(const FullPrintConfig &cfg, const ObjectLayers &layers, const Schedule &order)
{
    Tools priming = order.front();
    std::rotate(priming.begin(), priming.begin() + 1, priming.end());
    const auto wipe = tower_volumes(cfg, priming);
    WipeTower2 tower(cfg, cfg, 0, Vec3d::Zero(), wipe, priming.front());
    // set_extruder appends one slot per call; initialize in ID order, not prime order.
    for (size_t tool = 0; tool < priming.size(); ++tool)
        tower.set_extruder(tool, cfg);
    // Initialize tower state even though SEMM priming lines aren't exported.
    tower.prime(layers.front().height, priming, false);
    plan(tower, cfg, layers, order);
    Tower changes;
    tower.generate(changes);
    if (changes.size() != layers.size() || !tower.layer_finished())
        throw std::runtime_error("incomplete prime tower");
    tower.set_layer(layers.back().z + cfg.layer_height.value, cfg.layer_height.value, 0, false, true);
    changes.push_back({tower.tool_change(unsigned(-1))});
    return changes;
}

static std::string change_template(const FullPrintConfig &cfg, const DynamicPrintConfig &project,
                                   const Change &change, const ObjectLayer &layer, bool first)
{
    PlaceholderParser parser(&project);
    const unsigned next = change.new_tool;
    const auto &temp = first ? cfg.nozzle_temperature_initial_layer : cfg.nozzle_temperature;
    const float area = float(M_PI / 4 * std::pow(cfg.filament_diameter.get_at(next), 2));
    auto rate = [&](int tool) { return int(60 * cfg.filament_max_volumetric_speed.get_at(tool) / area); };
    parser.set("next_extruder", next);
    parser.set("max_layer_z", layer.z);
    parser.set("flush_length", double(change.purge_volume / area));
    parser.set("old_filament_temp", temp.get_at(change.initial_tool));
    parser.set("new_filament_temp", temp.get_at(next));
    parser.set("old_filament_e_feedrate", rate(change.initial_tool));
    parser.set("new_filament_e_feedrate", rate(next));
    return parser.process(cfg.change_filament_gcode.value, next);
}

static const Change &layer_change(const std::vector<Change> &changes, const Tools &order)
{
    const auto &change = changes.at(0);
    if (changes.size() != 1 || change.initial_tool != order.front() ||
        change.new_tool != order.back() || change.purge_volume <= 0)
        throw std::runtime_error("unexpected tower change");
    return change;
}

void write_paths(const FullPrintConfig &cfg, const DynamicPrintConfig &project,
                 const std::vector<ObjectLayers> &objects, std::ostream &out)
{
    require_tower_mode(cfg);
    const auto order = schedule(cfg, objects);
    const auto &layers = objects.front();
    require_order(order, objects.size(), layers.size());
    const Tower tower = cfg.enable_prime_tower ? generate(cfg, layers, order) : Tower{};
    const WipeTowerIntegration exporter{cfg.single_extruder_multi_material.value, cfg.extruder_offset.values};
    const Vec2f xy(cfg.wipe_tower_x.get_at(0), cfg.wipe_tower_y.get_at(0));
    const float angle = float(cfg.wipe_tower_rotation_angle.value) / 180.f * float(M_PI);
    auto emit = [&](const Change &change, const std::string &macro) {
        auto moves = exporter.post_process_wipe_tower_moves(change, xy, angle);
        const std::string placeholder = "[change_filament_gcode]";
        const auto pos = moves.find(placeholder);
        if (macro.empty() != (pos == std::string::npos))
            throw std::runtime_error("unexpected change template slot");
        if (!macro.empty())
            moves.replace(pos, placeholder.size(), macro);
        out << "Tower\n" << moves << "End tower\n";
    };
    for (size_t i = 0; i < layers.size(); ++i) {
        out << objects[order[i].front()][i].trace;
        if (tower.empty())
            continue;
        const auto &change = layer_change(tower[i], order[i]);
        emit(change, change_template(cfg, project, change, layers[i], i == 0));
        out << objects[change.new_tool][i].trace;
    }
    if (!tower.empty())
        emit(tower.back().front(), {});
}
