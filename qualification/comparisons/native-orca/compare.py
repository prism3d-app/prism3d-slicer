"""Strict #22 generic box diagnostic, not printer qualification.

Inputs are reference.py's AMD64 capture and browser.mjs's raw smoke JSON.
The caller must have verified the browser runtime and passed evidence.py smoke
on those same bytes. This is not a capture authenticity or runtime verifier.
"""

import hashlib
import io
import json
import re
import sys
import tarfile
from dataclasses import replace
from decimal import Decimal
from importlib import import_module
from itertools import islice, zip_longest
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.ci.compare_orca_u1 import Plan, first_command, movement, read_commands
from tools.ci.compare_orca_u1_candidate.evidence import normalized

ref = import_module("qualification.comparisons.native-orca.reference")
catalog = import_module("engines.orca-adapter.catalog")

SCOPE = "orca-generic-box-backend-diagnostic"
MODEL = "Generic Marlin Printer"
NAMES = tuple(Path(chain[-1]).stem for chain in ref.CHAINS)
CAPS = {
    "settings.json": 512 << 10,
    "result.json": 64 << 10,
    "plate_1.gcode": 2 << 20,
    "cli.log": 2 << 20,
    "loader.txt": 64 << 10,
    "effective-config.gcode-comments": 2 << 20,
    "evidence.json": 2 << 20,
}
BROWSER_CAP = 8 << 20
SAMPLE = 12
SETTING = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*")
SHA = re.compile(r"[a-f0-9]{64}")
NUMBER = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?")
STEP = Decimal("0.2")
# From qualification/resources/fixtures.mjs; used only to check actual placed
# outer-wall centerlines, not as a tolerance or an assumed U1 perimeter inset.
BOX_XY = ((33, 43), (27, 35))
LAYER_Z = [i * STEP for i in range(1, 16)]  # stock Marlin 0.2 / 0.2, box height 3


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def packed_json(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()


def digest(value):
    require(isinstance(value, str) and SHA.fullmatch(value), "invalid SHA-256")
    return value


def clipped(text):
    return text[:96] + ("..." if len(text) > 96 else "")


def json_object(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate JSON key")
        return obj

    def disallow(_value):
        raise ValueError("nonfinite JSON number")

    data = json.loads(raw, object_pairs_hook=unique, parse_constant=disallow)
    require(isinstance(data, dict), "expected JSON object")
    return data


def archive_files(raw):
    files = {}
    # Read the producer's plain tar, never extract to disk or follow links.
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        for member in archive:
            name = member.name
            require(name in CAPS and name not in files and member.type == tarfile.REGTYPE
                    and 0 <= member.size <= CAPS[name], "unexpected native tar member")
            data = archive.extractfile(member).read()
            require(len(data) == member.size and (data or name == "cli.log"),
                    "truncated or empty native tar member")
            files[name] = data
    require(files.keys() == CAPS.keys(), "incomplete native tar")
    return files


def native_identity(evidence):
    identity = ref.inputs("amd64")
    identity["profileChains"] = [list(chain) for chain in ref.CHAINS]
    for key, value in identity.items():
        require(evidence[key] == value, f"wrong native {key}")
    require(evidence["status"] == "captured-not-compared", "wrong native capture status")
    argv = evidence["argv"]
    data = Path(argv[2])
    require(data.name == "data" and argv == ref.command(ref.APP, ref.BOX, data, data.parent / "out"),
            "wrong native argv")
    presets = evidence["presetInputsSha256"]
    require(presets.keys() == set(ref.PRESET_INPUTS), "wrong native preset chain inputs")
    presets = {key: digest(value) for key, value in presets.items()}
    profile_pins = [
        {"id": name, "sha256": sha(catalog.encode([(path, presets[path]) for path in chain]))}
        for name, chain in zip(NAMES, ref.CHAINS, strict=True)
    ]
    return {**identity, "presetInputsSha256": presets}, profile_pins


def native_warnings(warnings):
    # OrcaSlicer.cpp logs this fixed identity banner at warning severity. It
    # isn't a slicing warning. Do not exempt other messages at that severity.
    banner = f"[warning] cli mode, Current OrcaSlicer Version {ref.RELEASE[1:]}"
    diagnostic = [line for line in warnings["diagnosticLines"] if line != banner]
    report = {
        "structuredCount": len(warnings["structuredWarnings"]),
        "classes": [clipped(row["class"]) for row in warnings["structuredWarnings"][:SAMPLE]],
        "plateWarning": bool(warnings["plateWarning"]),
        "cliBannerCount": len(warnings["diagnosticLines"]) - len(diagnostic),
        "otherLogLines": len(diagnostic),
        "sha256": sha(packed_json(warnings)),
    }
    return report, bool(report["structuredCount"] or report["plateWarning"] or diagnostic)


def native_capture(raw):
    files = archive_files(raw)
    evidence = json_object(files["evidence.json"])
    identity, profile_pins = native_identity(evidence)
    gcode, settings, receipt = (files[key] for key in ("plate_1.gcode", "settings.json", "result.json"))
    json_object(receipt)
    effective, warnings = ref.observe(settings, receipt, gcode, files["cli.log"])
    require(effective == files["effective-config.gcode-comments"], "wrong native config copy")
    require(all(evidence[key] == value for key, value in warnings.items()),
            "inconsistent native warning evidence")
    report, blocked = native_warnings(warnings)
    return gcode, settings, profile_pins, {
        **identity, "captureSha256": sha(raw), "warnings": report,
    }, blocked


def browser_selection(recipe, profile_pins, catalog_pin):
    selected = recipe["selection"]
    require(selected["protocol"] == 1 and selected["format"] == "gcode"
            and selected["distribution"] == {
                "id": "orca", "repository": "https://github.com/OrcaSlicer/OrcaSlicer",
                "release": ref.RELEASE[1:], "commit": ref.COMMIT,
            }, "wrong browser distribution or format")
    require(selected["build"]["runtime"] == "wasm32-serial", "wrong browser runtime")
    require(selected["target"] == {"printer": MODEL, "nozzleMicrons": 400}, "wrong browser target")
    machine, process, filament = profile_pins
    profiles = selected["profiles"]
    for key, expected in {
        "distributionId": "orca", "catalogSha256": catalog_pin,
        "machine": machine, "process": process, "filaments": [filament],
    }.items():
        require(profiles[key] == expected, f"wrong browser {key} profile ID or chain digest")
    # Recipe settings are the SDK projection, not the full Orca config. The
    # latter comes separately from evidence.settings and the emitted block.
    overrides = {"distributionId": "orca", "machine": {}, "process": {}, "filaments": [{}], "local": {}}
    settings = {"machine": {"curr_bed_type": ref.BED}, "process": {"layer_height": 0.2},
                "filaments": [{}], "local": {}}
    require(recipe["settingsSha256"] == sha(packed_json(settings))
            and recipe["overridesSha256"] == sha(packed_json(overrides)),
            "wrong browser recipe settings or overrides")
    return {**{key: profiles[key] for key in ("machine", "process", "filaments")},
            "catalogVersion": clipped(profiles["catalogVersion"])}


def warning_events(row):
    return [event for event in row["events"] if event["op"] == "warning"]


def checked_output(row):
    gcode = row["gcode"].encode()
    require(row["result"]["output"] == {"sha256": sha(gcode), "bytes": len(gcode)},
            "wrong browser artifact identity")
    return gcode


def installed_control(first, installed, pins):
    # Full resolved settings are diagnostic-only. Use them only when the
    # installed adapter produces the same actual export and recipe inputs.
    recipe = first["result"]["recipe"]
    build = recipe["selection"]["build"]
    other_recipe = installed["result"]["recipe"]
    other_build = other_recipe["selection"]["build"]
    adapter = digest(other_build["adapterSha256"])
    require(adapter != build["adapterSha256"], "expected installed browser adapter")
    manifest = sha(packed_json({**pins, "worker": adapter}))
    require(other_build == {**build, "adapterSha256": adapter, "manifestSha256": manifest},
            "installed browser build changed")
    require(other_recipe == {
        **recipe, "selection": {**recipe["selection"], "build": other_build},
    }, "installed browser recipe inputs changed")
    gcode = checked_output(installed)
    require(normalized(gcode.decode()) == normalized(first["gcode"]), "installed browser toolpath changed")
    require(installed["estimates"] == first["estimates"] and warning_events(installed) == warning_events(first),
            "installed browser estimates or warnings changed")
    return gcode, adapter


def browser_capture(raw, profile_pins):
    capture = json_object(raw)
    require(capture["suite"] == "smoke" and capture["platform"] in ("linux/amd64", "linux/arm64"),
            "expected raw browser smoke capture")
    row = capture["first"]
    require(row["placed"] == [ref.BOX_SHA], "wrong browser placed box")
    pins = {key: digest(capture["pins"][key]) for key in ("wasm", "catalog", "worker")}
    recipe = row["result"]["recipe"]
    profiles = browser_selection(recipe, profile_pins, pins["catalog"])
    gcode, resolved = checked_output(row), row["evidence"]["settings"].encode()
    installed = {}
    if "installed" in capture:
        gcode, adapter = installed_control(row, capture["installed"], pins)
        installed = {"installedAdapterSha256": adapter}
    warnings = warning_events(row)
    estimates = row["estimates"]
    return gcode, resolved, {
        "platform": capture["platform"], "chromium": clipped(capture["chromium"]),
        "pins": pins, "clientSha256": digest(capture["clientSha256"]), "captureSha256": sha(raw),
        "profiles": profiles, **installed,
        "recipe": {key: digest(recipe[key]) for key in ("plateSha256", "settingsSha256", "overridesSha256")},
        "sdkEstimates": {key: numeric(str(estimates[key])) for key in ("grams", "seconds")},
        "warnings": {"count": len(warnings), "codes": [clipped(w["code"]) for w in warnings[:SAMPLE]],
                     "sha256": sha(packed_json(warnings))},
    }, bool(warnings)


def setting_scope_problems(settings, emitted):
    expected = {
        "printer_model": MODEL, "printer_settings_id": NAMES[0], "print_settings_id": NAMES[1],
        "curr_bed_type": ref.BED,
        "gcode_flavor": "marlin", "layer_height": "0.2", "initial_layer_print_height": "0.2",
    }
    want_resolved = {**expected, "filament_settings_id": [NAMES[2]], "nozzle_diameter": ["0.4"]}
    # Orca ConfigOptionStrings::serialize quotes entries with spaces.
    want_emitted = {**expected, "filament_settings_id": f'"{NAMES[2]}"', "nozzle_diameter": "0.4"}
    return ([f"unexpected resolved {k}" for k, value in want_resolved.items() if settings.get(k) != value] +
            [f"unexpected emitted {k}" for k, value in want_emitted.items() if emitted.get(k) != [value]])


def numeric(text):
    require(len(text) <= 32 and NUMBER.fullmatch(text), "invalid decimal observation")
    return text


def emitted_settings(lines):
    emitted = {}
    for line in lines:
        prefix, sep, value = line.partition(" = ")
        key = prefix.removeprefix("; ")
        require(prefix != key and sep and SETTING.fullmatch(key), "invalid emitted setting record")
        # E.g. Orca 2.5.5 writes both plate-specific and full wipe-tower
        # coordinates. Keep every value in order, not last-write-wins.
        emitted.setdefault(key, []).append(value)
    return emitted


def layer_heights(executable):
    heights = []
    for i, line in enumerate(executable):
        if line == ";LAYER_CHANGE":
            require(i + 1 < len(executable) and executable[i+1].startswith(";Z:"),
                    "missing Z tag at layer boundary")
            heights.append(Decimal(numeric(executable[i+1][3:])))
    require(sum(line.startswith(";Z:") for line in executable) == len(heights),
            "unexpected Z tag outside layer boundary")
    return heights


def footer_stats(lines, layers):
    footer = {}
    for key in ("total layers count", "filament used [mm]", "total filament used [g]",
                "estimated printing time (normal mode)", "estimated first layer printing time (normal mode)"):
        prefix = f"; {key} = "
        values = [line[len(prefix):] for line in lines if line.startswith(prefix)]
        if len(values) == 1:
            footer[key] = clipped(values[0])
    require(footer.get("total layers count") == str(layers), "inconsistent G-code layer count")
    return footer


def inspect(gcode, settings_raw):
    effective = ref.effective_configuration(gcode)
    text = gcode.decode()
    require("\r" not in text and "\x00" not in text, "unexpected G-code control character")
    lines = normalized(text)
    a, b, c, d = (lines.index(f"; {k}") for k in (
        "EXECUTABLE_BLOCK_START", "EXECUTABLE_BLOCK_END", "CONFIG_BLOCK_START", "CONFIG_BLOCK_END"))
    outer = lines[:a] + lines[b+1:c] + lines[d+1:]
    require(all(not line.strip() or line.lstrip().startswith(";") for line in outer),
            "unexpected command outside executable block")
    emitted = emitted_settings(lines[c+1:d])
    settings = json_object(settings_raw)
    plan = Plan([], [], [], sha(effective))
    executable = lines[a+1:b]
    read_commands(plan, executable)
    footer = footer_stats(lines[d+1:], len(plan.layers))
    heights = layer_heights(executable)
    moves = list(linear_moves(plan))
    metrics, problems = motion_metrics(moves, heights)
    return {
        "lines": lines, "settings": settings, "emitted": emitted, "plan": plan, "moves": moves,
        "problems": setting_scope_problems(settings, emitted) + problems, "report": {
            "gcodeSha256": sha(gcode), "normalizedSha256": sha("\n".join(lines).encode()),
            "settingsSha256": sha(settings_raw), "emittedSettingsSha256": plan.effective,
            "commandCount": len(plan.commands), "footer": footer, **metrics,
        },
    }


def linear_moves(plan):
    """Walk the stock Marlin subset; do not silently drop unknown motion."""
    pos = (None, None, None)
    feed = Decimal(0)
    relative_e = False
    for cmd in plan.commands:
        op, *args = cmd.text.split()
        match op, args:
            case "M83", []:
                relative_e = True
            case "G28", []:
                pos = (None, None, None)
            case "G92", [word] if word.startswith("E"):
                numeric(word[1:])
            case ("G0" | "G1"), _:
                move = movement(cmd, feed)
                feed = move.feed
                end = tuple(previous if word is None else word for previous, word in zip(pos, move.xyz))
                require(not move.extrusion or relative_e, "extrusion without M83")
                # Keep the exact observed order and modal state, including retractions.
                yield cmd, (op, pos, end, move.extrusion, feed)
                pos = end
            case _:
                check_non_motion(op)


def check_non_motion(op):
    require(not op.startswith("G") or op in {"G4", "G21", "G90"}, "unsupported motion opcode")
    require(op not in {"M82", "M200"} and (not op.startswith("T") or op == "T0"),
            "unexpected extrusion mode or tool")


def is_deposition(entry):
    cmd, (_, start, end, extrusion, _) = entry
    return cmd.layer and extrusion > 0 and start[:2] != end[:2]


def at_box_placement(bounds):
    # Only a gross sanity check, not a predicted perimeter inset. The exact
    # motion is compared separately.
    return bool(bounds) and all(
        lo <= start < Decimal(lo + hi) / 2 < end <= hi
        for (lo, hi), (start, end) in zip(BOX_XY, bounds, strict=True)
    )


def motion_metrics(moves, layer_z):
    walls, deposited_layers = [], set()
    total_e, deposits, wrong_z = Decimal(0), 0, 0
    for cmd, (_, start, end, extrusion, _) in filter(is_deposition, moves):
        require(None not in start and None not in end, "unknown deposition endpoint")
        deposits += 1
        deposited_layers.add(cmd.layer)
        total_e += extrusion
        z = layer_z[cmd.layer-1]
        wrong_z += (start[2], end[2]) != (z, z)
        if cmd.role == "Outer wall":
            walls.extend((start[:2], end[:2]))
    bounds = [(min(axis), max(axis)) for axis in zip(*walls)]
    problems = []
    if layer_z != LAYER_Z or wrong_z or len(deposited_layers) != len(layer_z):
        problems.append("unexpected layer heights or missing/misplaced layer deposition")
    if not at_box_placement(bounds):
        problems.append("outer-wall deposition outside expected box placement")
    return {
        "outerWallXYmm": [[str(value) for value in limits] for limits in bounds],
        "layers": len(layer_z), "zMm": [str(z) for z in layer_z[:len(LAYER_Z)]],
        "linearMoves": len(moves), "depositMoves": deposits, "depositEMm": str(total_e),
    }, problems


def key_differences(a, b):
    absent = object()
    keys = sorted(k for k in a.keys() | b.keys() if a.get(k, absent) != b.get(k, absent))
    return {"count": len(keys), "keys": [clipped(k) for k in keys[:SAMPLE]]}


def line_difference(left, right):
    for i, (a, b) in enumerate(zip_longest(left, right), 1):
        if a != b:
            return {"line": i, "native": clipped(a) if a is not None else None,
                    "browser": clipped(b) if b is not None else None}
    return None


def move_location(entry):
    command, (_, start, end, extrusion, feed) = entry

    def point(pos):
        return [str(value) if value is not None else None for value in pos]

    return {
        "layer": command.layer, "role": clipped(command.role),
        "executableLine": command.line, "command": clipped(command.text),
        "fromMm": point(start), "toMm": point(end), "relativeEMm": str(extrusion), "feedMmMin": str(feed),
    }


def command_difference(native, browser):
    result = first_command(native, browser)
    if result is None:
        return None
    result["browser"] = result.pop("wasm")
    for side in ("native", "browser"):
        if row := result[side]:
            row.update(text=clipped(row["text"]), role=clipped(row["role"]), executableLine=row.pop("line"))
    return result


def move_key(entry):
    command, state = entry
    return command.layer, command.role, state


def at_move(moves, index):
    return move_location(moves[index]) if index < len(moves) else None


def move_difference(native, browser):
    for index, (a, b) in enumerate(zip_longest(native, browser)):
        if a is None or b is None or move_key(a) != move_key(b):
            return {"index": index, "native": at_move(native, index), "browser": at_move(browser, index)}
    return None


def departure(moves, index):
    # An extra travel waypoint shifts command indices. Report the following
    # deposits separately so a travel-only edit doesn't look like deposition.
    next_deposits = (move_location(entry) for entry in moves[index:] if is_deposition(entry))
    return {
        "preceding": at_move(moves, index - 1) if index else None,
        "following": at_move(moves, index + 1),
        "nextDeposits": list(islice(next_deposits, 2)),
    }


def by_deposition_layer(moves):
    layers = {}
    for entry in filter(is_deposition, moves):
        layers.setdefault(entry[0].layer, []).append(entry)
    return layers


def deposition_observations(native, browser):
    left, right = by_deposition_layer(native), by_deposition_layer(browser)
    changed = {}
    for layer in sorted(left.keys() | right.keys()):
        a, b = left.get(layer, []), right.get(layer, [])
        if diff := move_difference(a, b):
            delta_e = sum((move[1][3] for move in b), Decimal(0)) - sum((move[1][3] for move in a), Decimal(0))
            changed[layer] = {"layer": layer, "move": diff, "nativeCount": len(a),
                              "browserCount": len(b), "browserMinusNativeEMm": str(delta_e)}
    return {"changedLayers": list(changed)[:SAMPLE], "changedLayerCount": len(changed),
            "first": next(iter(changed.values()), None)}


def compare(native, browser):
    reasons = [f"{side}: {reason}" for side, export in (("native", native), ("browser", browser))
               for reason in export["problems"]]
    resolved = key_differences(native["settings"], browser["settings"])
    emitted = key_differences(native["emitted"], browser["emitted"])
    export_diff = line_difference(native["lines"], browser["lines"])
    command = command_difference(native["plan"], browser["plan"])
    move_diff = move_difference(native["moves"], browser["moves"])
    reasons.extend(reason for condition, reason in (
        (resolved["count"], "resolved settings differ"),
        (emitted["count"], "emitted settings differ"),
        (command, "executable commands differ"),
        (move_diff, "ordered linear move observations differ"),
        (export_diff, "G-code differs after timestamp normalization"),
    ) if condition)
    native_moves, browser_moves = native["moves"], browser["moves"]
    context = {"native": departure(native_moves, move_diff["index"]),
               "browser": departure(browser_moves, move_diff["index"])} if move_diff else None
    return reasons, {
        "resolvedSettings": resolved, "emittedSettings": emitted, "firstExportLine": export_diff,
        "firstCommand": command, "firstLinearMove": move_diff,
        "firstMoveContext": context, "orderedDeposition": deposition_observations(native_moves, browser_moves),
    }


def main(argv):
    report = {"scope": SCOPE, "status": "invalid", "policy": "exact; normalize generator timestamp only"}
    stage = "usage"
    try:
        require(len(argv) == 2, "expected native capture.tar and raw browser smoke capture.json")
        stage = "native capture"
        gcode, settings, profiles, native, native_warning = native_capture(
            ref.read_output(Path(argv[0]), sum(CAPS.values()) + (32 << 10)))
        stage = "native export"
        left = inspect(gcode, settings)
        stage = "browser capture"
        gcode, settings, browser, browser_warning = browser_capture(
            ref.read_output(Path(argv[1]), BROWSER_CAP), profiles)
        stage = "browser export"
        right = inspect(gcode, settings)
        reasons, differences = compare(left, right)
        if native_warning or browser_warning:
            # The CLI and SDK do not expose identical warning channels. Even a
            # clean CLI receipt cannot explain away a browser processor warning.
            reasons.append("unreconciled warnings or native diagnostics")
        report.update(status="different" if reasons else "match", reasons=reasons, differences=differences,
                      native={**native, **left["report"]}, browser={**browser, **right["report"]})
    except (OSError, tarfile.TarError, UnicodeError, json.JSONDecodeError, KeyError, TypeError,
            AttributeError, IndexError, RecursionError):
        report.update(stage=stage, reason="unreadable or malformed capture")
    except ValueError as error:
        report.update(stage=stage, reason=clipped(str(error)))
    print(json.dumps(report, allow_nan=False))
    return 0 if report["status"] == "match" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
