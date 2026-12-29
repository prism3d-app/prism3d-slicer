#pragma once

#include <algorithm>
#include <cstddef>
#include <new>
#include <optional>
#include <string>
#include <utility>
#include <variant>

namespace prism3d::slic3r {

enum class OutputError {
    limit_exceeded,
    cancelled,
    access_denied,
    allocation_failed,
    export_failed,
    empty_output,
};

using OutputResult = std::variant<std::string, OutputError>;

// One synchronous export. check() returns an optional refusal; produce(write)
// returns true only after all exporter work (including flush/close) succeeds.
// Only this scope can commit bytes, even if produce ignores a failed write.
template<class Check, class Export>
[[nodiscard]] OutputResult export_bounded(std::size_t limit, Check check, Export produce)
{
    std::string bytes;
    limit = std::min(limit, bytes.max_size());
    std::optional<OutputError> failure;

    const auto reject = [&](OutputError error) {
        failure = error;
        std::string{}.swap(bytes);
        return false;
    };

    const auto ready = [&] {
        if (failure)
            return false;
        if (auto error = check())
            return reject(*error);
        return true;
    };

    const auto write = [&](const char *data, std::size_t count) {
        if (!ready())
            return false;
        // Check the entire chunk before reading it. Adding count can wrap on wasm32.
        if (count > limit - bytes.size())
            return reject(OutputError::limit_exceeded);
        if (count == 0)
            return true;
        if (!data)
            return reject(OutputError::export_failed);
        try {
            bytes.append(data, count);
        } catch (const std::bad_alloc &) {
            return reject(OutputError::allocation_failed);
        }
        return true;
    };

    if (!ready())
        return *failure;
    const bool complete = produce(write);
    if (!ready())
        return *failure;
    if (!complete)
        return OutputError::export_failed;
    if (bytes.empty())
        return OutputError::empty_output;
    return OutputResult{std::move(bytes)};
}

} // namespace prism3d::slic3r
