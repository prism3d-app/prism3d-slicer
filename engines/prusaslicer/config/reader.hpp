#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>

namespace prism3d::prusa::config_trace {

// Only the typed payload of one independently verified stock snapshot.
class Reader {
    std::string_view remaining;

    std::string_view take(size_t count)
    {
        if (count > remaining.size())
            throw std::runtime_error("truncated setting");
        auto bytes = remaining.substr(0, count);
        remaining.remove_prefix(count);
        return bytes;
    }

    uint32_t word()
    {
        const auto bytes = take(4);
        uint32_t value = 0;
        for (unsigned i = 0; i < 4; ++i)
            value |= uint32_t(static_cast<unsigned char>(bytes[i])) << (8 * i);
        return value;
    }

public:
    static constexpr size_t capacity = 32 * 1024;

    explicit Reader(std::string_view data) : remaining(data)
    {
        if (data.size() > capacity)
            throw std::length_error("oversized settings");
    }

    bool flag()
    {
        const auto value = word();
        if (value > 1)
            throw std::runtime_error("invalid flag");
        return value != 0;
    }

    int integer()
    {
        const auto bits = word();
        int value;
        static_assert(sizeof(value) == sizeof(bits));
        std::memcpy(&value, &bits, sizeof(value));
        return value;
    }

    double real()
    {
        uint64_t bits = word();
        bits |= uint64_t(word()) << 32;
        double value;
        static_assert(sizeof(value) == sizeof(bits) && std::numeric_limits<double>::is_iec559);
        std::memcpy(&value, &bits, sizeof(value));
        if (!std::isfinite(value))
            throw std::runtime_error("non-finite setting");
        return value;
    }

    std::string text() { return std::string(take(word())); }

    bool nil(bool nullable)
    {
        const bool missing = flag();
        if (missing && !nullable)
            throw std::runtime_error("unexpected nil");
        return missing;
    }

    void expect(uint32_t type, bool nullable)
    {
        if (word() != type || flag() != nullable)
            throw std::runtime_error("setting type mismatch");
    }

    template<class Vector, class Read>
    void vector(Vector &values, bool nullable, Read read)
    {
        const auto size = word();
        // Each element needs at least its nil word. Never allocate from
        // an unchecked length, even for a vector of empty strings.
        if (size > remaining.size() / 4)
            throw std::length_error("invalid vector size");
        values.clear();
        for (uint32_t i = 0; i < size; ++i)
            values.emplace_back(read(nil(nullable)));
    }

    template<class Apply>
    void settings(uint32_t expected, Apply apply)
    {
        if (word() != expected)
            throw std::runtime_error("wrong key count");
        std::string previous;
        for (uint32_t i = 0; i < expected; ++i) {
            auto key = text();
            if (key <= previous || key.size() > 128)
                throw std::runtime_error("invalid setting key");
            apply(key);
            previous = std::move(key);
        }
        if (!remaining.empty())
            throw std::runtime_error("trailing settings");
    }
};

} // namespace prism3d::prusa::config_trace
