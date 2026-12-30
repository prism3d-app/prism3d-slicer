#include <cstdio>
#include <initializer_list>
#include <random>

// Isolate the first two choices in PrusaSlicer 2.9.8 FillRectilinear.cpp
// (chain_monotonic_regions, lines 2438-2439). A singleton still goes
// through the distribution. Its consumption of engine words is not portable.
int main()
{
    for (int count : {1, 2}) {
        std::mt19937_64 rng;
        const auto initial = rng;
        const int first = std::uniform_int_distribution<>(0, count - 1)(rng);
        const bool advanced = rng != initial;
        const auto word = rng();
        const bool flipped = word > rng.max() / 2;
        if (first < 0 || first >= count)
            return 1;
        std::printf("queue=%d index=%d advanced=%d orientationWord=%llu start=left.%s\n",
                    count, first, advanced, static_cast<unsigned long long>(word),
                    flipped ? "high" : "low");
    }
}
