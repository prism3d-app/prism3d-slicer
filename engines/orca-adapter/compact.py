"""Offline #95 layout change on the already linked #97 SDK worker."""

from pathlib import Path

HISTORY = "737ce39784d463c5c0b66941faf914d50cc57485275d203eda971a960f11509f"
CAPTURE = "2d91a3cde6baec1d6a7ada125482ad60d4e1d94c8cb80b81e581a9fc7f73fc9c"
HEADER = "c4148dc415e2b2d7c7b0c64655fa8f8e501a59130c48693c9602c65ea25e16ae"
BEFORE = "a6de78477d3eaf63c28b16c876e1df45ecf8d01169d117b8853fcc45928dc30b"
AFTER = "23c07f218b55b3e6a6ac4affe2a53af971a64aeb9c7c8b532a58f2b4dd1d7786"


def adapt(root, inputs):
    records = (root / "artifacts.sha256").read_text().splitlines()
    pins = {name: sha for sha, name in (line.split() for line in records)}
    for name in ("plate.mjs", "plate.wasm"):
        inputs.verified(root / "build" / name, pins[name])
    processor = root / "orca/src/libslic3r/GCode/GCodeProcessor.cpp"
    inputs.verified(processor.with_suffix(".hpp"), HEADER)
    history = inputs.verified(root / "history.patch", HISTORY)
    capture = inputs.verified(root / "capture.patch", CAPTURE)

    # The SDK omits the diagnostic's three EM_ASM lines. Restore just
    # those lines for the exact #95 preimage and offsets, never for linking.
    lines = capture.split(b"@@ -4102 +4103,4 @@\n", 1)[1].splitlines(keepends=True)
    probe = b"".join(line[1:] for line in lines[:3])
    source = processor.read_bytes().splitlines(keepends=True)
    source.insert(4102, probe)
    processor.write_bytes(b"".join(source))
    inputs.verified(processor, BEFORE)
    inputs.apply_exact(root, history)
    compact = inputs.verified(processor, AFTER)
    # Check the actual layout and linked maximum before postprocessing,
    # not just the size of an allocation observed on one small job.
    guard = b"""        static_assert(sizeof(GCodeProcessorResult::MoveVertex) == 72);
        if (emscripten_get_heap_max() != 2047u * 1024 * 1024)
            throw std::runtime_error("unexpected compact heap limit");
"""
    if compact.count(probe) != 1:
        raise ValueError("unexpected diagnostic site")
    includes = b"#include <emscripten/heap.h>\n#include <stdexcept>\n"
    processor.write_bytes(includes + compact.replace(probe, guard))


if __name__ == "__main__":
    import inputs

    adapt(Path.cwd(), inputs)
