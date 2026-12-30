"""Check two private prusa-config-v1 streams. Never log setting values."""

import hashlib
import math
import re
import struct
import sys
from pathlib import Path

from ..profiles import STOCK

LIMIT = 1024 * 1024
# ConfigOptionType from the pinned libslic3r/Config.hpp.
VECTOR = 0x4000
FLOAT, INT, STRING, PERCENT, RELATIVE, POINT, POINT3, BOOL, ENUM = range(1, 10)
DIMENSIONS = {FLOAT: 1, PERCENT: 1, RELATIVE: 1, POINT: 2, POINT3: 3}
NULLABLE = {INT, FLOAT, PERCENT, VECTOR | INT, VECTOR | FLOAT,
            VECTOR | PERCENT, VECTOR | RELATIVE, VECTOR | BOOL}


class Reader:
    def __init__(self, data):
        self.data = data
        self.offset = 0

    def take(self, count):
        end = self.offset + count
        if end > len(self.data):
            raise ValueError("truncated configuration")
        chunk = self.data[self.offset:end]
        self.offset = end
        return chunk

    def word(self):
        return int.from_bytes(self.take(4), "little")

    def flag(self):
        value = self.word()
        if value > 1:
            raise ValueError("invalid flag")
        return value

    def text(self):
        return self.take(self.word())

    def value(self, kind):
        if kind == STRING:
            self.text()  # Opaque bytes, including template text.
        elif kind in (INT, ENUM):
            self.word()
        elif kind == BOOL:
            self.flag()
        else:
            for _ in range(DIMENSIONS[kind]):
                if not math.isfinite(struct.unpack("<d", self.take(8))[0]):
                    raise ValueError("non-finite real")
            if kind == RELATIVE:
                self.flag()

    def option_type(self):
        tag = self.word()
        kind = tag & ~VECTOR
        if not FLOAT <= kind <= ENUM or tag == (VECTOR | POINT3):
            raise ValueError("unknown option type")
        nullable = self.flag()
        if nullable and tag not in NULLABLE:
            raise ValueError("invalid nullable type")
        return kind, nullable, self.word() if tag & VECTOR else 1

    def option(self):
        start = self.offset
        kind, nullable, count = self.option_type()
        for _ in range(count):
            if not self.flag():
                self.value(kind)
            elif not nullable:
                raise ValueError("unexpected nil")
        # Compare the actual typed bytes, not decoded or rounded values.
        return self.data[start:self.offset]

    def settings(self):
        options = {}
        previous = b""
        for _ in range(self.word()):
            key = self.text()
            if key <= previous or not re.fullmatch(rb"[a-zA-Z0-9_-]{1,128}", key):
                raise ValueError("invalid or unordered option key")
            options[key.decode("ascii")] = self.option()
            previous = key
        return options


def check_identity(options, row, binary):
    # Require the embedded typed IDs too: the row header is the request,
    # not evidence of what Prusa actually selected.
    model, printer, process, filament = row

    def text(value):
        return struct.pack("<I", len(value)) + value

    string = struct.pack("<III", STRING, 0, 0)
    expected = {
        "printer_model": string + text(model),
        "printer_settings_id": string + text(printer),
        "print_settings_id": string + text(process),
        "filament_settings_id": struct.pack("<IIII", VECTOR | STRING, 0, 1, 0) + text(filament),
        "binary_gcode": struct.pack("<IIII", BOOL, 0, 0, binary),
        "nozzle_diameter": struct.pack("<IIIId", VECTOR | FLOAT, 0, 1, 0, 0.4),
        "post_process": struct.pack("<III", VECTOR | STRING, 0, 0),
    }
    for key, value in expected.items():
        if options.get(key) != value:
            raise ValueError(f"unexpected effective {key}")


def read_row(reader, selection, binary):
    row = tuple(value.encode() for value in selection)
    if tuple(reader.text() for _ in row) != row or reader.flag() != binary:
        raise ValueError("unexpected stock selection or format")
    start = reader.offset
    options = reader.settings()
    check_identity(options, row, binary)
    settings = reader.data[start:reader.offset]
    mode = "bgcode" if binary else "gcode"
    print(f"{selection[0]} {mode} keys={len(options)} bytes={len(settings)} "
          f"settingsSha256={hashlib.sha256(settings).hexdigest()}")
    return options, settings


def compare_formats(reader, selection):
    plain, plain_bytes = read_row(reader, selection, 0)
    binary, binary_bytes = read_row(reader, selection, 1)
    changed = sorted(k for k in plain.keys() | binary.keys() if plain.get(k) != binary.get(k))
    print(f"{selection[0]} format differences={len(changed)} keys={','.join(changed[:16])}")
    if changed == ["binary_gcode"]:
        return {"gcode": plain_bytes, "bgcode": binary_bytes}
    return None


def compare(first, second):
    if max(len(first), len(second)) > LIMIT:
        raise ValueError("configuration exceeds 1 MiB")
    if first != second:
        raise ValueError("independent configuration runs differ")
    reader = Reader(first)
    if reader.text() != b"prusa-config-v1" or reader.word() != 2 * len(STOCK):
        raise ValueError("unexpected configuration header")
    # Evaluate every pair before rejecting unexpected format changes.
    results = {selection: compare_formats(reader, selection) for selection in STOCK}
    if reader.offset != len(first):
        raise ValueError("trailing configuration data")
    if not all(results.values()):
        raise ValueError("unreviewed format differences")
    print("Six stock configurations identical across runs")
    return results


def read(path):
    with Path(path).open("rb") as stream:
        return stream.read(LIMIT + 1)


if __name__ == "__main__":
    try:
        compare(read(sys.argv[1]), read(sys.argv[2]))
    except ValueError as error:
        sys.exit(str(error))
