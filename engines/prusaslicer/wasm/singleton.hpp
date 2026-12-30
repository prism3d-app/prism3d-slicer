#pragma once

#include <cstddef>
#include <random>

namespace prism3d::prusa {

// Prusa 2.9.8 chain_monotonic_regions enters each trial with a nonempty
// queue. Match the pinned native index draw for a single eligible region;
// the next, independent orientation draw stays in FillRectilinear.cpp.
inline int first_region_index(std::size_t count, std::mt19937_64 &rng)
{
    if (count == 1) {
        (void)rng();
        return 0;
    }
    return std::uniform_int_distribution<>(0, int(count) - 1)(rng);
}

} // namespace prism3d::prusa
