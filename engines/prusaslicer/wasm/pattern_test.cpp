#define PRUSA_PATTERN_TRACE
#include "surface-trace.hpp"

#include <cassert>
#include <string>
#include <utility>
#include <vector>

namespace {
namespace trace = prism3d::prusa::pattern_trace;

struct Point {
    int32_t a, b;
    int32_t x() const { return a; }
    int32_t y() const { return b; }
};
struct Line { std::vector<Point> points; };
struct Thick {
    std::vector<Point> points;
    std::vector<double> width;
    std::pair<bool, bool> endpoints;
};
struct Region {
    struct { int vline, low, high; } left;
    float len1, len2;
};
struct Link { const Region *region; bool flipped; };
const std::vector<Line> lines{{{{-9, 3}, {14, -8}}}};
const std::vector<Thick> thick{{{{-1, 5}, {7, 0}}, {0.25, 0.375}, {true, false}}};

std::string emit(const trace::Record &record, uint32_t expected)
{
    std::string bytes;
    assert(record.emit([&](const char *p, size_t size) {
        bytes.append(p, size);
        return true;
    }, expected));
    return bytes;
}

// Two trial starts with a later strict improvement, not a prediction
// about any real geometry or standard library.
void chain()
{
    const Region regions[]{{{2, 1, 3}, 4.25f, 5.f}, {{5, 1, 5}, 6.f, 3.f}};
    const std::vector<Region> all(std::begin(regions), std::end(regions));
    const std::array queue{&all[1], &all[0]};
    trace::Chain observation(all, queue);
    observation.trial(1, true, false, 14.f);
    observation.accepted();
    observation.trial(0, false, true, 10.5f);
    observation.accepted();
    observation.finish(all, std::array<Link, 2>{{{&all[1], true}, {&all[0], false}}}, 10.5f);
}

// Decode scalar by scalar so a missing boundary or a shifted width
// cannot masquerade as a valid later call.
struct Reader {
    std::string bytes;
    size_t pos = 0;

    template<class T>
    void check(T expected)
    {
        assert(pos + sizeof(T) <= bytes.size());
        assert(std::memcmp(bytes.data() + pos, &expected, sizeof(T)) == 0);
        pos += sizeof(T);
    }
    void words(std::initializer_list<int32_t> values)
    {
        for (int32_t value : values)
            check(value);
    }
    void check_chain()
    {
        words({1, 2, 2, 1, 3});
        check(4.25f);
        check(5.f);
        words({5, 1, 5});
        check(6.f);
        check(3.f);
        words({2, 1, 0}); // Eligible region order.
        words({1, 1, 1, 0});
        check(14.f);
        words({2, 0, 0, 1});
        check(10.5f);
        words({0, 2}); // Winning trial.
        check(10.5f);
        words({2, 1, 1, 0, 0}); // Actual winning links.
    }
};

void mixed()
{
    trace::Record record;
    chain(); // No active call: must not leak into the next observation.
    {
        trace::Call call(&record, 0, 1, 1, false);
        chain();
        chain();
        call.finish(true, 0.5, lines, std::vector<Thick>{});
    }
    {
        trace::Call call(&record, 1, 0, 20, true);
        call.finish(false, 0.25, std::vector<Line>{}, thick);
    }
    Reader read{emit(record, 2)};
    read.words({int32_t(read.bytes.size() - 8), 2, 0, 1, 1, 0});
    read.check_chain();
    read.check_chain();
    read.words({0, 0});
    read.check(0.5);
    read.words({1, 2, -9, 3, 14, -8, 0});
    read.words({1, 0, 20, 1, 0, 0});
    read.check(0.25);
    read.words({0, 1, 2, -1, 5, 7, 0, 2});
    read.check(0.25);
    read.check(0.375);
    read.words({1, 0});
    assert(read.pos == read.bytes.size());
    assert(!record.emit([](const char *, size_t) { return true; }, 1));
    assert(!record.emit([](const char *, size_t) { return false; }, 2));
}

void failures()
{
    trace::Record record;
    try {
        trace::Call call(&record, 0, 0, 1, false);
        call.finish(true, 0.5, lines, std::vector<Thick>{});
        assert(false);
    } catch (const std::logic_error &) {}
    assert(!trace::active);
    record.reset();
    try {
        trace::Call call(&record, 0, 0, 20, true);
        call.finish(false, 0.25, std::vector<Line>(2000, lines.front()), thick);
        assert(false);
    } catch (const std::length_error &) {}
    assert(!trace::active);
    record.reset();
    assert(emit(record, 0) == std::string(8, '\0'));
    trace::Call call(&record, 1, 2, 20, true);
    call.caught();
    call.finish(false, 0.25, std::vector<Line>{}, std::vector<Thick>{});
    Reader read{emit(record, 1)};
    read.words({40, 1, 1, 2, 20, 1, 0, 1});
    read.check(0.25);
    read.words({0, 0});
    assert(read.pos == read.bytes.size());
}
} // namespace

int main()
{
    mixed();
    failures();
}
