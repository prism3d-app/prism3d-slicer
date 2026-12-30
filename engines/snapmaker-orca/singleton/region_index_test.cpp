#include "region_index.hpp"

using snapmaker_candidate::region_index;

static bool rejects_without_drawing(std::size_t count)
{
    std::mt19937_64 rng;
    const auto before = rng;
    try {
        (void)region_index(rng, count);
        return false;
    } catch (const std::invalid_argument &) {
        return rng == before;
    }
}

static int expected_index(std::mt19937_64 &control, int count)
{
    if (count > 1)
        return std::uniform_int_distribution<>(0, count - 1)(control);
    (void)control();
    return 0;
}

int main()
{
    std::mt19937_64 candidate, control;
    constexpr int largest = std::numeric_limits<int>::max();
    for (int trial = 0; trial < 256; ++trial) {
        for (int count : {1, 1, 2, 3, 1, 16, 17, 255, 256, 257, largest}) {
            const int expected = expected_index(control, count);
            if (region_index(candidate, count) != expected || candidate != control)
                return 1;
            // The following upstream orientation expression sees this draw.
            if (candidate() != control())
                return 2;
        }
    }

    if (!rejects_without_drawing(0) || !rejects_without_drawing(std::size_t(largest) + 1))
        return 3;
}
