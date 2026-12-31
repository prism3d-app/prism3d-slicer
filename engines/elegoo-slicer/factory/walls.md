# ELEGOO Slicer 1.5.3.5: source STL to wall extrusions

**Historical only.** Commands and build files refer to the
[retired source experiment](README.md), not the [current release control](../README.md).

**Both targets remain no-go.** The ARM64 source build reproduces the
inner and outer wall `G1 X… Y… E…` lines from the official x86-64 release
on both beds. It does not produce a printable plate. In particular, the
seam corner and logical tool assignments are inputs to this comparison.

```sh
sh engines/elegoo-slicer/run.sh --walls
python3 -B -m unittest discover -s tools/ci/tests -p 'elegoo*_test.py'
```

Use the [factory replay prerequisites](README.md). `--walls` extends the
factory build, not the official executable. It reruns the original leaf,
flattened and factory-fed CLI controls, including all settings, warning,
estimate and whole-file hashes. The [original reports](../README.md) and
[settings pins](pins.json) are unchanged. Neither the release nor its
outputs enter the source slice. No network or host mounts during either
execution. No account, printer or caller-supplied models.

| Target | Per bed, Cool and Textured PEI independently | SHA-256 of each matching trace |
| --- | --- | --- |
| Centauri Carbon, ECC04 | T0, five layers, nine loops, 36 moves | `4ad52ad553ba24050e4f55b08fe247d42d50ba2e3c98d5c0adce216db53818a9` |
| Centauri Carbon 2, ECC204 | T0 and T1, five layers each, 18 loops, 72 moves | `abe143bfeceee60e1291f58eecf961503f2aae5e651ff7d262139445a0ee8b2d` |

## What the source executable does

The [driver](geometry.cpp) uses the same manufacturer commit
[`3f1042e9e44c4ad10a721d7c9432c8fe15205202`][core] as the
[factory loader](probe.cpp), not a stock slicer. Each run uses
`full_config(false)` for one 0.4 mm machine, bed and PLA selection.
Call the two FDM normalization stages with the known object and filament
counts, then `DynamicPrintConfig::validate(true)`. This is configuration
validation, **not** `Print::validate` or a collision check.

1. Check the three generated [STLs](../fixtures.py) against the release
   reports before opening them. `TriangleMesh::ReadSTLFile` runs the
   vendor's ADMesh import and repair path. Require a single closed part,
   12 facets, 1 mm height and 64 mm³ volume after import. This does not
   prove the importer made no repairs.
2. `SlicingParameters::create_from_config`, `layer_height_profile_from_ranges`
   and `generate_object_layers` plan the layers. Use the [regular
   midpoint path][slice] (Z anti-aliasing off), identity transform,
   0.049 mm closing radius and 0.0025 mm simplification in `slice_mesh_ex`.
   Require one solid island per plane. Run `elephant_foot_compensation`
   on layer one (0.1 mm); retain the original lower contours for overhang
   detection. No modifiers, raft or support.
3. Bind [flows][flows] and adjacent slices for one region as in
   [LayerRegion][region]. Run `PerimeterGenerator::process_classic`.
   The first four layers have inner then outer walls, the top only
   outer. On Carbon the first outer square spans 124.35–131.65 mm on
   both axes (0.5 mm line width); later squares span 124.21–131.79 mm
   (0.42 mm). Carbon 2 subtracts 1.5 mm on Y, including for T1.
4. For each square, rotate to the observed upper-right seam and use
   `ExtrusionLoop::clip_end` with the configured 10% nozzle gap (0.04 mm).
   For straight, ordinary walls, use path volume per mm with print flow
   0.97 and `Extruder::e_per_mm` (PLA flow 0.98), then
   `GCodeWriter::extrude_to_xy` with relative extrusion and the physical
   nozzle offset. This binds the [wall subset of the exporter][export],
   not its travel, speed or cooling policy.

The [comparison](check.py) projects the pinned **factory-fed** executable
block into one trace per target and bed. Group by logical tool, preserving
layer and wall order within each tool. Require the five print heights
0.2/0.4/0.6/0.8/1 mm, the exact role sequence, four extrusion lines per
wall and identical text including X, Y and E precision. No tolerance.
The whole executable block still has to match the independent flattened
control. Tool-major grouping deliberately does not test the scheduler:
the release switches tools between objects and reverses order by layer.

## Build boundary and next blockers

The [scheduled paths replay](paths.md) runs these same wall checks and
addresses part of the list below. `--walls` alone is still tool-major.

The CMake extension (`geometry.cmake`) uses the [pinned factory
toolchain](README.md#how-much-runs-without-the-cloud) and source archive.
`-j1`, one CPU, 4 GiB, serial TBB; GCC collects its internal data more
often for `PlaceholderParser.cpp` to limit compile memory. The runner (`build.sh`)
checks an independent ELF pin and a 16-entry loader/library inventory
(adds `libtbbmalloc`). No wx, Sentry, ElegooLink, MQTT or Agora in this
link. Retain the [upstream notices and corresponding-source review](../README.md#build-and-distribution-blockers),
including ADMesh (GPL-2.0-or-later), Clipper (Boost), libigl headers
(MPL-2.0) and Qhull's `COPYING.txt`. No distribution clearance.

- Avoid `Model.hpp` → STEP/OCCT by removing unused cutting, adaptive
  editing and print-instance ordering dependencies. Omit the debug PNG
  include and extract the writer's tag constants from `GCodeProcessor.cpp`.
  These are edits to generated build copies, not vendor files in Git.
- Accept only the selected `disabled_fuzzy` path, which [returns the
  polygon unchanged][fuzzy]. No libnoise. `--walls` throws if medial-axis
  generation is entered rather than bypass the missing CGAL Voronoi check.
  Only [the scheduled build](paths.md) links the validator and exercises
  gap filling. Neither probe supports arbitrary thin features or wall modes.
- **Carbon:** bind real model instances, plate validation and
  `Print::apply/process/export_gcode`, including seam placement, infill,
  travel, wipe and templates. Compare entire output, estimates and
  warnings. The seven pre-plate configuration differences and off-bed
  service moves remain unresolved for qualification.
- **Carbon 2:** additionally check actual tool order, prime tower,
  900/187 mm³ flushing and material/time accounting. The eighth
  configuration difference and two [first-material-only warnings](README.md#carbon-2-warning-controls)
  per two-box baseline still block this target. Matching separate wall paths
  says nothing about physical purge or mixed materials.

[core]: https://github.com/elegooofficial/ElegooSlicer/tree/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r
[slice]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PrintObjectSlice.cpp#L24-L94
[flows]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PrintRegion.cpp#L25-L54
[region]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/LayerRegion.cpp#L82-L142
[export]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L6536-L6582
[fuzzy]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Feature/FuzzySkin/FuzzySkin.cpp#L475-L484
