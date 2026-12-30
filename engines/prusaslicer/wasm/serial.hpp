#pragma once

// Only the range operations used by the mesh slice. Execute the entire
// range once, including the reduction identity; no pool, TLS or atomics.
#include <memory>
#include <mutex>
#include <vector>

namespace tbb {
template<class T> using scalable_allocator = std::allocator<T>;
template<class T> using concurrent_vector = std::vector<T>;
using spin_mutex = std::mutex;
namespace this_task_arena {
inline int max_concurrency() { return 1; }
}

template<class I> struct blocked_range {
    I first, last;
    blocked_range(I first, I last, size_t = 1) : first(first), last(last) {}
    I begin() const { return first; }
    I end() const { return last; }
    size_t size() const { return last - first; }
};

template<class Range, class Body>
void parallel_for(const Range &range, Body body)
{
    if (range.begin() != range.end())
        body(range);
}

template<class Range, class T, class Body, class Join>
T parallel_reduce(const Range &range, T identity, Body body, Join)
{
    return range.begin() == range.end() ? identity : body(range, identity);
}
} // namespace tbb
