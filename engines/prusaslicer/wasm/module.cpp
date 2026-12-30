#include "mesh.hpp"
#include "codec.hpp"

namespace {
using namespace prism3d;
constexpr size_t capacity = 128 * 1024;
float buffer[capacity / sizeof(float)];
std::string result;

template<class Result>
int finish(Result answer)
{
    if (auto *bytes = std::get_if<std::string>(&answer)) {
        result = std::move(*bytes);
        return int(result.size());
    }
    auto *error = std::get_if<slic3r::OutputError>(&answer);
    return error && *error == slic3r::OutputError::limit_exceeded ? -2 : -1;
}

int contours(size_t size, size_t limit, bool conformance)
{
    if (size % sizeof(float))
        return -1;
    const prusa::Mesh input{{prusa::Mesh::Part{{buffer, size / sizeof(float), {1,0,0,33, 0,1,0,27, 0,0,1,0}}}}};
    slic3r::testing::Host host;
    auto answer = slic3r::run<prusa::Contours>(input, limit, host);
    if (conformance) {
        const auto &expected = std::get<std::string>(answer);
        slic3r::testing::conformance<prusa::Contours>(input, prusa::Mesh{}, expected.size(),
            [] { return prusa::Contours::active == 0; },
            [&](const std::string &retry) { return retry == expected; });
    }
    return finish(std::move(answer));
}
} // namespace

extern "C" {
float *input() { return buffer; }
const char *output() { return result.empty() ? nullptr : result.data(); }

// Test entry, one invocation per disposable worker. Failure never
// exposes a prefix, even after a successful call on the same module.
int exercise(unsigned op, size_t size, size_t limit)
{
    result.clear();
    if (!size || size > capacity || limit > capacity)
        return -1;
    try {
        if (op == 0 || op == 1)
            return contours(size, limit, op == 1);
        if (op == 2 || op == 3)
            return finish(prusa::convert(reinterpret_cast<char *>(buffer), size, op == 2, limit));
    } catch (...) {
        return -1;
    }
    return -1;
}
}
