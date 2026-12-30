#pragma once

#include <cstddef>
#include <limits>
#include <random>
#include <stdexcept>

namespace snapmaker_candidate {

// One possible region: reserve exactly one generator value for the index
// before upstream samples orientation. Don't also call the distribution:
// the standard doesn't specify how many draws its degenerate case consumes.
inline int region_index(std::mt19937_64 &rng, std::size_t count)
{
    if (count == 0 || count > std::size_t(std::numeric_limits<int>::max()))
        throw std::invalid_argument("invalid monotonic region queue size");
    if (count == 1) {
        rng.discard(1);
        return 0;
    }
    return std::uniform_int_distribution<>(0, int(count) - 1)(rng);
}

} // namespace snapmaker_candidate
