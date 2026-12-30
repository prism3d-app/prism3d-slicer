// Adapted from Arm optimized-routines math/sincosf.h and sincosf_data.c
// at 3752b981a6f3b89b5468476a87568a29fd9e0822. MIT license:
// Copyright (c) 2018-2024, Arm Limited.
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.
#pragma once

#include <cmath>
#include <utility>

namespace tower {
// Only for rounding_polygon's wrapped arc angles. Preserve binary32 results
// before multiplying by the double radius and rounding to the integer grid.
inline std::pair<float, float> arc_direction(float angle)
{
    constexpr double quarter_turn = 0x1.921fb54442d18p0;
    const double quadrant = std::round(angle / quarter_turn);
    const double x = angle - quadrant * quarter_turn;
    const double x2 = x * x;
    const double x3 = x * x2;
    const double x4 = x2 * x2;
    const float s = (x - x3 * 0x1.555545995a603p-3)
        + x3 * x2 * (0x1.1107605230bc4p-7 - x2 * 0x1.994eb3774cf24p-13);
    const float c = (1. - x2 * 0x1.ffffffd0c621cp-2 + x4 * 0x1.55553e1068f19p-5)
        + x4 * x2 * (-0x1.6c087e89a359dp-10 + x2 * 0x1.99343027bf8c3p-16);

    if (quadrant == 1) return {-s, c};
    if (quadrant == 2) return {-c, -s};
    if (quadrant == 3) return {s, -c};
    return {c, s};
}
}
