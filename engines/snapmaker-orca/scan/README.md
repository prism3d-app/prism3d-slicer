# Exterior solid infill: diagnostic, no-go

**Historical only.** Commands and build files refer to the
[retired experiments at `7e49db8`, not the current release control](../README.md).

The [ARM64 fill replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52768825146/job/163328053468)
matched 60 fill and no-overlap boundaries. Those are the masks left by
the wall stage, **not** the classified polygons consumed by a pattern.
This [#26](https://github.com/prism3d-app/prism3d-slicer/issues/26)
experiment isolates the next operation for the first and last layers
of both U1 boxes. It does not implement surface classification.

## What the pair measures

- The [native observer](observe.hpp) reads each `LayerRegion` after
  `Print::process`, before G-code export. Require exactly one hole-free
  `stBottom` on layer 0 and `stTop` on layer 14. Capture the actual
  `fill_surfaces` polygon in local integer nm and the instance shift.
  Independently collect the **simplified extrusion paths** from `fills`
  in order. Count `erGapFill` entities separately, not as pattern output.
  Other roles, missing paths and non-extruding paths are errors.
- The [WASM entry](scan.cpp) takes only the classified polygon, layer
  index and shift. No extrusion paths, angles calculated by `Print`,
  path counts or adjusted spacings enter this module. At 100% density
  and a fixed 45° direction the U1 project uses `FillMonotonic` on the
  bottom and `FillMonotonicLines` on the top. Both call the manufacturer's
  [scan conversion and monotonic path generator](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2788-L2961).
  This includes polygon rotation and offsets, solid spacing adjustment,
  intersection and contour links, region chaining and polyline generation.
- Use [Snapmaker's top row ordering](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillBase.cpp#L133-L410),
  `Flow::with_spacing`, path construction and `ExtrusionPath::simplify`
  at 0.012 mm, with arc fitting disabled. The source selection (`extract.sh`)
  omits the global pattern registry and localization of a spacing error.
  Reject the unported multi-sweep and generic extrusion entry points.
  Retire these excerpts with upstream headless support. Retain the
  [existing notices and source review](../README.md#port-and-source-offer-review).

## Collect proposed identities

Use [the same prerequisites](../fill/README.md#reproduce) as the fill build:

```sh
sh engines/snapmaker-orca/run.sh --scan-build
```

Or dispatch `experiment=snapmaker-scan-build`. Check `scan-observer`
and `scan.wasm` hashes and sizes on two fresh ARM64 jobs at the same SHA.
This command requires all prior build pins and does not acquire the
AppImage, execute either candidate, write a lock or upload artifacts.

## Compare the locked pair

The [diagnostic lock](scan.sha256) matches both ARM64 builds on
`3648d1ab5d752e673f5a56e7e438028a7b58f1dd`:
[163364963644](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52779642340/job/163364963644)
and [163364926785](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52779629193/job/163364926785).
Both verified the wall and fill locks and reported a 61,054,896-byte
native `scan-observer` and a 224,480-byte `scan.wasm`. These were
build-only jobs, not a comparison.

From the root, use [the full replay prerequisites](../pipeline/README.md#replay)
including amd64 translation for the independent release and the frozen
Bun install, or dispatch `experiment=snapmaker-scan`:

```sh
bun test engines/snapmaker-orca/scan/compare-scan.test.mjs
sh engines/snapmaker-orca/run.sh --scan
```

The [host](compare-scan.mjs) requires the CLI-matched project settings.
For each placement require two ordered exterior surfaces. Check every
pattern path and vertex in native order, role, width, height and mm³/mm
exactly, **without** reordering, reversing, rounding or aligning points.
Report native gap entity counts separately: the scan worker never receives
those, the native extrusion stream or any reference path counts. The
worker uses the existing import, timeout and memory limits. Reject an
incorrect digest, an interior layer and a reversed contour before recovery.
Require all 24 workers to close, including the 17 controls from `--fill`.

## Reading a failed comparison

The [first replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52782325845/job/163374110845)
stopped on the first vertex of the first bottom path: browser
`[41098304,27980246]`, native `[42019759,28901701]` nm. The initial
displacement alone does **not** identify a reversed path. The manufacturer's
[region choice and orientation](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2423-L2428)
are worth testing separately. The [stock investigation](../../../tools/ci/compare_orca_u1_trace/direction.md)
does not establish the cause for Snapmaker.

`--scan` now records all four valid streams before failing for **any**
ordered difference. Bad locks, malformed data, failed controls and
unexpected worker behavior still stop immediately. Each `Solid scan:`
line includes the placement, zero-based layer, `ordered` result, excluded
native `gapEntities`, attribute comparison and first exact difference.
`deltaNm` is browser minus native. The other fields explain, never accept:

- `paths` compares complete XY lists by index. `swappedPathEnds` checks
  endpoints alone, not the intermediate vertices.
- `spans` compares successive XY pairs by index, flattened in path order
  without linking the last point of one path to the first of the next.
  Both summaries give separate browser/native counts, classifications
  for the paired prefix and the endpoints of its first differing item.
  `reversed` requires exact reversal; `translated` and `translatedReverse`
  require a single nonzero offset for **every** point in that item.
  `different` is none of those. An insertion can shift later indices.
- `sharedUndirectedSpans` counts equal spans anywhere on this surface,
  ignoring direction, respecting multiplicity and requiring exact XY.
  Even sharing all spans does not imply matching path breaks or flow.

This is an isolated pattern comparison. It does **not** connect raw STL
processing to the classified surfaces in the browser or test internal,
sparse, bridging or gap fill. The two complete release checks, exclusion
diagnostic, source warning `1000C001` absent from the CLI plate channel,
and [provenance blockers](../README.md) stand. No qualification, printing,
publication or enablement.
