#include "singleton.hpp"

#include <cassert>
#include <initializer_list>

using prism3d::prusa::first_region_index;

// Compare whole engine states, not just the chosen index or a direction
// bit. Mixed trials must keep the platform's own non-singleton sampler.
static void mixed(std::mt19937_64 rng)
{
    auto expected = rng;
    for (int round = 0; round < 64; ++round) {
        for (int count : {1, 1, 2, 1, 3, 8, 11, 1, 2, 257}) {
            int index = 0;
            if (count == 1)
                expected.discard(1);
            else
                index = std::uniform_int_distribution<>(0, count - 1)(expected);
            assert(first_region_index(count, rng) == index);
            assert(rng == expected);
            // Consume the following orientation word on both sides.
            assert(rng() == expected());
        }
    }
}

int main()
{
    std::mt19937_64 rng;
    assert(first_region_index(1, rng) == 0);
    const auto orientation = rng();
    assert(orientation == 4620546740167642908ULL);
    assert(orientation <= rng.max() / 2);
    mixed(std::mt19937_64{});
    mixed(std::mt19937_64{1234567});
    rng.discard(std::mt19937_64::state_size - 3);
    mixed(rng); // Singleton immediately before the next state refresh.
}
