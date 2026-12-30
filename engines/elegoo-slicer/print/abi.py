"""Compare raw linker names and relocations across the Carbon partial links."""

import re
import subprocess
from collections import Counter


def symbols(path):
    # Keep linker spellings: distinct constructors may demangle identically.
    text = subprocess.check_output(["nm", "-gP", path], text=True)
    return parse(text)


def parse(text):
    table = {}
    for line in text.splitlines():
        name, kind, *_ = line.split()
        if name in table:
            raise ValueError(f"duplicate global symbol: {name}")
        table[name] = kind
    return table


def imports(table):
    return {(name, kind) for name, kind in table.items() if kind in ("U", "w", "v")}


def delta(before, after):
    """Classify by linker identity. Discarded references are not definitions."""
    original = imports(before)
    current = imports(after)
    resolved = set()
    dropped = set()
    for name, kind in original - current:
        if name not in after:
            dropped.add((name, kind))
        elif after[name] in ("T", "D"):
            resolved.add((name, after[name]))
        else:
            raise ValueError(f"missing strong definition: {name}")
    return resolved, dropped, current - original


def references(path):
    # Exact raw relocation targets: e.g. atan2 is not a call to atan.
    text = subprocess.check_output(["objdump", "-r", path], text=True)
    return Counter(
        re.findall(r"^[0-9a-f]+\s+(R_AARCH64_\w+)\s+([^\s+-]+)", text, re.MULTILINE)
    )


def check_discarded(before, dropped):
    for kind, name in before:
        if name in dropped:
            raise ValueError(f"discarded a referenced symbol: {kind} {name}")
