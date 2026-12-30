# Classic U1 fill boundaries: build only, no-go

The [wall comparison](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52756268081/job/163285417099)
matched all 58 ordered pre-seam paths, roles, dimensions and flow values.
The next question for [#26](https://github.com/prism3d-app/prism3d-slicer/issues/26)
is where the classic generator allows infill after the final perimeter.
This is **not** a choice of surface type, infill pattern or extrusion path.

The [separate build](Dockerfile) requires both [reviewed wall digests](../walls/walls.sha256).
It relinks the same mesh and wall code with `SNAPMAKER_FILL` to pass
the actual last Clipper offset, loop depth and spacings directly to the
[boundary stage](fill.hpp). No paths or polygons come from JavaScript.
Use the [hash-checked generator](../walls/extract.sh) lines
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

From the root with native ARM64 Docker, BuildKit, curl and Python 3.11+:

```sh
sh engines/snapmaker-orca/run.sh --fill-build
```

Or dispatch `experiment=snapmaker-fill-build`. Compare `fill-observer`
and `fill.wasm` sizes and SHA-256s from two fresh jobs on the same commit
before proposing a separate lock. No AppImage, candidate execution,
lock generation, qualification, publication or enablement. Keep the
[wall replay and refusal controls](../walls/README.md) independent.
