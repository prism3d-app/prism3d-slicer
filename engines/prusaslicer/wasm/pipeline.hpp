#pragma once

// Only the ordered oneAPI filters used by GCode.cpp. Pull a single
// token through the entire chain before requesting the next. An empty
// token can flush a stateful filter; only flow_control::stop ends input.
#include <functional>
#include <stdexcept>
#include <type_traits>
#include <utility>

namespace tbb {
enum class filter_mode { serial_in_order };

struct flow_control {
    bool stopped = false;
    void stop() { stopped = true; }
};

template<class In, class Out> struct filter {
    using Argument = std::conditional_t<std::is_void_v<In>, flow_control &, In>;
    std::function<Out(Argument)> apply;
};

template<class In, class Out, class Body>
filter<In, Out> make_filter(filter_mode, Body body)
{
    return {std::move(body)};
}

template<class In, class T, class Out>
filter<In, Out> operator&(filter<In, T> left, filter<T, Out> right)
{
    return {[left = std::move(left), right = std::move(right)](typename filter<In, T>::Argument input) {
        T value = left.apply(std::forward<typename filter<In, T>::Argument>(input));
        if constexpr (std::is_void_v<In>)
            if (input.stopped)
                return Out();
        return right.apply(std::move(value));
    }};
}

inline void parallel_pipeline(size_t max_tokens, const filter<void, void> &pipeline)
{
    if (!max_tokens)
        throw std::invalid_argument("zero tokens");
    flow_control control;
    while (!control.stopped)
        pipeline.apply(control);
}
} // namespace tbb
