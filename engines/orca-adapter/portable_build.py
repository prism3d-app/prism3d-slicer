"""Build the explicit binary32 width/spacing candidate without CPU targeting."""

import json
import re
import subprocess
import sys
from pathlib import Path

if __package__:
    from . import contraction, fma_build
else:
    import contraction
    import fma_build

# Preserve the original unscale<float> rounding boundary. Only the corner
# correction and its addition/subtraction share a rounding, on both CPUs.
RULES = {
    "VariableWidth.cpp": (
        "unscale<float>(w) + flow.height() * float(1. - 0.25 * PI)",
        "std::fmaf(flow.height(), float(1. - 0.25 * PI), unscale<float>(w))",
        3,
    ),
    "Flow.cpp": (
        "width - height * float(1. - 0.25 * PI)",
        "std::fmaf(-height, float(1. - 0.25 * PI), width)",
        1,
    ),
}


def rewrite(unit, source):
    before, after, count = RULES[unit]
    if source.count(before) != count or after in source:
        raise ValueError(f"unexpected arithmetic sites in {unit}")
    return source.replace(before, after)


def check_codegen(arch, assembly, symbols):
    # Baseline AMD64 must call the math library, not assume hardware FMA.
    # The library may dispatch internally according to the executing CPU.
    imported = bool(re.search(r"^\s*U fmaf$", symbols, re.M))
    if arch == "amd64":
        if re.search(r"^\s*[0-9a-f]+:\s+vfn?m(?:add|sub)\w+\b", assembly, re.M):
            raise ValueError("unexpected hardware FMA in baseline AMD64 object")
        if not imported:
            raise ValueError("missing binary32 fmaf dependency")
        return {"fmafImport": True, "fusedInstructions": 0}
    if arch != "arm64":
        raise ValueError("unsupported portable build host")
    count = contraction.fused_count(assembly)
    if not count:
        raise ValueError("missing fused operations in ARM64 object")
    return {"fmafImport": imported, "fusedInstructions": count}


def inspect(arch, path):
    assembly = subprocess.check_output(["objdump", "-d", "--no-show-raw-insn", path], text=True)
    symbols = subprocess.check_output(["nm", "-u", path], text=True)
    return check_codegen(arch, assembly, symbols)


def build(arch):
    # sources() checks both original digests, including the existing trace.
    sources = {name: rewrite(name, text) for name, text in fma_build.sources().items()}
    cmake = Path("engine/CMakeLists.txt")
    # Disable implicit contraction in the two edited units only. Leave
    # the independent Clipper2 control and compiler target unchanged.
    cmake.write_text(contraction.configure(cmake.read_text(), "001"))
    for name, text in sources.items():
        (fma_build.SOURCE / name).write_text(text)
    subprocess.run(["cmake", "--build", contraction.BUILD, "--target", "reference", "-j1"], check=True)
    objects = contraction.locate_objects()
    report = {name: inspect(arch, objects[name]) for name in RULES}
    Path("codegen.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    files = [
        *(fma_build.SOURCE / name for name in RULES), cmake, contraction.BUILD / "build.ninja",
        *(objects[name] for name in RULES), Path("codegen.json"), contraction.DRIVER,
    ]
    Path("portable.sha256").write_text("".join(f"{contraction.digest(p)}  {p}\n" for p in files))


if __name__ == "__main__":
    target, = sys.argv[1:]
    build(target)
