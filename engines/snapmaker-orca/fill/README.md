# Classic U1 fill boundaries: diagnostic only, no-go

**Historical only.** Commands and build files refer to the
[retired experiments at `7e49db8`, not the current release control](../README.md).

The [wall comparison](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52756268081/job/163285417099)
matched all 58 ordered pre-seam paths, roles, dimensions and flow values.
The next question for [#26](https://github.com/prism3d-app/prism3d-slicer/issues/26)
is where the classic generator allows infill after the final perimeter.
This is **not** a choice of surface type, infill pattern or extrusion path.

The separate build (`Dockerfile`) requires both [reviewed wall digests](../walls/walls.sha256).
It relinks the same mesh and wall code with `SNAPMAKER_FILL` to pass
the actual last Clipper offset, loop depth and spacings directly to the
[boundary stage](fill.hpp). No paths or polygons come from JavaScript.
Use the hash-checked generator (`../walls/extract.sh`) lines
[1613–1648 and 1661–1670](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PerimeterGenerator.cpp#L1613-L1674):

- Take half the spacing of the innermost perimeter, which is the outer
  wall on the last layer only. Use `Flow` for solid spacing (initial
  0.5 mm line width, then 0.42 mm). Apply the project's 15% overlap or
  the manufacturer's 25% top/bottom default on the first and last layers.
- Simplify, union and remove areas too narrow for infill. Retain both
  the permitted overlap and no-overlap contours in world nm. These two
  boxes have one region, no gaps or partial top surfaces and no extra
  perimeters. Refuse holes, multiple polygons and non-four-corner results.
- [Observe](observe.hpp) the two corresponding masks saved on the native
  `LayerRegion` by [Layer::make_perimeters](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Layer.cpp#L258-L262).
  Read `fill_expolygons` and `fill_no_overlap_expolygons` after the real
  `Print::process`, not by running the WASM excerpt a second time.

## Reproduce

From the root with native ARM64 Docker, BuildKit, curl and Python 3.11+:

```sh
sh engines/snapmaker-orca/run.sh --fill-build
```

Or dispatch `experiment=snapmaker-fill-build`. Compare `fill-observer`
and `fill.wasm` sizes and SHA-256s from two fresh jobs on the same commit
before proposing a lock. No AppImage, candidate execution or lock
generation in this build step.

The [diagnostic lock](fill.sha256) matches both ARM64 builds on
`a7a85abb19ff127fbb09940fd24f98fcd38149a0`:
[163320621152](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52766643414/job/163320621152)
and [163320665472](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52766657580/job/163320665472).
Both reproduced the previous wall pair and reported 61,030,976 bytes
for `fill-observer` and 367,260 bytes for `fill.wasm`.

For the comparison, dispatch `experiment=snapmaker-fill` or use the
[release replay prerequisites](../pipeline/README.md#replay), including
amd64 translation and the frozen Bun install:

```sh
sh engines/snapmaker-orca/run.sh --fill
```

The [wall replay and refusal controls](../walls/README.md) remain independent.
`--fill` checks both artifact pairs and uses a native observer that adds
the two masks to the same wall observations. Keep the original pipeline,
CLI and mesh checks and both complete release repetitions. In offline
Chromium, run the locked wall worker and a separate fill worker from each
digest-checked STL. Require the same 421 wall values including starting
points, and check the three additional fixture settings against the
CLI-matched project. The fill worker receives no reference coordinates.
Compare all 240 signed XY words per placement against native `Print`,
allowing a cyclic choice of first vertex but no reversal, sorting, mask
swap or tolerance. Check digest and overlap refusals before retry and
require 17 closed workers.

The x86-64 scratch cross-build reproduced the existing mesh and wall pins.
Offline Chromium 161.0.8219.4 returned two masks for each of 15 layers at
each placement. The worker retained the locked wall stream and translated
every boundary vertex exactly 30 mm in X. This local check used the
verified profile overlay and the 25% source default, **not** independent
native output. Neither matching masks nor the [wall comparison](../walls/README.md)
establish infill toolpaths, travel or G-code export. The warning and
provenance blockers stand. No qualification, publication or enablement.
