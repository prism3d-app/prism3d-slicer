"""Small counterfactuals using the verified H3C sources, not the release ELF."""

import json
import math
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def section(text, start, stop):
    first = text.index(start)
    return text[first : text.index(stop, first)]


def fixture(vendor):
    profiles = vendor / "resources/profiles/BBL"
    machine = profiles / "machine/Bambu Lab H3C 0.4 nozzle"
    change = Path(f"{machine} template change_filament_gcode.json")
    macro = json.loads(change.read_bytes())["change_filament_gcode"]
    moves = [s for s in macro.splitlines() if s.startswith("G387 ")]
    if moves != ["G387 Y295 J1 F60000", "G387 Y265 J1 F18000"]:
        raise ValueError("Review H3C toolchange moves")
    basic = profiles / "filament/Bambu PLA Basic @BBL H3C.json"
    rack = json.loads(Path(f"{machine}.json").read_bytes())
    if rack["hotend_cooling_rate_on_rack"] != ["0.8"] * 3:
        raise ValueError("Review H3C rack rate")
    if json.loads(basic.read_bytes())["nozzle_temperature"] != ["220", "230"]:
        raise ValueError("Review H3C Basic temperatures")
    return json.dumps("\n".join(moves) + "\n")


def planner(vendor):
    # Compile the original route function, not append_tcr's uninitialized
    # read or the factory's patched call site. Supply the geometry definitions
    # it needs without linking a second slicer.
    src = vendor / "src/libslic3r"
    gcode = (src / "GCode.cpp").read_text()
    box = (src / "BoundingBox.cpp").read_text()
    offset = section(
        box,
        "template <class PointClass> void\nBoundingBoxBase<PointClass>::offset",
        "template void BoundingBoxBase<Vec2d>::offset",
    )
    route = section(
        gcode,
        "Polyline WipeTowerIntegration::generate_path_to_wipe_tower",
        "std::string WipeTowerIntegration::append_tcr",
    )
    return f"""
#include <libslic3r/BoundingBox.hpp>
#include <libslic3r/clipper.hpp>
namespace Slic3r {{
{offset}
{section(box, "void BoundingBox::polygon", "BoundingBox BoundingBox::rotated")}
{section((src / "Polygon.cpp").read_text(), "Lines Polygon::lines()", "Polyline Polygon::split_at_vertex")}
{section((src / "Polyline.cpp").read_text(), "Lines Polyline::lines()", "void Polyline::reverse")}
namespace ClipperLib {{
{section((src.parent / "clipper/clipper.cpp").read_text(), "int PointInPolygon(", "int PointInPolygon (")}
}}
struct WipeTowerIntegration {{
    Polyline generate_path_to_wipe_tower(const Point&, const Point&,
                                       const BoundingBox&, const BoundingBox&) const;
}};
{route}
}}
"""


def start_x_interval(destination_y, printed_y):
    """Invert the right-edge crossing, holding the reconstructed box fixed."""
    left, right = 9.939, 42.020
    # At fixed destination Y, the entry Y decreases as the start X grows.
    # Stay strictly inside the printed 0.001 mm bin to avoid rounding ties.
    rise = printed_y - destination_y
    if not 0.0005 < rise < 265 - destination_y - 0.0005:
        raise ValueError("Not an interior crossing")
    area = (right - left) * (265 - destination_y)
    return left + area / (rise + 0.0005), left + area / (rise - 0.0005)


def shared_control(crossings):
    intervals = [start_x_interval(*pair) for pair in crossings]
    lower = max(lo for lo, _ in intervals)
    upper = min(hi for _, hi in intervals)
    # Select a simple witness, not an estimate of the release process's X.
    x = math.floor(lower) + 1
    if x >= upper or x + 1 < upper:
        raise ValueError("Expected one shared whole-mm control")
    return lower, upper, x


def program(vendor, shared_x):
    folder = vendor / "src/libslic3r/GCode"
    cpp = (folder / "GCodeProcessor.cpp").read_text()
    hpp = (folder / "GCodeProcessor.hpp").read_text()
    registration = section(
        cpp, "void GCodeProcessor::register_commands()", "auto to_lowercase"
    )
    commands = re.findall(r'\{"(\w+)", \[this\]', registration)
    if len(commands) != registration.count("[this]"):
        raise ValueError("Incomplete command registration")
    if not re.search(r'early_quit_commands = \{\s*"T"\s*\};', registration):
        raise ValueError("Review prefix handling")
    # Use the actual command trie with no-op handlers. Test dispatch, not
    # handler effects. Keep these experiments out of the pinned factory.
    return f"""
#include <cassert>
#include <cmath>
#include <functional>
#include <memory>
#include <string_view>
#include <unordered_map>
#include <fast_float/fast_float.h>
{planner(vendor)}
using Slic3r::Vec3i;
using Slic3r::Vec3f;
struct GCodeReader {{ struct GCodeLine {{}}; }};
{section(hpp, "class CommandProcessor {", "class GCodeProcessor")}
{section(cpp, "CommandProcessor::CommandProcessor()", "void GCodeProcessor::CachedPosition::reset")}
struct GCodeProcessor {{
    static bool get_last_position_from_gcode(const std::string&, Vec3f&);
}};
{section(cpp, "bool GCodeProcessor::get_last_position_from_gcode", "void GCodeProcessor::process_tags")}

Vec3f position(float x) {{
    Vec3f pos(x, 135.548f, 3.2f);
    assert(GCodeProcessor::get_last_position_from_gcode({fixture(vendor)}, pos));
    assert(pos.x() == x && pos.y() == 265.f && pos.z() == 3.2f);
    return pos;
}}

// Reconstruct the rectangle from the logged corners after 2 mm expansion.
// Use one containing bed and the same endpoints for both runs.
std::string approach(float x, double end_x, double end_y) {{
    using namespace Slic3r;
    auto pos = position(x);
    BoundingBox tower(scaled(Vec2d(11.939, 216.966)), scaled(Vec2d(40.020, 242.454)));
    BoundingBox bed(Point(0, 0), scaled(Vec2d(320, 320)));
    auto path = WipeTowerIntegration().generate_path_to_wipe_tower(
        scaled(Vec2d(pos.x(), pos.y())), scaled(Vec2d(end_x, end_y)), tower, bed);
    std::ostringstream out;
    out << std::fixed << std::setprecision(3);
    for (const auto& point : path.points)
        out << " " << unscale(point).x() << "," << unscale(point).y();
    return out.str();
}}

int cooldown(float real_cooling_time) {{
    float curr_temp = 220.f, cooling_thres = 0.f, ext_cooling_rate_when_free = 0.8f;
    {section(cpp, "int real_delta_temp = real_cooling_time", "add_M104_lines(")}
    return cooling_temp;
}}
int main() {{
    CommandProcessor trie;
    for (std::string cmd : {{{",".join(map(json.dumps, commands))}}})
        trie.register_command(cmd, [](const auto&) {{}}, cmd == "T");
    assert(trie.process_comand("G3", {{}}) && trie.process_comand("T1", {{}}));
    assert(!trie.process_comand("G387", {{}}));
    for (float x : {{0.f, 130.6f, 149.f}}) position(x);
    // Changes 2 and 6 have the same destination and route in each log.
    // Job 163101422401 (rejected): zero X.
    assert(approach(0, 17.58, 222.91) == " 9.939,222.910 17.580,222.910");
    assert(approach(0, 34.38, 236.11) == " 29.884,244.454 42.020,244.454 42.020,236.110 34.380,236.110");
    assert(approach(0, 34.38, 222.91) == " 20.512,244.454 42.020,244.454 42.020,222.910 34.380,222.910");
    assert(approach(0, 17.58, 236.11) == " 9.939,236.110 17.580,236.110");
    // Job 163056315560 (release): synthetic box centers, not measured X.
    assert(approach(128, 17.58, 222.91) == " 42.020,234.347 42.020,214.966 9.939,214.966 9.939,222.910 17.580,222.910");
    assert(approach(146, 34.38, 236.11) == " 42.020,236.110 34.380,236.110");
    assert(approach(128, 34.38, 222.91) == " 42.020,222.910 34.380,222.910");
    assert(approach(146, 17.58, 236.11) == " 42.020,242.922 42.020,244.454 9.939,244.454 9.939,236.110 17.580,236.110");
    // Job 163264119930, sample 1: one off-bed control for every change.
    constexpr float shared_x = {shared_x};
    assert(approach(shared_x, 17.58, 222.91) == " 42.020,223.734 42.020,214.966 9.939,214.966 9.939,222.910 17.580,222.910");
    assert(approach(shared_x, 34.38, 236.11) == " 42.020,236.110 34.380,236.110");
    assert(approach(shared_x, 34.38, 222.91) == " 42.020,222.910 34.380,222.910");
    assert(approach(shared_x, 17.58, 236.11) == " 42.020,236.676 42.020,244.454 9.939,244.454 9.939,236.110 17.580,236.110");
    for (float t : {{57.5f, 58.75f, 60.f}}) {{
        int expected = t == 57.5f ? 174 : t == 58.75f ? 173 : 172;
        assert(cooldown(std::nextafter(t, 0.f)) == expected + 1);
        assert(cooldown(t) == expected);
    }}
}}
"""


def run(vendor):
    lower, upper, x = shared_control([(222.910, 223.734), (236.110, 236.676)])
    with TemporaryDirectory() as scratch:
        binary = Path(scratch) / "transition"
        subprocess.run(
            [
                os.environ["CXX"],
                "-std=c++17",
                "-ffp-contract=off",
                "-Ibuild",
                f"-I{vendor}/src",
                f"-I{vendor}/src/eigen",
                "-x",
                "c++",
                "-",
                "-o",
                binary,
            ],
            input=program(vendor, x).encode(),
            check=True,
        )
        subprocess.run([binary], check=True)
    print("H3C controls: G387 keeps X, sets Y265, no timing handler; 58.75s boundary")
    print("H3C route controls: X=0 matches 2/4/4/2/2; box centers match 5/2/2/5/5")
    print(
        f"H3C 25827328 route: ideal overlap ({lower:.6f}, {upper:.6f}) mm; "
        f"off-bed X={x} matches all waypoints, not a measured position"
    )


if __name__ == "__main__":
    run(Path("/vendor"))
