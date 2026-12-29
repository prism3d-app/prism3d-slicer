// Compare complete endpoint permutations, not just sorted lengths.
#include "arc_order.hpp"
#include <cstdio>
#include <random>

struct Arc {
    unsigned endpoint;
    double arc_length;
};

int main()
{
    std::mt19937 rng;
    for (unsigned size : {0, 1, 2, 6, 15, 16, 17, 23, 24, 25, 32, 63, 128, 257, 1024}) {
        for (unsigned levels : {1, 2, 3, 8, 64, 4096}) {
            for (int trial = 0; trial < 32; ++trial) {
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
        }
    }
}
