"""Bounded diagnostic fingerprints. Never a substitute for exact export comparison."""

import hashlib
import json

from qualification.comparisons.orca import FEATURES
from tools.ci.compare_orca_u1 import WORD

# First changed command, first changed XY/E streams and first count
# change from #197. Limit even a corrupt fixture to these four windows.
WINDOWS = {"pair": {2: 1024}, "nine": {1: 84000, 4: 6000, 29: 11000}}
ROLES = {name.encode(): name for name in (*FEATURES, "Prime tower", "Bottom surface", "Top surface", "Brim")}
OPCODES = {name.encode(): name for name in ("G0", "G1", "G2", "G3", "G92", "M73", "M106", "M107", "M204")}
MOVES = (b"G0", b"G1", b"G2", b"G3")

# #198 command-stream hashes identify the fixed synthetic layers only.
# They never authorize a different export digest. Ordinals include M73.
SAMPLES = {
    ("pair", 2): ({
        "757a4e8e173d148ccdec9942bca21efcf98a78eb9e194a267d5dda5a1b16119e",
        "0f1747da28420a5d3fb4dce09bcb43127689101ecb2548e82b297b93c25741d0",
    }, {68: "F", 643: "F", 650: "F", 662: "F"}),
    ("nine", 4): ({
        "5ad76f9e8facd5f4b31bdee901252c59ec5fddcb80267746defa686826e396ae",
        "b8796f1e87243b15e61f609b3c93fa8d5dbc59f60833d22593b8487d4d8f05b9",
    }, {265: "F", 436: "F", 562: "E", 571: "E", 589: "XY", 617: "XY", 618: "XY"}),
    ("nine", 29): ({
        "808f9eeb3858ca1c08dfeb01a4adba23e47d0882c7d57bedcc83e425e6b45bda",
        "57336b144a0dd78d52b1580dfd51de33f651b9374f5b8c3a0762e4b3a240ac18",
    }, {8: "E", 9: "E", 454: "XY", **dict.fromkeys(range(10479, 10484), "XYE")}),
}


def decimal_words(command):
    if len(command) > 192 or not command.isascii():
        return {}
    parts = command.decode("ascii").split()
    if parts[:1] != ["G1"]:
        return {}
    values = {}
    for part in parts[1:]:
        match = WORD.fullmatch(part)
        if not match or len(part) > 32 or match[1] in values:
            return {}
        values[match[1]] = match[2]
    return values


def measure(command, fields):
    """Keep exact decimal spellings for selected G1 words, never the source line."""
    values = decimal_words(command)
    # A move can specify just one axis; don't invent the other coordinate.
    required = fields.replace("XY", "")
    if not set(required) <= values.keys() or ("XY" in fields and values.keys().isdisjoint("XY")):
        return None
    return {field: values[field] for field in fields if field in values}


def hint(data):
    # Short prefixes locate differences only. Full stream and output checks
    # remain independent of the diagnostic projection.
    return hashlib.sha256(data).hexdigest()[:16] if data else None


class Detail:
    def __init__(self, name, number, output):
        self.limit = WINDOWS.get(name, {}).get(number, 0) if output is not None else 0
        self.batch = {"plate": name, "layer": number, "first": 1, "rows": []}
        self.output = output
        self.identities, self.fields = SAMPLES.get((name, number), ((), {}))
        self.samples = {}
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
        ordinal = self.batch["first"] + len(rows)
        if ordinal > self.limit:
            raise ValueError("native detail limit exceeded")
        if ordinal in self.fields:
            self.samples[ordinal] = measure(command, self.fields[ordinal])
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

    def finish(self, commands):
        self.flush()
        if not self.limit or commands not in self.identities:
            return
        if self.samples.keys() != self.fields.keys() or not all(self.samples.values()):
            raise ValueError("incomplete native motion samples")
        for ordinal, words in self.samples.items():
            row = {"plate": self.batch["plate"], "layer": self.batch["layer"],
                   "ordinal": ordinal, "words": words}
            print("native sample", json.dumps(row, separators=(",", ":")), file=self.output)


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
        commands = self.commands.hexdigest()
        self.detail.finish(commands)
        return {
            "plate": name, "layer": number, "count": self.count,
            "commands": commands,
            "xy": self.xy.hexdigest(), "extrusion": self.extrusion.hexdigest(),
        }


def bounded_lines(stream):
    while line := stream.readline(65537):
        if len(line) > 65536 or b"\0" in line or b"\r" in line:
            raise ValueError("invalid native trace line")
        yield line


def summaries(path, name, output=None):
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
    return rows


def emit(path, name, output):
    for row in summaries(path, name, output):
        print("native stream", json.dumps(row, separators=(",", ":")), file=output)
