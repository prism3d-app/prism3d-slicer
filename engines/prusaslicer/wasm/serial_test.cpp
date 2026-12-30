#include "serial.hpp"
#include "grid.hpp"
#include "pipeline.hpp"
#include <cassert>

namespace {
void ranges()
{
    std::vector<int> visited;
    const auto visit = [&](tbb::blocked_range<int> r) {
        assert(r.size() > 0 && r.size() <= 3);
        for (int i = r.begin(); i < r.end(); ++i)
            visited.push_back(i);
    };
    tbb::parallel_for(tbb::blocked_range<int>(1, 0), visit);
    tbb::parallel_for(tbb::blocked_range<int>(1, 1), visit, tbb::simple_partitioner{});
    tbb::parallel_for(tbb::blocked_range<int>(2, 9, 3), visit, tbb::simple_partitioner{});
    assert((visited == std::vector<int>{2, 3, 4, 5, 6, 7, 8}));
}

void grid()
{
    int count = 0;
    const auto visit = [&](const tbb::blocked_range2d<int> &r) {
        ++count;
        assert(r.rows().begin() == -1 && r.rows().end() == 2);
        assert(r.cols().begin() == 4 && r.cols().end() == 9);
    };
    tbb::parallel_for(tbb::blocked_range2d<int>(0, 0, 1, 4), visit);
    tbb::parallel_for(tbb::blocked_range2d<int>(0, 2, 4, 3), visit);
    tbb::parallel_for(tbb::blocked_range2d<int>(-1, 2, 4, 9), visit);
    assert(count == 1);
}

void groups()
{
    int count = 0;
    tbb::task_group group;
    group.run([&] { ++count; });
    group.run([&] { count += 2; });
    group.wait();
    assert(count == 3);
}

// Like the pressure equalizer, hold a token back and flush it on an
// extra input. The return value accompanying stop must not reach a filter.
void pipeline(bool cancel)
{
    constexpr auto order = tbb::filter_mode::serial_in_order;
    using Token = std::unique_ptr<int>;
    int next = 0;
    auto source = tbb::make_filter<void, Token>(order, [&](tbb::flow_control &control) -> Token {
        if (next == 3)
            control.stop();
        ++next;
        return next == 3 ? nullptr : std::make_unique<int>(next);
    });
    Token held;
    auto delay = tbb::make_filter<Token, Token>(order, [&](Token in) {
        if (cancel && held)
            throw std::runtime_error("stop");
        return std::exchange(held, std::move(in));
    });
    std::vector<int> output;
    auto sink = tbb::make_filter<Token, void>(order, [&](Token in) { output.push_back(in ? *in : 0); });
    try {
        tbb::parallel_pipeline(12, source & delay & sink);
        assert(!cancel);
        assert(next == 4);
        assert(!held);
        assert((output == std::vector<int>{0, 1, 2}));
    } catch (const std::runtime_error &) {
        assert(cancel);
        assert(next == 2);
        assert(output == std::vector<int>{0});
    }
}
} // namespace

int main()
{
    ranges();
    grid();
    groups();
    pipeline(true);
    pipeline(false);
}
