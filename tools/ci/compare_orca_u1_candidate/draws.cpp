// Compare both the queue index and the next (orientation) draw. Run once
// against Linux libstdc++ and once with the candidate code in wasm32.
#include "region_index.hpp"
#include <climits>
#include <cstdio>
#include <random>

template<class Generator>
void record(Generator &rng, int count)
{
#ifdef __EMSCRIPTEN__
    const int index = region_index(rng, count);
#else
    const int index = std::uniform_int_distribution<>(0, count - 1)(rng);
#endif
    std::printf("%d %d %llu\n", count, index, static_cast<unsigned long long>(rng()));
}

struct Rejection {
    using result_type = std::uint64_t;
    static constexpr result_type min() { return 0; }
    static constexpr result_type max() { return UINT64_MAX; }
    result_type operator()() { return calls++ == 0 ? 0 : max(); }
    int calls = 0;
};

int main()
{
    Rejection forced;
    record(forced, 3); // zero falls in the incomplete interval; redraw
    if (forced.calls != 3)
        return 1;

    for (int count : {1, 2, 3, 4, 5, 7, 10, 255, 256, 257, 65537, INT_MAX}) {
        std::mt19937_64 rng; // Orca starts each search with a fresh generator.
        for (int i = 0; i < 1024; ++i)
            record(rng, count);
    }
}
