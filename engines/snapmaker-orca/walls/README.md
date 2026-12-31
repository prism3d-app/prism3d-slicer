# Classic U1 wall paths: locked diagnostic, no-go

**Historical only.** Commands and build files refer to the
[retired experiments at `7e49db8`, not the current release control](../README.md).

This is a second, fixture-only WASM build for [#26](https://github.com/prism3d-app/prism3d-slicer/issues/26).
The [locked `--wasm` control](../pipeline/README.md#browser-mesh-stage)
still uses `mesh.wasm` and nine disposable workers. The wall experiment
does not replace its pin or turn layer comments into motion commands.

## What runs

The new worker gets one digest-checked binary STL, the two heights and
five project values: initial, outer and inner widths (0.5, 0.42, 0.45 mm),
elephant foot compensation (0.15 mm) and resolution (0.012 mm). The
full project is already checked against the [release pin](../factory/pins.json).
JavaScript still indexes and schedules these boxes. No native rings,
centerlines or export are sent to this worker.

1. [The module](walls.cpp) runs the manufacturer's multi-plane mesh slicer
   and moves the rings into a centered object frame. The fixture has one
   tool with a 0.4 mm nozzle, one solid region and no rotation. Apply
   [upstream compensation](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/ElephantFootCompensation.cpp#L544-L635)
   to the first region, **not** the uncompensated 80 mm² island used for
   the mesh check. `EdgeGrid.cpp` omits the unused PNG header.
2. Extract (`extract.sh`) reviewed branches of
   [`PerimeterGenerator::process_classic`](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PerimeterGenerator.cpp#L1129-L1436)
   and `traverse_loops` plus `Flow` spacing and volume calculations
   from the hash-checked source. Run simplification, Clipper outer and
   inner offsets, contour nesting, role selection, path construction and
   loop orientation. The harness supplies fixed classic settings (two
   loops, one on the top, non-precise spacing), visits the single child
   before its parent and takes the fully supported path branch. No
   overhang classification, fuzzy skin, gaps, top-surface splitting,
   infill or general island ordering. Reject smaller-width paths, holes
   and unexpected topology. This is not the complete generator or `Print`.
   Retire the excerpts when a headless build can link the whole stage.
3. [The observer](observe.hpp) reads actual `LayerRegion::perimeters`
   after the independent native `Print::process`, before G-code export.
   Only the observer variant of the CLI-initialized probe adds these
   records. The old pipeline control and both full source/release settings,
   output and diagnostic comparisons remain mandatory. Compare loops
   [in order](compare.mjs), including roles, width, height, mm³/mm and
   every world XY coordinate in nm. Require closure. Allow only a cyclic
   choice of start vertex before seam placement, not reversal or numeric
   tolerance. The worker has the same fixed memory, import and timeout
   limits as the mesh build. A wrong digest and changed widths must fail
   before valid retries; require all 13 workers to close.

## Reproduce

Run `bun test engines/snapmaker-orca/walls/compare.test.mjs` and
`python3 -B -m unittest tools.ci.tests.snapmaker_walls_test` without Docker.
For the build (`Dockerfile`) use native ARM64 Docker with BuildKit, Python
3.11+ and curl:

```sh
sh engines/snapmaker-orca/run.sh --walls-build
```

Or dispatch `engine-replay.yml` with `experiment=snapmaker-walls-build`.
This target builds only, with no AppImage acquisition, candidate execution,
uploads or lock updates. Compare both SHA-256s and byte counts from two
fresh jobs at the same SHA before proposing a lock change in a separate PR.

The [diagnostic lock](walls.sha256) records the identical results from
[job 163267138082](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52750848781/job/163267138082)
and [job 163267108983](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52750838701/job/163267108983)
at `547882b1e8244eeb828bbac33d821d83fd284e21`: 61,015,064 bytes for
the ARM64 `observer` ELF and 357,418 bytes for `walls.wasm`. These runs
establish build identity, **not** a native wall comparison.

Dispatch `experiment=snapmaker-walls` for the comparison or use the
[full replay prerequisites](../pipeline/README.md#replay), including
amd64 translation for the separate release controls and the frozen Bun
install. Missing, incomplete or mismatched locks must stop the replay:

```sh
sh engines/snapmaker-orca/run.sh --walls
```

## Evidence boundary

An x86-64 scratch build using Emscripten 6.0.10, the verified manufacturer
archives and Debian headers reproduced the pinned mesh digest. The new
357,418-byte module ran in offline Chromium 161.0.8219.4 against the two
synthetic STLs with values from the pinned profile overlay. Both produced
29 closed wall paths over 15 layers. The 421 double words per plate
(layer count of loops, then role, width, height, mm³/mm and five XY pairs
per loop) differed only by +30,000,000 nm in X. Bad module identity and
changed widths were refused. Six workers closed, including two locked
mesh controls that reproduced the recorded ring digests. This was a
local worker check, **not** the locked ARM64 replay or an independent
wall comparison.

Keep the [warning, exclusion and provenance blockers](../README.md).
There is no browser seam placement, travel, executable G-code, processor,
estimate or resource qualification. Keep the upstream and dependency
notices, including Clipper, and review corresponding source and profile
rights before any distribution. No enablement or publication.
