# Bambu Studio source core: model layers and classic walls

**No-go for printing or qualification.** The headless ARM64 executable runs
the official v02.09.02.65 preset, purge, model, layer and classic perimeter
code. Its settings do not match either release replay on every key.
`Print::process` and `store_bbs_3mf` compile, but are not linked into the
probe. Only the separate
[verified amd64 release](../README.md) produced G-code and sliced 3MF.

From the repository root with native ARM64 Docker, BuildKit and curl:

```sh
sh engines/bambu-studio/run.sh --core
```

For the end-to-end comparison, use `sh engines/bambu-studio/run.sh --compare`
**instead** after the [Bun install](../README.md#reproduce). This includes
the source build, then runs the control and factory inputs under amd64
translation. Neither command accepts a model, project or settings file.
Success reproduces the findings below. No server, device, app launch, plugin
or upload.

## What ran from source

1. [Build](Dockerfile) the same [official source][source] as the control.
   The sorted SHA-256 inventory of 2,872 BBL JSON files (including the
   index), four flush inputs and four info files matches the AppImage
   before staging the CLI's `machine_full` and `process_full` files.
2. [Load](probe.cpp) the entire BBL `02.09.00.89` catalog with
   `PresetBundle::load_vendor_configs_from_json`, `LoadSystem` and
   substitutions disabled. The [active loader][loader] resolves parents
   and includes, comparing fragments with internal defaults. It returned
   **2,576 presets, zero substitutions**. Require exact system selections,
   vendor, model ID and compatibility. Use the machine's own defaults;
   add only the H3C Matte leaf for the second slot.
3. Let `NozzleInventory::select_printer` resolve the rack from the
   factory preset without history, project or device data. Set Textured
   PEI and opaque black/white. Use [full_config(false)][full] to retain
   variant vectors, not just one value per filament. Compute the matrix
   using the [release calculation][purge] restricted to one physical
   extruder, no support material. The manufacturer's `get_index_for_extruder`,
   `get_min_flush_volumes` and `FlushVolCalculator` give **900 mm³**
   black Basic → white Matte and **90 mm³** in reverse. Both CLI exports
   independently agree. No physical consumption or AMS assignment inferred.
4. Check `DynamicPrintConfig::validate(true)`. Reject a zero layer height,
   require the native compatibility predicate to refuse P1S process and PLA
   on H3C, and throw through the real `slice_mesh_ex` cancellation callback.
5. [Build a Model](mesh.cpp) per selection. Add `its_make_cube(8,8,1)` as
   one volume per object, not imported STLs. Place instances at (124,128,0)
   and, for the pair, (142,128,0) mm. Check the one-based part assignments
   through `ModelVolume::extruder_id` and `region_config_from_model_volume`.
   Use the [static PrintObject helpers][grid] for slicing parameters and the
   height profile, then `generate_object_layers`. The five 0.2 mm intervals
   come from the preset and object height, not hard-coded slicing planes.
6. Call the internal [slice_volumes_inner][planes] on each whole-height
   region, including the real volume transform and regular-mode selection.
   Require a positive, hole-free 64 mm² contour at the exact expected bounds
   on every plane. Use [elephant-foot compensation][foot] on the first
   surface (0.15 mm). The neighboring slices are uncompensated.
7. Reproduce the [one-region flow setup][region] for these explicit widths
   and one nozzle diameter. Call `Flow::new_from_config_width` and
   `PerimeterGenerator::process_classic` on each layer. Require closed-loop
   entities and no gap fill. This tests neither a `Print` lifecycle nor
   infill, support, tool scheduling, tower, seam or G-code generation.

| Printer, 0.4 mm | Machine | 0.20 mm Standard | Basic PLA | Matte PLA |
| --- | --- | --- | --- | --- |
| P1S (C12) | GM014 | GP004 (X1C) | GFSA00_34 / GFA00 | — |
| H3C (N10) | GM060 | GP259 | GFSA00_44 / GFA00 | GFSA01_39 / GFA01 |

## Independent replay and differences

### Layer and wall comparison

The source report pins each object's filament and, in order, every layer's
top Z, thickness, wall roles and unrounded XY bounds in 0.00001 mm units.
The [release reader](compare.py) uses `CHANGE_LAYER`, `Z_HEIGHT` and
`LAYER_HEIGHT` in the inspected 3MF's G-code. For the pair, match
`OBJECT_ID` to the model label list, not visit order: the CLI reverses
the order on alternating layers. For each inner or outer wall take the
extrema of its four positive XY extrusion moves. Match Z and thickness
exactly. Subtract the selected physical `extruder_offset` as in
[point_to_gcode][offset], then round XY to the release's 0.001 mm precision
and require equality. No fitted translation or extra tolerance.

| Release case | Source model | Offset (mm) | Matched wall bounds per replay |
| --- | --- | --- | ---: |
| P1S before retarget | P1S Basic | (0,2) | 9 |
| H3C single | H3C Basic | (0,0) | 9 |
| H3C pair | H3C Basic + Matte | (0,0) | 18 |
| P1S → H3C | H3C Basic | (0,0) | 9 |

On each box layers 1–4 have inner then outer walls; layer 5 has only
the outer wall. The first box's outer wall spans X 124.40–131.60 mm
on the first layer, 124.21–131.79 mm thereafter. P1S first-layer Y is
126.40–133.60 mm in commands, not the H3C 128.40–135.60 mm. The CLI
stops short at the seam. Matching bounds do **not** establish identical
paths, lengths, extrusion amounts, travel or ordering between objects.

### Project settings

The [comparison](compare.py) uses the manufacturer's own serialized leaves,
not the combined source settings or the Python flattening, for the second
CLI pass. Restore collection type and inherited filament ID from the native
selection. Replace the two staged P1S lookup files too. Preserve the
original profile and command pins for the control. Each pass rebuilds
the P1S archive before retargeting; the source comparison for retarget is
the clean H3C selection, **not** a native import of the P1S archive.

The table counts equal values over the union of project keys in the source
export and each CLI `--export-settings`, before per-plate processing.
Both inputs are pinned in full. Compare presence, arrays in order and
strings exactly. The reports name every missing, extra and changed key.

| Case | Source vs original CLI | Source vs factory-fed CLI |
| --- | ---: | ---: |
| P1S source | 624/647 | 629/649 |
| H3C single | 622/647 | 627/649 |
| H3C pair | 613/648 | 625/650 |
| H3C retarget | 621/647 | 626/649 |

- The pair's factory inputs restore two-entry fan and pressure-advance
  vectors where the control exported one entry. Even with those inputs
  the CLI exports `filament_map=["1"]`, `filament_volume_map=["0"]` vs
  source `["1","1"]`, `["0","0"]`. Both agree on variant ownership
  `filament_self_index=["1","1","2","2"]`. The inspected plate metadata
  separately requires `filament_maps="1 1"` and nozzle sequence 1/0/1/0/1/0.
- The source includes drying vectors and project defaults missing or
  shortened in CLI output. The CLI includes compatibility and inheritance
  fields not emitted by the source. Retarget also disables the prime tower.
  These are observed differences, not a policy to ignore keys.
- The H3C source has nine 0.4 mm positions, slots 0–8, TPU285 at 7,
  summary `Hybrid`. The CLI initially exports a single diameter, empty
  slot and stats vectors and `Standard`. [Per-plate handling][rack]
  fills nine diameters, uses dense indices and sets `ams_nozzle_idx` to
  `-1`. The [3MF writer][writer] calls [split_nozzle_stats_for_export][split]:
  **`Standard#9` is a legacy field**, not evidence of nine Standard
  hotends. The new field must read `Standard#8|TPU285#1`. Exercise the
  same conversion in the ARM64 core and check every project key against
  the CLI export with just these four field changes. P1S requires exact
  equality without exceptions.
- Both input sets reproduce the [ordered command digests](../evidence.py)
  and [observed estimates and warnings](../README.md#observations).
  [The processor][tool] rejects `T65535` as outside 0–254 and not one of
  its special cases. It remains in the end template and output. No claim
  about firmware behavior, byte-identical ZIPs or toolpath safety.

## Build and limits

The [recipe](CMakeLists.txt) uses Debian Bookworm by digest, signed
2026-12-20 main and security snapshots (expiry disabled for historical
security metadata, not signature verification), pinned CA bootstrap and
package inventory. GCC 12.2, C++17, Boost 1.81, TBB 2021.8 and Cereal
1.3.2 are probe inputs. The expanded build uses Debian Expat and PNG
headers and links libnoise. Qhull, Eigen, Clipper, JSON and semver come
from the same manufacturer archive. [Verify](build.sh) the linked ELF,
15 loader and library entries, and the combined ten serialized configurations
and three wall reports by SHA-256. The ten configurations alone retain
the [previous digest](https://github.com/prism3d-app/prism3d-slicer/blob/ed6f40d85a26b4cfe0b4f5589542f2f4da4a0550/engines/bambu-studio/core/build.sh).
This is not evidence of the release compiler or a complete dependency audit.

Use one compile job, one CPU, 3,200 MiB RAM with no swap, 512 MiB executable
tmpfs and 128 PIDs, non-root, no capabilities, no network, no host mounts,
read-only root and a 1,200 s outer limit (45 s for the probe). Limit TBB
to one worker. Only checked JSON crosses to the release build. The
[release sandbox](../README.md#reproduce) retains separate limits.

### Headless build boundary

The [full upstream build][deps] requires OpenCASCADE even without a GUI.
In the temporary build tree isolate the [STEP import tree record][tree]
needed by `Model` and omit the declaration and body of `Model::read_from_step`.
There is no replacement reader. `Model` defaults to no backup; preserve
the guards in `bbs_3mf.cpp` but abort on either backup manager call from
this path. No desktop backup service should run. Compile `PresetBundle`,
`Flow` and `TriangleMesh` intact instead of extracting fragments. Include
`PrintObjectSlice.cpp` once to reach its file-local helper. Still extract
the log recursion guard, `RGB2HSV` and minimum-purge helper to avoid HTTP
logging and wxWidgets. Remove these changes when upstream exposes the
corresponding headless boundaries. Compiler warnings include deprecated
OpenSSL MD5 calls and the fallback reference in `Config.cpp:1965`.

`nm` checks both full entry points in the object files and their absence
after section garbage collection. Forcing both as link roots against this
source list still failed, including `Layer::make_fills`, painting
segmentation, `GCode::collect_layers_to_print` and `mz_zip_writer_*`.
Link and exercise those stages before claiming full print or export.
Preserve [licenses, ancestry and notices](../README.md#provenance-and-outstanding-review),
including Qhull, libnoise, Boost, libigl, Eigen, Clipper and corresponding
source. No distribution review, WASM build or qualification is implied.

[source]: https://github.com/bambulab/BambuStudio/tree/7aff212e8ab491fb29065973e65de5e5fe0918b8
[loader]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PresetBundle.cpp#L6771-L7139
[full]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PresetBundle.cpp#L5122-L5448
[purge]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L4494-L4599
[grid]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintObject.cpp#L4007-L4113
[planes]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintObjectSlice.cpp#L181-L290
[foot]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintObjectSlice.cpp#L2288-L2326
[region]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/LayerRegion.cpp#L138-L205
[offset]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode.cpp#L8950-L8954
[tree]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Format/STEP.hpp#L30-L43
[rack]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L7614-L7637
[writer]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Format/bbs_3mf.cpp#L8545-L8552
[split]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintConfig.cpp#L1674-L1700
[tool]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode/GCodeProcessor.cpp#L6032-L6053
[deps]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/CMakeLists.txt#L721-L751
