#pragma once

#include <array>
#include <cstdint>
#include <cstring>
#include <stdexcept>

namespace prism3d::prusa::pattern_trace {

// Four 10 KiB records plus the four original 16 KiB surface records,
// framing and the largest pinned plan (20,500 bytes) fit in 128 KiB.
class Record {
    std::array<char, 10 * 1024> bytes{};
    uint32_t used = 0;
    uint32_t calls = 0;

public:
    void reset() { used = calls = 0; }
    uint32_t size() const { return used; }

    template<class T>
    void put(T value)
    {
        if (sizeof(value) > bytes.size() - used)
            throw std::length_error("pattern trace overflow");
        std::memcpy(bytes.data() + used, &value, sizeof(value));
        used += sizeof(value);
    }

    void word(uint32_t value) { put(value); }

    template<class Lines>
    void lines(const Lines &paths)
    {
        word(paths.size());
        for (const auto &line : paths) {
            word(line.points.size());
            for (const auto &p : line.points) {
                word(p.x());
                word(p.y());
            }
        }
    }

    template<class ThickLines>
    void widths(const ThickLines &paths)
    {
        for (const auto &line : paths) {
            word(line.width.size());
            for (double width : line.width)
                put(width);
            word(line.endpoints.first);
            word(line.endpoints.second);
        }
    }

    void completed() { ++calls; }

    template<class Write>
    bool emit(Write write, uint32_t expected) const
    {
        return calls == expected &&
               write(reinterpret_cast<const char *>(&used), sizeof(used)) &&
               write(reinterpret_cast<const char *>(&calls), sizeof(calls)) &&
               write(bytes.data(), used);
    }
};

// Only attribute chains reached synchronously within this exact call.
// Never retain upstream pointers between calls, even after an exception.
inline thread_local Record *active = nullptr;

class Call {
    Record *record;
    uint32_t chain_start = 0;
    bool failed = false;

public:
    Call(Record *out, uint32_t group, uint32_t polygon, uint32_t pattern, bool arachne)
        : record(out)
    {
        if (active)
            throw std::logic_error("nested fill observation");
        if (record) {
            record->word(group);
            record->word(polygon);
            record->word(pattern);
            record->word(arachne);
            chain_start = record->size();
            active = record;
        }
    }

    Call(const Call &) = delete;
    Call &operator=(const Call &) = delete;
    ~Call() { active = nullptr; }
    void caught() { failed = true; }

    template<class Lines, class ThickLines>
    void finish(bool monotonic, double spacing, const Lines &lines, const ThickLines &thick)
    {
        if (!record)
            return;
        active = nullptr;
        if (monotonic && !lines.empty() && chain_start == record->size())
            throw std::logic_error("missing monotonic chain");
        record->word(0); // end of chains
        record->word(failed);
        record->put(spacing);
        record->lines(lines);
        record->lines(thick);
        record->widths(thick);
        record->completed();
    }
};

// One pattern call can run the optimizer more than once. Keep the
// eligible queue in upstream order and use region indices, not addresses.
class Chain {
    Record *out = active;
    uint32_t trials = 0;
    uint32_t winner = 0;

public:
    template<class Regions, class Queue>
    Chain(const Regions &regions, const Queue &queue)
    {
        if (!out)
            return;
        out->word(1); // another chain
        out->word(regions.size());
        for (const auto &region : regions) {
            out->word(region.left.vline);
            out->word(region.left.low);
            out->word(region.left.high);
            out->put(region.len1);
            out->put(region.len2);
        }
        out->word(queue.size());
        for (const auto *region : queue)
            out->word(region - regions.data());
    }

    // Called after the upstream path is scored, before it may be swapped.
    void trial(uint32_t index, bool advanced, bool first_flipped, float cost)
    {
        if (!out)
            return;
        out->word(++trials); // one-based trial ordinal
        out->word(index);
        out->word(advanced);
        out->word(first_flipped);
        out->put(cost);
    }

    // Only the actual upstream improvement branch calls this, including
    // the zero-cost early exit. Do not infer the winner by re-scoring.
    void accepted() { winner = trials; }

    template<class Regions, class Path>
    void finish(const Regions &regions, const Path &best, float cost)
    {
        if (!out)
            return;
        if (!winner || best.empty())
            throw std::logic_error("missing monotonic winner");
        out->word(0); // end of trials
        out->word(winner);
        out->put(cost);
        out->word(best.size());
        for (const auto &link : best) {
            out->word(link.region - regions.data());
            out->word(link.flipped);
        }
    }
};

} // namespace prism3d::prusa::pattern_trace
