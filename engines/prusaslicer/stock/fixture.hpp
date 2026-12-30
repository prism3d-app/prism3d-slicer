#pragma once

#include "selection.hpp"

namespace prism3d::prusa::stock_plan {

// The same box at two placements. Only the second crosses MINI's right edge.
inline constexpr unsigned width = 10, depth = 8, height = 3;
inline constexpr unsigned y = 27;
inline constexpr size_t limit = 128 * 1024;
inline constexpr unsigned selections = stock.size() * 2;

struct Request {
    unsigned code;
    bool valid() const { return code < 2 * selections; }
    bool edge() const { return code >= selections; }
    unsigned selection() const { return code % selections; }
    unsigned x() const { return edge() ? 175 : 33; }
    Format format() const { return selection() % 2 ? Format::bgcode : Format::gcode; }
    const Presets &presets() const { return stock.at(selection() / 2); }
};

} // namespace prism3d::prusa::stock_plan
