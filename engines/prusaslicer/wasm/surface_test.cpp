#include "surface-trace.hpp"

#include <cassert>
#include <cmath>
#include <string>
#include <vector>

namespace {
namespace trace = prism3d::prusa::surface_trace;

// Small synthetic stand-ins for the two independent observation points.
struct Point {
    int32_t a, b;
    int32_t x() const { return a; }
    int32_t y() const { return b; }
};
struct Ring { std::vector<Point> points{{-1, 2}, {3, 4}, {5, 6}}; };
struct Surface {
    unsigned surface_type = 2, thickness_layers = 1, extra_perimeters = 0;
    double thickness = -1, bridge_angle = 0.75;
    struct { Ring contour; std::vector<Ring> holes{Ring{}}; } expolygon;
};
struct Region {
    std::vector<Surface> inputs{Surface{}};
    const auto &fill_surfaces() const { return inputs; }
};
struct Layer {
    unsigned number;
    Region *region;
    unsigned id() const { return number - 1; }
    auto regions() const { return std::array{region}; }
};
struct Flow {
    float width() const { return 0.4f; }
    float height() const { return 0.2f; }
    float spacing() const { return 0.35f; }
    float nozzle_diameter() const { return 0.4f; }
    bool bridge() const { return true; }
};
struct Group {
    unsigned region_id = 0;
    std::vector<int> expolygons{1};
    struct {
        unsigned extruder = 0, pattern = 1;
        bool bridge = true;
        float bridge_angle = 0.75f, density = 100.f;
        Flow flow;
    } params;
    Surface surface;
};
struct Fill {
    unsigned layer_id;
    double z = 0.2, angle = 0.8, spacing = 0.35, overlap = 0;
    int link_max_length = 0, loop_clipping = 60;
    struct { bool defined = true; Point min{-9, -7}, max{10, 6}; } bounding_box{};
};
struct Params {
    float density = 1, anchor_length = 1000, anchor_length_max = 1000;
    double resolution = 0.0125, layer_height = 0.2;
    bool dont_adjust = false, monotonic = false, complete = false;
    bool use_arachne = false, prefer_clockwise_movements = false;
};

std::string observe(Region region, Group group, Params params)
{
    trace::reset();
    for (unsigned number : {15, 14, 3, 1}) {
        auto *record = trace::begin_layer(Layer{number, &region});
        record->pattern(0, group, Fill{number - 1}, params);
        if (number == 15) {
            record->pattern(1, group, Fill{number - 1}, params);
            record->finish(std::array{group, group});
        } else
            record->finish(std::array{group});
    }
    std::string bytes;
    assert(trace::emit([&](const char *p, size_t n) {
        bytes.append(p, n);
        return true;
    }, Point{33, 27}));
    return bytes;
}

int32_t word(const std::string &bytes, size_t offset)
{
    int32_t value;
    assert(offset + sizeof(value) <= bytes.size());
    std::memcpy(&value, bytes.data() + offset, sizeof(value));
    return value;
}

void empty_layers()
{
    trace::reset();
    std::string result;
    const auto append = [&](const char *data, size_t size) {
        result.append(data, size);
        return true;
    };
    Region empty;
    empty.inputs.clear();
    for (unsigned layer : {1, 3, 14})
        trace::begin_layer(Layer{layer, &empty})->finish(std::vector<Group>{});
    assert(!trace::emit(append, Point{})); // Missing layer 15.
    Region classified;
    auto *last = trace::begin_layer(Layer{15, &classified});
    assert(!trace::emit(append, Point{})); // No end-of-loop observation yet.
    assert(result.empty());
    Group clipped;
    clipped.expolygons.clear();
    last->finish(std::array{clipped});
    assert(trace::emit(append, Point{}));
    assert(word(result, 8) == 12); // Layer, classified count, group count.
    assert(word(result, 12) == 0 && word(result, 16) == 1);
    assert(word(result, 20) == 0 && word(result, 24) == 0);
    assert(word(result, result.size() - 8) == 1);
    assert(word(result, result.size() - 4) == 0);
}

void missing_dispatch()
{
    trace::reset();
    Region region;
    auto *record = trace::begin_layer(Layer{1, &region});
    try {
        record->finish(std::array{Group{}});
        assert(false);
    } catch (const std::logic_error &) {}
    assert(record->failure());
}
} // namespace

int main()
{
    empty_layers();
    missing_dispatch();
    const auto bytes = observe({}, {}, {});
    assert(word(bytes, 0) == 33 && word(bytes, 4) == 27);
    size_t offset = 8;
    for (int layer : {1, 3, 14, 15}) {
        assert(word(bytes, offset + 4) == (layer == 15 ? 2 : 1));
        assert(word(bytes, offset + 8) == layer);
        assert(word(bytes, offset + 12) == 1);
        assert(word(bytes, offset + 16) == 2);
        assert(word(bytes, offset + 48) == -1);
        offset += 8 + word(bytes, offset);
    }
    assert(offset == bytes.size());

    Region region;
    region.inputs.front().expolygon.holes.front().points.front().a++;
    assert(bytes != observe(region, {}, {}));
    Group group;
    group.params.pattern++;
    assert(bytes != observe({}, group, {}));
    Params params;
    params.resolution = std::nextafter(params.resolution, 1.);
    assert(bytes != observe({}, {}, params));
    assert(bytes == observe({}, {}, {}));
    assert(!trace::emit([](const char *, size_t) { return false; }, Point{}));

    trace::reset();
    assert(!trace::begin_layer(Layer{2, &region}));
    trace::begin_layer(Layer{1, &region});
    assert(!trace::emit([](const char *, size_t) { return true; }, Point{}));
    region.inputs.front().expolygon.contour.points.resize(2048);
    try {
        trace::begin_layer(Layer{3, &region});
        assert(false);
    } catch (const std::length_error &) {}
    assert(bytes == observe({}, {}, {}));
}
