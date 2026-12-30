
# Only the serial SDK core. Recheck the compact link in this build before
# modifying the two source units. The independent native target is untouched.
FROM compact-plate AS sections-plate
COPY --from=adapter compact.sha256 sections/sections.patch ./
COPY --from=adapter sections/cache.hpp orca/src/libslic3r/Arachne/section_cache.hpp
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import apply_exact, verified

pins = {name: sha for sha, name in (line.split() for line in Path("compact.sha256").read_text().splitlines())}
for name in ("plate.mjs", "plate.wasm"):
    verified(Path("build") / name, pins[name])
src = Path("orca/src/libslic3r")
verified(src / "PrintObject.cpp", "4f2c0f7dc55db680351504b90dbc21e9d7d0e4d5fbba785aa8e80e3da4db001c")
verified(src / "Arachne/WallToolPaths.hpp", "91ac6017d03d6b80b41fd0d57620bd32ff0489b968cc6cc6bdae74afce41b011")
wall = src / "Arachne/WallToolPaths.cpp"
before = verified(wall, "24eb1c80b4275d1bc982de2e5f9ba7ed19908042f964cf858b0143d70c0f4a92")
verified(src / "Arachne/section_cache.hpp", "ccf20d539580b5a9317f57962335ac8119d7a05b2a17b088f70786e148829372")
apply_exact(Path.cwd(), verified(Path("sections.patch"), "2574dd5e5f32917b0d06b48cab903be76ce176a9e2bf7622538492dfd09ec583"))
# Hits return from the cache helper, not WallToolPaths::generate. Require
# the original continuation immediately after the call on every path.
suffix = before.split(b"    wall_maker.generateToolpaths(toolpaths);\n", 1)[1]
if not wall.read_bytes().endswith(b"    });\n" + suffix):
    raise ValueError("unexpected wall postprocessing")
PY
RUN --network=none cmake --build build --target plate -j1

FROM scratch AS sections-artifacts
COPY --from=sections-plate /work/build/plate.mjs /work/build/plate.wasm /work/plate-data/catalog.json /
