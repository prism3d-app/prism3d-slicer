#pragma once

// One worker. Execute unpartitioned ranges once with the reduction
// identity. Print::process also requests explicit grain-sized tasks.
#include <algorithm>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <vector>

namespace tbb {
template<class T> using scalable_allocator = std::allocator<T>;
template<class T> using concurrent_vector = std::vector<T>;
using spin_mutex = std::mutex;
namespace this_task_arena {
inline int max_concurrency() { return 1; }
}

// SupportMaterial and TreeModelVolumes submit independent tasks. Work
// and exceptions are synchronous, so nothing is outstanding at wait().
struct task_group {
    template<class Body> void run(Body body) { body(); }
    void wait() const {}
};

template<class I> struct blocked_range {
    I first, last;
    size_t grain;
    blocked_range(I first, I last, size_t grain = 1) : first(first), last(last), grain(grain) {}
    I begin() const { return first; }
    I end() const { return last; }
    size_t size() const { return last - first; }
};

template<class Range, class Body>
void parallel_for(const Range &range, Body body)
{
    if (range.begin() < range.end())
        body(range);
}

struct simple_partitioner {};

template<class I, class Body>
void parallel_for(const blocked_range<I> &range, Body body, simple_partitioner)
{
    if (!range.grain)
        throw std::invalid_argument("zero grain");
    for (I first = range.begin(); first < range.end();) {
        I last = first + std::min(range.grain, size_t(range.end() - first));
        body(blocked_range<I>(first, last, range.grain));
        first = last;
    }
}

template<class Range, class T, class Body, class Join>
T parallel_reduce(const Range &range, T identity, Body body, Join)
{
    return range.begin() < range.end() ? body(range, identity) : identity;
}
} // namespace tbb
