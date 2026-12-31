# Why the first stock U1 bottom diagonal changes direction

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

For [#20](https://github.com/prism3d-app/prism3d-slicer/issues/20#issuecomment-8199530418),
the first different choice is **which end of the first monotonic scan line to
start from**. The two C++ libraries consume different numbers of random draws
to select the only available region. Skipping just that index draw in a
separate Linux reference reproduces the **entire blocked worker stream** at
both placements, not merely the first feed or XYZ difference.

This is a diagnostic intervention, not a fix. Keep the [comparison](../compare_orca_u1.md)
and both native pins unchanged. The [frozen proof](../../../docs/orca-wasm-smoke.md)
and the [native reference decision](../../../docs/adr/0003-native-reference.md)
still apply. Never print the exports.

## Follow the decision

These locations refer to stock OrcaSlicer 2.5.5, `3c88cf761e`, **before**
the [trace patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/compare_orca_u1_trace/direction.patch).

1. The effective `bottom_surface_pattern` is `monotonic`.
   [Fill.cpp](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/Fill.cpp#L964-L1001)
   selects it. In [FillRectilinear.cpp][fill], `FillMonotonic::fill_surface`
   (3510) sets `monotonic`. Lines 2866–2882 build regions and default-construct
   a fresh `std::mt19937_64` before each `chain_monotonic_regions` call.
2. At [2439–2440][choice] the initial queue has one element, so
   `uniform_int_distribution<>(0, 0)(rng)` returns index zero on both targets.
   Linux libstdc++ 13 consumes one generator value (`bits/uniform_int_dist.h`,
   lines 309–319 and 257–280, `_S_nd`). The pinned Emscripten libc++ returns
   immediately (`__random/uniform_int_distribution.h`, lines 214–216,
   `__rp == 1`). The next `rng() > rng.max() / 2` sets `flipped`.
   Both generator previews, taken on copies, start with
   `14514284786278117030` then `4620546740167642908`.
3. The two **relative** costs after subtraction (2190–2201) are both zero
   on layer 1. The first candidate wins and the search exits on zero
   (2553–2576). `polylines_from_paths` starts at `left.low` or `left.high`
   according to `flipped` (1625–1627, 2626–2633). The difference is already
   visible after rotating the points back (2910–2917), before G-code export.
   [FillMonotonic::no_sort](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillRectilinear.hpp#L59-L65)
   preserves that order through [GCode::extrude_infill][export].

| Layer 1, original | Native control | Chromium worker and native skip |
| --- | --- | --- |
| Orientation draw; selected `flipped` | second; 0 | first; 1 |
| First two local points, scaled integers | `(3992923,-2078785) → (3279643,-2792066)` | `(3078785,-2992923) → (3792066,-2279642)` |
| Printed coordinates, mm (origin offset 38,31) | `(41.993,28.921) → (41.280,28.208)` | `(41.079,28.007) → (41.792,28.720)` |
| Time before slowdown, s | 2.58623672 | 2.58773899 |
| Inner-wall feed, mm/min | 3000 → 2719.00017 → 2719 | 3000 → 2720.31509 → 2720 |

The moved box adds 30 mm to X; the local points and layer-1 times repeat.
[CoolingBuffer.cpp][cooling] parses the collected layer (340–355),
stretches the time toward `4 × 1.001` seconds (693–712), then rounds
`60 * feedrate` (995). The bottom feed enters at 6300 and is reduced to
the same value as the inner wall. The later path can therefore affect an
earlier feed in the file. [M73 is inserted in post-processing][progress].

The final choice changes on **1, 3, 11, 13** (tied costs), not every
layer where the first trial flips. On 2, 12 and 14 the relative costs are
`9.53674e-07,0`; on 15 they are `0.150717,0`. Both targets select 1 there.
On **2 and 12** the 26 differing XYZ records are three wipe moves and 23
travel moves before the first wall; the positive XY extrusion commands
match. See [the reversed wipe path][wipe] from the preceding extrusion.
Only M73 placement changes on 8 (original) and 7–8 (moved).

## Reproduce locally

From the repository root, with the proof's native ARM64 Docker setup,
Python 3.11+ and a local `playwright-core` **1.66.1** package directory
(`PW_CORE` must be an absolute path). Use a fresh export. The extra
stages inherit the verified `native` and `worker` stages, check both
upstream file hashes, and rebuild only diagnostic copies. `control`
and `skip` run the same instrumented ELF in separate processes. Only
`skip` sets `U1_SKIP_SINGLETON`, bypassing the index distribution for
single-region fills. The worker has no override.

```sh
set -eu
d=tools/ci/compare_orca_u1_trace
mkdir -p target
out=$(mktemp -d "$PWD/target/u1-direction.XXXXXX")/export
cat engines/orca/Dockerfile "$d/Dockerfile.append" |
  docker buildx build --platform linux/arm64 --build-context probe="$d" \
    --target direction -f - --output "type=local,dest=$out" engines/orca
python3 -B engines/orca/native/verify.py "$out/native"
(cd "$out/stock" && shasum -a 256 -c -) < engines/orca/browser.sha256
docker run --rm --network none --read-only -u pwuser --tmpfs /tmp:rw,size=512m \
  --memory=2g --cpus=2 --cap-drop ALL --security-opt=no-new-privileges \
  -v "${PW_CORE:?}:/node_modules/playwright-core:ro" \
  -v "$out:/input:ro" -v "$PWD/$d:/probe:ro" -w /input \
  mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 \
  timeout 270 node /probe/browser.cjs > "$out/browser.json"
U1_TRACE="$out" python3 -B -m unittest -v tools.ci.compare_orca_u1_trace.evidence
```

The [runner](browser.cjs) serves only local files by intercepting requests
in offline Chromium 161.0.8219.4. Each stock and instrumented run uses
a fresh [module worker](slice.mjs) and the verified STL's 108 coordinates
in face order. Inspect `control/*.log`, `skip/*.log` and `browser.json`.
The [tests](evidence.py) require the original native and blocked command
pins, effective settings, unchanged parsed controls, source traces and
the six-layer XYZ refusal. An exact reproduction **passes the experiment,
not the gate**. No claim about other standard libraries, multiple regions,
the app importer, release CLI settings, fine layers or other workloads.

[fill]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillRectilinear.cpp
[choice]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillRectilinear.cpp#L2436-L2440
[export]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode.cpp#L9023-L9051
[wipe]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode.cpp#L8935-L8958
[cooling]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/CoolingBuffer.cpp
[progress]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/GCodeProcessor.cpp#L1449-L1477
