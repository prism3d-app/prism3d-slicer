"""Bounded diagnostic fingerprints. Never a substitute for exact export comparison."""

import hashlib
import json


class Layer:
    def __init__(self):
        self.count = 0
        self.commands = hashlib.sha256()
        self.xy = hashlib.sha256()
        self.extrusion = hashlib.sha256()

    def add(self, command):
        self.count += 1
        self.commands.update(command + b"\n")
        words = command.split()
        if words[0] not in (b"G0", b"G1", b"G2", b"G3"):
            return
        # Preserve word order and exact decimal spelling, including retractions.
        # These projections are lexical, not modal position or volume estimates.
        xy = [w for w in words[1:] if w.startswith((b"X", b"Y"))]
        if xy:
            self.xy.update(b" ".join(xy) + b"\n")
        for word in words[1:]:
            if word.startswith(b"E"):
                self.extrusion.update(word + b"\n")

    def summary(self, name, number):
        return {
            "plate": name, "layer": number, "count": self.count,
            "commands": self.commands.hexdigest(),
            "xy": self.xy.hexdigest(), "extrusion": self.extrusion.hexdigest(),
        }


def bounded_lines(stream):
    while line := stream.readline(65537):
        if len(line) > 65536 or b"\0" in line or b"\r" in line:
            raise ValueError("invalid native trace line")
        yield line


def emit(path, name, output):
    # Stream the 149 MB control; retain at most startup and 700 layer summaries.
    rows = []
    layer = Layer()
    with path.open("rb") as stream:
        for line in bounded_lines(stream):
            if line == b";LAYER_CHANGE\n":
                if len(rows) == 700:
                    raise ValueError("too many native trace layers")
                rows.append(layer.summary(name, len(rows)))
                layer = Layer()
            elif command := line.partition(b";")[0].strip(b" \t\n"):
                layer.add(command)
    rows.append(layer.summary(name, len(rows)))
    for row in rows:
        print("native stream", json.dumps(row, separators=(",", ":")), file=output)
