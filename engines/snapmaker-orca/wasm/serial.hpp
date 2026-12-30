#pragma once
#include <memory>

// TriangleMeshSlicer submits independent facet and layer ranges.
namespace tbb {
template<class T> using scalable_allocator = std::allocator<T>;
template<class T> struct blocked_range {
    T first, last;
    blocked_range(T first, T last) : first(first), last(last) {}
    T begin() const { return first; }
    T end() const { return last; }
};
template<class Range, class Body>
void parallel_for(const Range &range, Body body)
{
    if (range.begin() < range.end())
        body(range);
}
}
