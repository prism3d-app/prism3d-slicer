#ifdef PRUSA_PLANNER
#include "plan.hpp"
#else
#include "infill.hpp"
#include "codec.hpp"
#endif

namespace {
using namespace prism3d;
constexpr size_t capacity = 128 * 1024;
enum class Operation : unsigned { slice, conformance, encode, decode, infill, infill_conformance, plan, plan_conformance };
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

template<class Binding>
int geometry(size_t size, size_t limit, bool conformance)
{
    if (size % sizeof(float))
        return -1;
    const slic3r::Geometry mesh{buffer, size / sizeof(float), {1,0,0,33, 0,1,0,27, 0,0,1,0}};
    const prusa::Mesh input{{prusa::Mesh::Part{mesh}}};
    slic3r::testing::Host host;
    auto answer = slic3r::run<Binding>(input, limit, host);
    if (conformance) {
        const auto &expected = std::get<std::string>(answer);
        slic3r::testing::conformance<Binding>(input, prusa::Mesh{}, expected.size(),
            [] { return Binding::active == 0; },
            [&](const std::string &retry) { return retry == expected; });
    }
    return finish(std::move(answer));
}

int dispatch(Operation op, size_t size, size_t limit)
{
#ifdef PRUSA_PLANNER
#ifdef PRUSA_SURFACE_TRACE
    using Planner = prusa::SurfacePlan;
#else
    using Planner = prusa::Plan;
#endif
    if (op == Operation::plan || op == Operation::plan_conformance)
        return geometry<Planner>(size, limit, op == Operation::plan_conformance);
#else
    if (op == Operation::slice || op == Operation::conformance)
        return geometry<prusa::Contours>(size, limit, op == Operation::conformance);
    if (op == Operation::infill || op == Operation::infill_conformance)
        return geometry<prusa::Infill>(size, limit, op == Operation::infill_conformance);
    if (op == Operation::encode || op == Operation::decode)
        return finish(prusa::convert(reinterpret_cast<char *>(buffer), size, op == Operation::encode, limit));
#endif
    return -1;
}
} // namespace

extern "C" {
float *input() { return buffer; }
const char *output() { return result.empty() ? nullptr : result.data(); }

// Test entry, one invocation per disposable worker. Failure never
// exposes a prefix, even after a successful call on the same module.
int exercise(Operation op, size_t size, size_t limit)
{
    result.clear();
    if (!size || size > capacity || limit > capacity)
        return -1;
    try {
        return dispatch(op, size, limit);
    } catch (...) {
        return -1;
    }
}
}
