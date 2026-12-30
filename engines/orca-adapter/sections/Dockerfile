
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
verified(src / "Arachne/WallToolPaths.cpp", "24eb1c80b4275d1bc982de2e5f9ba7ed19908042f964cf858b0143d70c0f4a92")
verified(src / "Arachne/section_cache.hpp", "83e9525e34684cf1c9ca7afb9fc2526fe68cdf4b9f24db08ecc694d9273d8688")
apply_exact(Path.cwd(), verified(Path("sections.patch"), "6ffb19baff568a0140817ad64a972e3bae7079972f98ec6f35984bbda8d03399"))
PY
RUN --network=none cmake --build build --target plate -j1

FROM scratch AS sections-artifacts
COPY --from=sections-plate /work/build/plate.mjs /work/build/plate.wasm /work/plate-data/catalog.json /
