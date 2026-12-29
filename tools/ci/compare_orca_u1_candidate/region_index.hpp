#pragma once

#include <cstdint>

// Match the pinned libstdc++ 13 downscaling of a full-width mt19937_64
// draw to [0, count). The nonempty queue supplies count. In particular,
// count == 1 consumes one draw before Orca selects the orientation.
template<class Generator>
inline int region_index(Generator &rng, std::uint64_t count)
{
    static_assert(Generator::min() == 0 && Generator::max() == UINT64_MAX);
    // Lemire multiply-high: discard the incomplete interval to avoid bias.
    const auto threshold = -count % count;
    for (;;) {
        const auto product = static_cast<unsigned __int128>(rng()) * count;
        if (static_cast<std::uint64_t>(product) >= threshold)
            return static_cast<int>(product >> 64);
    }
}
