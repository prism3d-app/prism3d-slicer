#pragma once

#include "adapter.hpp"

#include <stdexcept>
#include <vector>

namespace prism3d::slic3r::testing {

inline void require(bool valid, const char *message)
{
    if (!valid)
        throw std::runtime_error(message);
}

struct Host {
    std::vector<unsigned> events;
    unsigned cancel_at = 0;
    std::optional<OutputError> failure;

    void progress(unsigned percent)
    {
        events.push_back(percent);
        if (percent == cancel_at)
            failure = OutputError::cancelled;
    }
    std::optional<OutputError> check() { return std::exchange(failure, std::nullopt); }
};

// Supply a deterministic control, a native refusal, the exact control
// length and independent checks for output semantics and resource release.
template<class Binding, class Coordinates = Millimetres, class Input, class Clean, class Verify>
void conformance(const Input &control, const Input &unsupported, std::size_t length, Clean clean, Verify verify)
{
    require(length > 0, "empty control");
    Host host;
    const auto attempt = [&](const Input &plate, std::size_t limit) {
        auto answer = run<Binding, Coordinates>(plate, limit, host);
        require(clean(), "leaked invocation");
        return answer;
    };
    require(std::get<BindingError>(attempt(unsupported, length)) == BindingError::unsupported, "unsupported");
    host.failure = OutputError::access_denied;
    require(std::get<OutputError>(attempt(control, length)) == OutputError::access_denied, "lost permission");
    for (unsigned stage : {5, 10, 30, 85, 100}) {
        host.cancel_at = stage;
        require(std::get<OutputError>(attempt(control, length)) == OutputError::cancelled, "late completion");
    }
    host.cancel_at = 0;
    for (auto limit : {std::size_t{0}, length / 2, length - 1})
        require(std::get<OutputError>(attempt(control, limit)) == OutputError::limit_exceeded, "output cap");
    host.events.clear();
    const auto bytes = std::get<std::string>(attempt(control, length));
    require(host.events == std::vector<unsigned>({5, 10, 30, 85, 100}), "progress");
    require(bytes.size() == length && verify(bytes), "wrong control output");
}

} // namespace prism3d::slic3r::testing
