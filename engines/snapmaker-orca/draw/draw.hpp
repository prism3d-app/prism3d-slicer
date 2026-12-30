#pragma once
#include <array>
#include <random>
#include <stdexcept>
#ifndef __EMSCRIPTEN__
#include <fstream>
#include <iomanip>
#endif

// Only the isolated browser control can consume an extra draw. The native
// observer and the instrumented baseline never touch the live generator.
#ifdef __EMSCRIPTEN__
static bool advance_singleton = false;
static std::array<double, 15> record;
extern "C" double *draw(int advance)
{
    advance_singleton = advance == 1;
    record.fill(0);
    return record.data();
}
#endif

struct DrawRecord {
    using Engine = std::mt19937_64;
    int trials = 0;
    int advanced = 0;
    std::array<double, 15> words{};

    // Compare actual engine states around the unmodified index sampler.
    // Only the preview is advanced to measure consumption.
    void index(Engine preview, Engine &live, size_t queue, int index)
    {
        const bool skipped = preview == live;
        const auto first = preview();
        const int consumed = skipped ? 0 : (preview == live ? 1 : -1);
#ifdef __EMSCRIPTEN__
        if (advance_singleton) {
            if (!skipped || queue != 1 || index != 0)
                throw std::runtime_error("not a skipped singleton");
            live.discard(1);
            ++advanced;
        }
#endif
        if (++trials == 1) {
            words[0] = queue;
            words[1] = index;
            words[2] = consumed;
            // Preserve uint64 draws as high/low halves across JSON and WASM.
            const auto second = preview();
            words[3] = uint32_t(first >> 32);
            words[4] = uint32_t(first);
            words[5] = uint32_t(second >> 32);
            words[6] = uint32_t(second);
        }
    }

    void direction(bool flipped)
    {
        if (trials == 1)
            words[7] = flipped;
    }

    void finish(size_t layer, size_t regions, float low, float high, bool flipped)
    {
        words[8] = layer;
        words[9] = regions;
        words[10] = low;
        words[11] = high;
        words[12] = trials;
        words[13] = advanced;
        words[14] = flipped;
#ifdef __EMSCRIPTEN__
        record = words;
#else
        // U1 has one surface on each exterior layer. Append so a duplicate
        // observation cannot silently replace an earlier one.
        std::ofstream file("draw-" + std::to_string(layer), std::ios::app);
        file << std::setprecision(17);
        for (double word : words)
            file << word << ' ';
        file << '\n';
#endif
    }
};
