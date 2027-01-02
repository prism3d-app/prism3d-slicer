"""Diagnostic for the straight bottom/solid infill runs of the fixed H3C box."""

import re
from decimal import Decimal

from .evidence import executable_lines, require
from .stock.verify_archives import H3C_BOX, H3C_ORIGIN

ROLES = (b"Bottom surface", b"Internal solid infill")
NUMBER = rb"[+-]?(?:[0-9]{1,6}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})"
XY = rb"X(" + NUMBER + rb") Y(" + NUMBER + rb")"
ENTRY = re.compile(rb"G1 " + XY + rb"(?: Z" + NUMBER + rb")?(?: F" + NUMBER + rb")?")
DEPOSIT = re.compile(rb"G1 " + XY + rb" E(" + NUMBER + rb")")
CONTROL = re.compile(rb"(?:G1 F" + NUMBER + rb"|M(?:73|204)(?: [A-Z]" + NUMBER + rb")+)")
WORLD_CENTER = tuple(Decimal(a) + Decimal(b) / 2 for a, b in zip(H3C_ORIGIN[:2], H3C_BOX[:2]))


def section(layer, role):
    marker = b"; FEATURE: " + role + b"\n"
    require(layer.count(marker) == 1, "expected one infill run per layer")
    prefix, _, tail = layer.partition(marker)
    body = re.split(rb"(?m)^; (?:FEATURE:|WIPE_START|OBJECT_ID:|stop printing object)",
                    tail, maxsplit=1)[0]
    return executable_lines(prefix), executable_lines(body)


def entry_point(prefix):
    for command in reversed(prefix):
        op, *params = command.split()
        if op in (b"G0", b"G1", b"G2", b"G3") and any(p[:1] in (b"X", b"Y") for p in params):
            match = ENTRY.fullmatch(command)
            require(match is not None, "unsupported infill entry move")
            return tuple(Decimal(value.decode()) for value in match.groups())
    raise ValueError("missing infill entry move")


def raster(layer, role):
    prefix, body = section(layer, role)
    require(not any(line.split()[0] in (b"G91", b"G92", b"M82") for line in prefix),
            "unsupported coordinate or extrusion mode")
    points, amounts = [entry_point(prefix)], []
    for command in body:
        if CONTROL.fullmatch(command):
            continue
        match = DEPOSIT.fullmatch(command)
        require(match is not None, "unsupported motion inside the infill run")
        x, y, amount = (Decimal(value.decode()) for value in match.groups())
        require(amount > 0 and (x, y) != points[-1], "expected positive extrusion along XY")
        points.append((x, y))
        amounts.append(amount)
    require(0 < len(amounts) <= 128, "infill run outside fixture bounds")
    return points, amounts


def projection(native, browser):
    # Only exact matches about the known center, not a search over transforms
    # or a tolerance. This never normalizes the command comparison.
    x0, y0 = WORLD_CENTER
    if native == browser:
        return "identical"
    for name, sign in (("diagonal-reflection", 1), ("antidiagonal-reflection", -1)):
        reflected = [(x0 + sign * (y - y0), y0 + sign * (x - x0)) for x, y in native]
        if reflected == browser:
            return name
    return "different"


def diagnose(native, browser):
    roles = [role for role in ROLES if any(b"; FEATURE: " + role + b"\n" in layer
                                          for layer in (native, browser))]
    if not roles:
        return None
    if len(roles) != 1:
        return {"status": "unavailable", "reason": "multiple infill roles"}
    (role,) = roles
    try:
        a, ae = raster(native, role)
        b, be = raster(browser, role)
    except ValueError as error:
        return {"status": "unavailable", "reason": str(error)}
    result = {
        "role": role.decode(),
        "moves": [len(ae), len(be)],
        "entryMm": [list(map(str, a[0])), list(map(str, b[0]))],
        "xy": projection(a, b),
        "relativeETotalMm": [str(sum(ae)), str(sum(be))],
    }
    if result["xy"] != "different":
        result["relativeEDifferences"] = [
            [index, str(n), str(w)]
            for index, (n, w) in enumerate(zip(ae, be, strict=True), 1) if n != w
        ]
    return result
