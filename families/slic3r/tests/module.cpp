// Private test bridge only. Real extensions choose their own Wasm layout.
#include "extensions.hpp"

namespace {
using namespace fixture;
float vertices[9];
std::array<double, 12> matrix;
std::string result;

extern "C" void report(unsigned) __attribute__((import_module("fixture"), import_name("progress")));

struct Host {
    void progress(unsigned percent) { report(percent); }
    std::optional<OutputError> check() { return std::nullopt; }
};

Result measure(const Input &input, unsigned limit, Host &host)
{
#if defined(INTEGER_GRID)
    return run<Integer, Microns>(input, limit, host);
#elif defined(BAD_GRID)
    return run<Integer, Broken>(input, limit, host);
#else
    return run<Default>(input, limit, host);
#endif
}
} // namespace

extern "C" {
float *mesh() { return vertices; }
double *placement() { return matrix.data(); }
const char *output() { return result.data(); }

int measure_bounds(int spacing, unsigned limit)
{
    result.clear();
    const Input input{{Part{{vertices, 9, matrix}}}, spacing};
    Host host;
    try {
        auto answer = measure(input, limit, host);
        if (active != 0)
            return -1;
        if (auto *bytes = std::get_if<std::string>(&answer)) {
            result = std::move(*bytes);
            return static_cast<int>(result.size());
        }
        const auto *error = std::get_if<OutputError>(&answer);
        return error && *error == OutputError::limit_exceeded ? -2 : -1;
    } catch (...) {
        return -1;
    }
}
}
