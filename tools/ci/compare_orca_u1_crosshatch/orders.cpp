// Compare complete endpoint permutations, not just sorted lengths.
#include "arc_order.hpp"
#include <cstdio>
#include <random>

struct Arc {
    unsigned endpoint;
    double arc_length;
};

void record(std::mt19937 &rng, unsigned size, unsigned levels)
{
    std::vector<Arc> arcs;
    for (unsigned i = 0; i < size; ++i)
        arcs.push_back({i, double(rng() % levels)});
#ifdef __EMSCRIPTEN__
    u1::order_arcs(arcs);
#else
    std::sort(arcs.begin(), arcs.end(), [](const Arc &a, const Arc &b) {
        return a.arc_length < b.arc_length;
    });
#endif
    for (const auto &arc : arcs)
        std::printf("%u ", arc.endpoint);
    std::puts("");
}

int main()
{
    std::mt19937 rng;
    for (unsigned size : {0, 1, 2, 6, 15, 16, 17, 23, 24, 25, 32, 63, 128, 257, 1024})
        for (unsigned levels : {1, 2, 3, 8, 64, 4096})
            for (int trial = 0; trial < 32; ++trial)
                record(rng, size, levels);

    // Force depth exhaustion separately: require stability, not Linux tie parity.
    std::vector<Arc> forced;
    for (unsigned i = 0; i < 32; ++i)
        forced.push_back({i, double(i % 2)});
    u1::order_range(forced.begin(), forced.end(), 0);
    for (unsigned i = 0; i < 32; ++i)
        if (forced[i].endpoint != 2 * (i % 16) + i / 16)
            return 1;
}
