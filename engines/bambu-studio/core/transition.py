"""Small counterfactuals using the verified H3C sources, not the release ELF."""

import json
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


def program(vendor):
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
    # handler effects. The position reader separately needs only Eigen and
    # fast_float. Keep both experiments out of the pinned factory executable.
    return f"""
#include <cassert>
#include <cmath>
#include <functional>
#include <memory>
#include <string_view>
#include <unordered_map>
#include <Eigen/Core>
#include <fast_float/fast_float.h>
using Vec3i = Eigen::Vector3i;
using Vec3f = Eigen::Vector3f;
struct GCodeReader {{ struct GCodeLine {{}}; }};
{section(hpp, "class CommandProcessor {", "class GCodeProcessor")}
{section(cpp, "CommandProcessor::CommandProcessor()", "void GCodeProcessor::CachedPosition::reset")}
struct GCodeProcessor {{
    static bool get_last_position_from_gcode(const std::string&, Vec3f&);
}};
{section(cpp, "bool GCodeProcessor::get_last_position_from_gcode", "void GCodeProcessor::process_tags")}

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
    for (float x : {{0.f, 130.6f, 149.f}}) {{
        Vec3f pos(x, 135.548f, 3.2f);
        assert(GCodeProcessor::get_last_position_from_gcode({fixture(vendor)}, pos));
        assert(pos.x() == x && pos.y() == 265.f && pos.z() == 3.2f);
    }}
    for (float t : {{57.5f, 58.75f, 60.f}}) {{
        int expected = t == 57.5f ? 174 : t == 58.75f ? 173 : 172;
        assert(cooldown(std::nextafter(t, 0.f)) == expected + 1);
        assert(cooldown(t) == expected);
    }}
}}
"""


def run(vendor):
    with TemporaryDirectory() as scratch:
        binary = Path(scratch) / "transition"
        subprocess.run(
            [
                os.environ["CXX"],
                "-std=c++17",
                "-ffp-contract=off",
                f"-I{vendor}/src",
                f"-I{vendor}/src/eigen",
                "-x",
                "c++",
                "-",
                "-o",
                binary,
            ],
            input=program(vendor).encode(),
            check=True,
        )
        subprocess.run([binary], check=True)
    print("H3C controls: G387 keeps X, sets Y265, no timing handler; 58.75s boundary")


if __name__ == "__main__":
    run(Path("/vendor"))
