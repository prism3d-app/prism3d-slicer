#pragma once

#include "bounded_output.hpp"

#include <array>
#include <cmath>

namespace prism3d::slic3r {

enum class BindingError { unsupported, setup, model, slice };
using Result = std::variant<std::string, BindingError, OutputError>;

// A borrowed view into one checked protocol-1 mesh and its placement.
// The binding's Part can carry additional metadata (IDs, roles, paint, ...).
struct Geometry {
    const float *xyz;
    std::size_t floats;
    std::array<double, 12> transform;

    bool complete_triangles() const { return xyz && floats && floats % 9 == 0; }
};

using Point = std::array<double, 3>;

struct Millimetres {
    Point operator()(Point point) const { return point; }
};

inline Point place(const float *vertex, const std::array<double, 12> &matrix)
{
    Point result{};
    for (std::size_t i = 0; i < 3; ++i) {
        const auto *row = matrix.data() + 4 * i;
        result[i] = row[0] * vertex[0] + row[1] * vertex[1] + row[2] * vertex[2] + row[3];
    }
    return result;
}

namespace detail {

// Keep the first interruption even if an upstream callback ignores it.
template<class Host>
class Job {
    Host &host;
    std::optional<OutputError> stopped;

public:
    explicit Job(Host &host) : host(host) {}

    std::optional<OutputError> check()
    {
        if (!stopped)
            stopped = host.check();
        return stopped;
    }

    std::optional<OutputError> progress(unsigned percent)
    {
        if (!check())
            host.progress(percent);
        return check();
    }
};

template<class Coordinates, class Binding>
bool add_triangle(Binding &binding, const float *xyz, const std::array<double, 12> &matrix)
{
    std::array<Point, 3> triangle;
    for (std::size_t j = 0; j < 3; ++j) {
        triangle[j] = place(xyz + 3 * j, matrix);
        for (auto value : triangle[j])
            if (!std::isfinite(value))
                return false;
    }
    const Coordinates convert{};
    return binding.triangle(convert(triangle[0]), convert(triangle[1]), convert(triangle[2]));
}

template<class Coordinates, class Binding, class Part, class Check>
bool add(Binding &binding, const Part &part, Check check)
{
    const Geometry &mesh = part.geometry;
    if (check() || !mesh.complete_triangles() || !binding.begin_part(part))
        return false;
    for (std::size_t i = 0; i < mesh.floats; i += 9) {
        if (check() || !add_triangle<Coordinates>(binding, mesh.xyz + i, mesh.transform))
            return false;
    }
    return true;
}

template<class Binding, class Host>
Result process(Binding &binding, std::size_t limit, Job<Host> &job)
{
    const auto check = [&] { return job.check(); };
    if (auto error = job.progress(30))
        return *error;
    if (!binding.slice(check))
        return BindingError::slice;
    if (auto error = job.progress(85))
        return *error;
    auto output = export_bounded(limit, check, [&](auto write) { return binding.export_to(write); });
    if (auto error = std::get_if<OutputError>(&output))
        return *error;
    return std::get<std::string>(std::move(output));
}

template<class Binding, class Coordinates, class Input, class Host>
Result execute(const Input &input, std::size_t limit, Job<Host> &job)
{
    if (auto error = job.progress(5))
        return *error;
    if (input.parts.empty() || !Binding::supports(input))
        return BindingError::unsupported;
    if (auto error = job.progress(10))
        return *error;
    Binding binding;
    if (!binding.setup(input))
        return BindingError::setup;
    for (const auto &part : input.parts) {
        if (!add<Coordinates>(binding, part, [&] { return job.check(); }))
            return BindingError::model;
    }
    return process(binding, limit, job);
}

} // namespace detail

// Binding owns all native resources by RAII. No binding or writer survives
// execute(), including on an exception. Check again *after* destruction.
template<class Binding, class Coordinates = Millimetres, class Input, class Host>
[[nodiscard]] Result run(const Input &input, std::size_t limit, Host &host)
{
    detail::Job<Host> job(host);
    auto result = detail::execute<Binding, Coordinates>(input, limit, job);
    if (auto error = job.check())
        return *error;
    if (std::holds_alternative<std::string>(result)) {
        if (auto error = job.progress(100))
            return *error;
    }
    return result;
}

} // namespace prism3d::slic3r
