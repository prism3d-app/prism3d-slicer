"""The local image's fixed probe/slice entrypoint, not the comparison runner."""

import hashlib
import json
import math
import os
import re
import resource
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

# Python's isolated mode excludes the script directory. Only add the
# root-owned image directory back, never cwd or a scratch location.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import reference as ref

MAX_TRIANGLES = 4096
MAX_STL = 84 + MAX_TRIANGLES * 50
MAX_GCODE = 512 << 10
MAX_HEADER = 16 << 10
CATALOG = Path(__file__).with_name("catalog.json")
KINDS = ("machine", "process", "filament")
NAMES = tuple(Path(chain[-1]).stem for chain in ref.CHAINS)
SETTINGS = {
    "printer_model": "Generic Marlin Printer",
    "printer_settings_id": NAMES[0],
    "print_settings_id": NAMES[1],
    "gcode_flavor": "marlin",
    "curr_bed_type": ref.BED,
    "layer_height": "0.2",
    "initial_layer_print_height": "0.2",
}


def encode(value):
    # Canonical JSON for the local manifest and ordered chain rows, as in catalog.py.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stage_catalog():
    """Pin the original profile bytes available to the CLI, at image build only."""
    profiles = ref.APP / ref.PROFILES
    files = {p.relative_to(profiles).as_posix(): digest(p.read_bytes())
             for p in profiles.rglob("*") if p.is_file()}
    pins = {
        kind: {"id": name, "sha256": digest(encode([(path, files[path]) for path in chain]))}
        for kind, name, chain in zip(KINDS, NAMES, ref.CHAINS, strict=True)
    }
    # All staged files participate: Orca resolves inheritance against the
    # original vendor manifests, not a handwritten overlay of these leaves.
    CATALOG.write_bytes(encode({
        "inputs": files, "presets": pins, "bed": ref.BED, "layerHeight": 0.2,
    }))


def probe(asset):
    manifest = ref.read_output(CATALOG, MAX_GCODE)
    return encode({
        "executableSha256": asset.elf_sha256,
        "adapterSha256": digest(ref.read_output(Path(__file__), MAX_GCODE)),
        "catalogSha256": digest(manifest),
        **json.loads(manifest)["presets"],
    }) + b"\n"


def check_namespaces():
    # A read-only root, the timeout supervisor as PID 1, and the private
    # cgroup v2 namespace are part of the execution contract.
    if (os.getppid() != 1 or not os.statvfs(CATALOG.parent).f_flag & os.ST_RDONLY
            or Path("/proc/self/cgroup").read_text() != "0::/\n"):
        raise ValueError("Expected the native executor's private container namespaces")
    mount_info = Path("/proc/self/mountinfo").read_text().splitlines()
    tmp_types = [line.split(" - ", 1)[1].split()[0] for line in mount_info
                 if line.split()[4] == "/tmp"]
    if tmp_types != ["tmpfs"]:
        raise ValueError("Expected a private /tmp tmpfs")


def check_cgroup_limits():
    group = Path("/sys/fs/cgroup")
    for file, maximum in (("memory.max", 2 << 30), ("pids.max", 128)):
        value = (group / file).read_text().strip()
        if not value.isdecimal() or not 0 < int(value) <= maximum:
            raise ValueError(f"Expected a bounded cgroup {file}")
    quota, period = (group / "cpu.max").read_text().split()
    if (not quota.isdecimal() or not period.isdecimal() or not 0 < int(quota) <= 2 * int(period)
            or (group / "memory.swap.max").read_text().strip() != "0"):
        raise ValueError("Expected bounded cgroup CPU and zero swap")


def check_limits():
    ref.check_isolation()
    ref.check_scratch_limits()
    check_namespaces()
    check_cgroup_limits()
    if (not 0 < resource.getrlimit(resource.RLIMIT_FSIZE)[1] <= MAX_GCODE
            or resource.getrlimit(resource.RLIMIT_CORE) != (0, 0)):
        raise ValueError("Expected bounded file writes and disabled core dumps")


def read_stl(stream):
    model = stream.read(MAX_STL + 1)
    if not 84 <= len(model) <= MAX_STL:
        raise ValueError("Invalid binary STL length")
    count, = struct.unpack_from("<I", model, 80)
    if not 1 <= count <= MAX_TRIANGLES or len(model) != 84 + 50 * count:
        raise ValueError("Binary STL must contain exactly 1–4096 triangles")
    for row in struct.iter_unpack("<12fH", memoryview(model)[84:]):
        if not all(map(math.isfinite, row[:12])):
            raise ValueError("Non-finite binary STL triangle")
    return model, count


def json_object(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate CLI JSON key")
        return result

    def invalid(_):
        raise ValueError("Non-finite CLI JSON value")

    result = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    if not isinstance(result, dict):
        raise ValueError("Expected a CLI JSON object")
    return result


def completed_plate(raw, count):
    receipt = json_object(raw)
    plates = receipt.get("sliced_plates")
    if (not isinstance(plates, list) or len(plates) != 1 or not isinstance(plates[0], dict)
            or any(type(actual) is not int or actual != expected for actual, expected in (
                (receipt.get("return_code"), 0), (plates[0].get("id"), 1),
                (plates[0].get("triangle_count"), count),
            ))):
        raise ValueError("CLI did not complete exactly plate 1 with the input triangle count")
    return receipt, plates[0]


def verify_settings(settings, emitted):
    expected = {**SETTINGS, "nozzle_diameter": ["0.4"], "filament_settings_id": [NAMES[2]]}
    if any(settings.get(key) != value for key, value in expected.items()):
        raise ValueError("Unexpected fixed CLI settings")
    expected = {**SETTINGS, "nozzle_diameter": "0.4", "filament_settings_id": f'"{NAMES[2]}"'}
    for key, value in expected.items():
        prefix = f"; {key} = "
        if [line for line in emitted if line.startswith(prefix)] != [prefix + value]:
            raise ValueError(f"Unexpected emitted G-code setting: {key}")


def structured_warnings(structured):
    for warning in structured:
        if not isinstance(warning, dict):
            raise ValueError("Invalid structured CLI warning")
        code = warning.get("class")
        if code == "config_value_substituted":
            yield code, f"Orca replaced {warning['key']}: {warning['old_value']} → {warning['new_value']}"
        else:
            yield code, warning.get("text", code)


def logged_warnings(logs):
    banner = f"cli mode, Current OrcaSlicer Version {ref.RELEASE[1:]}"
    for line in logs.decode("utf-8", errors="replace").splitlines():
        diagnostic = re.search(
            r"\[(warning|error|fatal)\]\s*(.+)|^\s*(?:TBB )?(warning|error|fatal):\s*(.+)", line, flags=re.I,
        )
        if diagnostic:
            severity, message = diagnostic.groups()[:2] if diagnostic[1] else diagnostic.groups()[2:]
            if (severity.lower(), message) != ("warning", banner):
                yield f"orca_cli_{severity.lower()}", message


def warnings_for(receipt, plate, logs):
    def add(code, text):
        if (not isinstance(code, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", code)
                or not isinstance(text, str) or not text.strip()
                or len(text.encode("utf-16-le")) > 2048):
            raise ValueError("Invalid CLI warning")
        warnings[code, text] = {"code": code, "message": text}

    warnings = {}
    structured, plate_text = receipt.get("warnings"), plate.get("warning_message")
    if not isinstance(structured, list) or not isinstance(plate_text, str):
        raise ValueError("Missing CLI warnings")
    for code, text in structured_warnings(structured):
        add(code, text)
    if plate_text and not any(message == plate_text for _, message in warnings):
        add("orca_plate_warning", plate_text)
    for code, text in logged_warnings(logs):
        add(code, text)
    return list(warnings.values())


def estimate_time(text):
    if text == "N/A":
        return None
    row = re.fullmatch(r"(?:(\d{1,9})d )?(?:(\d{1,9})h )?(?:(\d{1,9})m )?(\d{1,9})s", text)
    if not row:
        raise ValueError("Invalid Orca estimate time")
    return sum(int(value or "0") * unit
               for value, unit in zip(row.groups(), (86400, 3600, 60, 1), strict=True))


def footer_estimates(footer, layers):
    # The pinned Marlin exporter writes stats *after* the config block. A
    # config-end marker alone would accept an export cut short in that footer.
    def stat_value(key):
        prefix = f"; {key} = "
        values = [line[len(prefix):] for line in footer.splitlines() if line.startswith(prefix)]
        if len(values) != 1:
            raise ValueError(f"Missing or ambiguous G-code footer field: {key}")
        return values[0]

    if not layers or stat_value("total layers count") != str(layers):
        raise ValueError("Inconsistent G-code layer count")
    weight = stat_value("total filament used [g]")
    if weight != "N/A" and not re.fullmatch(r"\d{1,12}(?:\.\d{1,9})?", weight):
        raise ValueError("Invalid Orca estimate weight")
    seconds = estimate_time(stat_value("estimated printing time (normal mode)"))
    estimate_time(stat_value("estimated first layer printing time (normal mode)"))
    if re.search(r"(?m)^; estimated printing time \(silent mode\) = ", footer):
        estimate_time(stat_value("estimated printing time (silent mode)"))
        estimate_time(stat_value("estimated first layer printing time (silent mode)"))
    if not re.search(r"; estimated first layer printing time \((?:normal|silent) mode\) = [^\n]+\n\n+\Z",
                     footer):
        raise ValueError("Incomplete G-code footer")
    return {"seconds": seconds, "grams": None if weight == "N/A" else float(weight)}


def verify_gcode(gcode, settings):
    effective = ref.effective_configuration(gcode)
    text = gcode.decode("utf-8")
    if "\r" in text or "\0" in text:
        raise ValueError("Invalid G-code text")
    body, footer = text.split("; CONFIG_BLOCK_END\n")
    start, commands = body.split("; EXECUTABLE_BLOCK_START\n")
    commands, config = commands.split("; EXECUTABLE_BLOCK_END\n")
    if any(line.strip() and not line.lstrip().startswith(";")
           for line in (start + config + footer).splitlines()):
        raise ValueError("Unexpected command outside the G-code executable block")
    verify_settings(settings, effective.decode().splitlines())
    return footer_estimates(footer, commands.splitlines().count(";LAYER_CHANGE"))


def slice_plate(stream):
    model, count = read_stl(stream)
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        scratch = Path(tmp)
        home, data, out = (scratch / name for name in ("home", "data", "out"))
        for path in (home, data, out):
            path.mkdir()
        stl = scratch / "model.stl"
        stl.write_bytes(model)
        env = {"HOME": str(home), "TMPDIR": tmp, "APPDIR": str(ref.APP), "LC_ALL": "C", "PATH": "/usr/bin:/bin"}
        # The fixed CLI arguments and upstream preset paths are identical to
        # the independent reference; never execute its capture entrypoint.
        with (scratch / "cli.log").open("wb") as log:
            status = subprocess.run(ref.command(ref.APP, stl, data, out), cwd=out, env=env,
                                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        if status.returncode:
            raise ValueError(f"Orca CLI exited with status {status.returncode}")
        receipt, plate = completed_plate(ref.read_output(out / "result.json", 64 << 10), count)
        settings = json_object(ref.read_output(out / "settings.json", MAX_GCODE))
        gcode = ref.read_output(out / "plate_1.gcode", MAX_GCODE)
        logs = ref.read_output(scratch / "cli.log", MAX_GCODE, empty=True)
        if (out / "engine.log").exists():
            logs += b"\n" + ref.read_output(out / "engine.log", MAX_GCODE, empty=True)
        header = encode({"warnings": warnings_for(receipt, plate, logs), "estimates": verify_gcode(gcode, settings)})
        if len(header) > MAX_HEADER:
            raise ValueError("Orca reply header exceeded its byte limit")
    return struct.pack("<I", len(header)) + header + gcode


def main(args):
    try:
        if args not in (["probe"], ["slice"]):
            raise ValueError("Expected exactly one command: probe or slice")
        os.umask(0o077)
        check_limits()
        asset = ref.ASSETS[ref.host_arch()]
        ref.check_executable(ref.APP, asset)
        reply = probe(asset) if args == ["probe"] else slice_plate(sys.stdin.buffer)
        sys.stdout.buffer.write(reply)
        sys.stdout.buffer.flush()
    except (OSError, ValueError, KeyError, RecursionError, subprocess.SubprocessError) as error:
        sys.exit(f"native Orca executor: {error}")


if __name__ == "__main__":
    main(sys.argv[1:])
