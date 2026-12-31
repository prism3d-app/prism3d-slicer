"""Bounded diagnostic fingerprints. Never a substitute for exact export comparison."""

import hashlib
import json

from qualification.comparisons.orca import FEATURES

# First changed command, first changed XY/E streams and first count
# change from #197. Limit even a corrupt fixture to these four windows.
WINDOWS = {"pair": {2: 1024}, "nine": {1: 84000, 4: 6000, 29: 11000}}
ROLES = {name.encode(): name for name in (*FEATURES, "Prime tower", "Bottom surface", "Top surface", "Brim")}
OPCODES = {name.encode(): name for name in ("G0", "G1", "G2", "G3", "G92", "M73", "M106", "M107", "M204")}
MOVES = (b"G0", b"G1", b"G2", b"G3")


def hint(data):
    # Short prefixes locate differences only. Full stream and output checks
    # remain independent of the diagnostic projection.
    return hashlib.sha256(data).hexdigest()[:16] if data else None


class Detail:
    def __init__(self, name, number, output):
        self.limit = WINDOWS.get(name, {}).get(number, 0)
        self.batch = {"plate": name, "layer": number, "first": 1, "rows": []}
        self.output = output
        self.role = "other"
        self.wipe = False

    def marker(self, line):
        if line.startswith(b";TYPE:"):
            self.role = ROLES.get(line[6:].rstrip(b"\n"), "other")
        elif line == b";WIPE_START\n":
            self.wipe = True
        elif line == b";WIPE_END\n":
            self.wipe = False

    def add(self, command, opcode, args, xy):
        rows = self.batch["rows"]
        if self.batch["first"] + len(rows) > self.limit:
            raise ValueError("native detail limit exceeded")
        role = "wipe" if self.wipe else self.role
        extrusion = b" ".join(w for w in args if w.startswith(b"E"))
        feed = b" ".join(w for w in args if w.startswith(b"F"))
        rows.append([role, OPCODES.get(opcode, "other"), hint(command), hint(xy), hint(extrusion), hint(feed)])
        if len(rows) == 64:
            self.flush()

    def flush(self):
        rows = self.batch["rows"]
        if rows:
            print("native detail", json.dumps(self.batch, separators=(",", ":")), file=self.output)
            self.batch["first"] += len(rows)
            rows.clear()


class Layer:
    def __init__(self, name, number, output):
        self.detail = Detail(name, number, output)
        self.count = 0
        self.commands = hashlib.sha256()
        self.xy = hashlib.sha256()
        self.extrusion = hashlib.sha256()

    def consume(self, line):
        command = line.partition(b";")[0].strip(b" \t\n")
        if not command:
            if self.detail.limit:
                self.detail.marker(line)
            return
        self.add(command)

    def add(self, command):
        self.count += 1
        self.commands.update(command + b"\n")
        words = command.split()
        if not words:
            raise ValueError("invalid native trace command")
        args = words[1:] if words[0] in MOVES else ()
        # Preserve word order and exact decimal spelling, including retractions.
        # These projections are lexical, not modal position or volume estimates.
        xy = b" ".join(w for w in args if w.startswith((b"X", b"Y")))
        if self.detail.limit:
            self.detail.add(command, words[0], args, xy)
        if xy:
            self.xy.update(xy + b"\n")
        for word in args:
            if word.startswith(b"E"):
                self.extrusion.update(word + b"\n")

    def summary(self, name, number):
        self.detail.flush()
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
    layer = Layer(name, 0, output)
    with path.open("rb") as stream:
        for line in bounded_lines(stream):
            if line == b";LAYER_CHANGE\n":
                if len(rows) == 700:
                    raise ValueError("too many native trace layers")
                rows.append(layer.summary(name, len(rows)))
                layer = Layer(name, len(rows), output)
            else:
                layer.consume(line)
    rows.append(layer.summary(name, len(rows)))
    for row in rows:
        print("native stream", json.dumps(row, separators=(",", ":")), file=output)
