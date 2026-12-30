# Centauri: ordered model and prime tower paths

**No-go for both printers.** [#29](https://github.com/prism3d-app/prism3d-slicer/issues/29)
now has a check in plate order rather than only per tool. This is a
projection of two closed, by-layer fixtures, not a complete export. Run
with the [factory prerequisites](README.md) on local ARM64 Docker:

```sh
sh engines/elegoo-slicer/run.sh --paths
python3 -B -m unittest discover -s tools/ci/tests -p 'elegoo*_test.py'
```

The runner builds ELEGOO v1.5.3.5 from the same pinned archive, without
the desktop or cloud link. It verifies the ELF and library hashes before
execution. The [wall build](walls.md) also has a new ELF pin because it
now buffers each layer. Its trace, all preset and release pins, and the
two release reports are unchanged. No release data enters the source
calculation. The verified x86-64 CLI reruns all leaf, flattened and
factory-fed controls. Each comparison below is against the **factory-fed**
executable block; the original whole-plate checks still run independently.

| Per bed (Cool and Textured PEI) | Carbon ECC04 | Carbon 2 ECC204 |
| --- | ---: | ---: |
| Wall XY/E | 36 | 72 |
| Bottom / top XY/E | 32 / 25 | 64 / 50 |
| Travels between top lines | 24 | 48 |
| Tower XY/E / XY travel, including final unload | 0 / 0 | 2,356 / 36 |
| Filament-change Z lifts | 0 | 5 |
| Total compared G1 lines | 117 | 2,631 |
| Ordered trace SHA-256 | `671236b552dceff922a00bf8a2498e6c1540770f2c119babd88acb400e066353` | `ea260385559d5764c5a8c9b9a82e7624610a962ca093ae0a42a3c58140507b60` |

The [comparison](check.py) keeps tool, Z, role and tower boundaries, the
listed G1 lines, and each change's complete `M6211` and `T` lines. Compare
line text including XY, E, inline F and spacing, without numeric tolerance
or reordering. Hash the projected lines joined and terminated by LF.
Bed temperatures differ in the excluded startup sequence, as checked by
the [release replay](../README.md).

## What is generated, not replayed

- [Model paths](geometry.cpp): use the classic perimeter generator's fill
  surface on each box's first and last layer. Bind the [solid fill
  parameters][fill] and run `FillMonotonic` and `FillMonotonicLines`.
  Rotate in [object coordinates][center], then restore placement and
  subtract nozzle offset. Rotating in plate space reversed the left
  Carbon 2 top lines in testing, despite identical E values. Use the
  adjusted spacing for flow, including Carbon 2's 1.09 top ratio, and
  `GCodeWriter` for relative extrusion and travel between lines.
- [Order](paths.cpp): one box per assigned filament, one region per box,
  identical layer heights. Bind the [first-layer rule][first] for one
  large contour per filament (area descending, ascending ID on ties).
  Call ELEGOO's [minimum-flush solver][order] with the [Type 2
  costs][costs] and no custom sequence. Carbon stays on T0 and
  normalization disables the tower. Carbon 2 prints T0 then T1, then
  T1 then T0, continuing to alternate over five layers. The comparison
  checks which box is printed before and after every tower change.
- [Type 2 tower][tower]: `purge_in_prime_tower` is off. With one
  physical nozzle, use **45 mm³** for tower sizing, not the purge
  amounts. Set filament slots in ID order, initialize `prime` in priming
  order (separate priming lines disabled), plan one transition per layer,
  run `WipeTower2::generate` and request the final unload. Apply the
  [exporter's XY transform][transform] including the 1.5 mm Y offset.
  The [factory matrix](README.md) instead supplies **900/187 mm³**
  through `ToolChangeResult::purge_volume`. No object or infill flushing,
  supports or grab length. Bind the [change parameters][change] and
  run `PlaceholderParser` on the actual machine template. The five
  changes produce `L374.177` and `L77.7456` by direction. The sixth
  tower block is an unload, not a sixth colour change.

## Remaining boundary

[CMake](paths.cmake) compiles the pinned solver, tower, arc fitter,
Clipper2 and rectilinear generators. Restrict the fill factory to the two
used patterns (others throw); remove its all-pattern bridge cache. Extract
the shared brim helper and XY transform into the build directory with only
the state read by that method. Remove these adaptations when a standalone
core can link the full units. Keep the [source and license review](../README.md#build-and-distribution-blockers),
including Clipper2 (Boost Software License), open. Same one-job and
container limits as the wall probe.

- **Carbon:** seven pre-plate settings differences remain. These boxes
  allow explicit bottom/top classification. This is `fill_surface`
  before gap processing, **not** `fill_surface_extrusion`: trying the
  latter reached the unsupported CGAL-backed medial-axis guard. Keep
  that guard. Restore Voronoi validation and compare the three interior
  solid layers, gap handling and actual surface classification next.
- **Carbon 2:** the same limits plus the eighth settings difference and
  two first-material-only warnings per CLI slice. This is not automatic
  spool mapping, mixed-material validation or physical purge measurement.
  Initial load and the extra zero-length T0 remain release-only checks.
- **Both:** fixed seams and assigned logical tools, not the complete
  `ToolOrdering(Print)` or `Print::apply/process/export_gcode` lifecycle.
  No comparison here of entry/exit travel, retraction and wipes, cooling,
  general arc fitting, service moves, other macros, standalone speeds,
  time or mass estimates. The release controls still pin these outputs.
  No printable artifact, browser qualification, publication or enablement.

[center]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PrintObject.cpp#L99-L130
[fill]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Fill/Fill.cpp#L1222-L1356
[first]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode/ToolOrdering.cpp#L518-L580
[costs]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode/ToolOrdering.cpp#L1235-L1361
[order]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode/ToolOrderUtils.cpp#L605-L780
[tower]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Print.cpp#L3573-L3722
[transform]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L1418-L1502
[change]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L7861-L8005
