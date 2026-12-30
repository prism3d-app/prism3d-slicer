#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace prism3d::prusa::config_trace {

// Private diagnostic bytes, never an input format. Build the entire observation
// before opening an output file so a rejected option cannot publish a prefix.
class Record {
    std::string bytes;

    void append(const char *data, size_t size)
    {
        if (size > limit - bytes.size())
            throw std::length_error("configuration trace overflow");
        bytes.append(data, size);
    }

public:
    static constexpr size_t limit = 1024 * 1024;
    const std::string &data() const { return bytes; }

    void word(uint32_t value)
    {
        char le[4];
        for (unsigned i = 0; i < 4; ++i)
            le[i] = static_cast<char>(value >> (8 * i));
        append(le, sizeof(le));
    }

    void count(size_t size)
    {
        if (size > limit)
            throw std::length_error("invalid configuration count");
        word(static_cast<uint32_t>(size));
    }

    void text(const std::string &value)
    {
        count(value.size());
        append(value.data(), value.size());
    }

    void real(double value)
    {
        static_assert(sizeof(double) == 8 && std::numeric_limits<double>::is_iec559);
        if (!std::isfinite(value))
            throw std::runtime_error("non-finite configuration value");
        uint64_t bits;
        std::memcpy(&bits, &value, sizeof(bits));
        word(static_cast<uint32_t>(bits));
        word(static_cast<uint32_t>(bits >> 32));
    }

    template<class Value>
    void relative(const Value &v)
    {
        real(v.value);
        word(v.percent);
    }

    template<class Option, class Values, class Emit>
    void vector(const Option &option, const Values &values, Emit emit)
    {
        if (option.size() != values.size())
            throw std::runtime_error("incomplete configuration vector");
        count(values.size());
        for (size_t i = 0; i < values.size(); ++i) {
            const bool nil = option.nullable() && option.is_nil(i);
            word(nil);
            if (!nil)
                emit(values[i]);
        }
    }

    template<class Emit>
    void options(std::vector<std::string> keys, Emit emit)
    {
        std::sort(keys.begin(), keys.end());
        if (keys.empty() || std::adjacent_find(keys.begin(), keys.end()) != keys.end())
            throw std::runtime_error("invalid configuration keys");
        count(keys.size());
        for (const auto &key : keys) {
            text(key);
            emit(key);
        }
    }
};

} // namespace prism3d::prusa::config_trace
