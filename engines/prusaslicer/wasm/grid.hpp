#pragma once

// Lightning infill searches an unpartitioned rectangular grid.
namespace tbb {
template<class I> struct blocked_range2d {
    blocked_range<I> y, x;
    blocked_range2d(I top, I bottom, I left, I right) : y(top, bottom), x(left, right) {}
    const blocked_range<I> &rows() const { return y; }
    const blocked_range<I> &cols() const { return x; }
};

template<class I, class Body>
void parallel_for(const blocked_range2d<I> &range, Body body)
{
    if (range.rows().begin() < range.rows().end() && range.cols().begin() < range.cols().end())
        body(range);
}
} // namespace tbb
