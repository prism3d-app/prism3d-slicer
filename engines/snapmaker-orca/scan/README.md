# Exterior solid infill: diagnostic, no-go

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
  at 0.012 mm, with arc fitting disabled. The [source selection](extract.sh)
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
