# Bambu Studio source core: contours, not toolpaths

**No-go for printing or qualification.** The headless ARM64 executable runs
the official v02.09.02.65 preset, purge and mesh slicing code. Its settings
do not match either release replay on every key. Only the separate
[verified amd64 release](../README.md) produced G-code and sliced 3MF.

From the repository root with native ARM64 Docker, BuildKit and curl:

```sh
sh engines/bambu-studio/run.sh --core
```

For the end-to-end comparison, use `sh engines/bambu-studio/run.sh --compare`
**instead** after the [Bun install](../README.md#reproduce). This includes
the source build, then runs the control and factory inputs under amd64
translation. Neither command accepts a model, project or settings file.
Success reproduces the findings below, including the two expected compiler
diagnostics. No server, device, app launch, plugin or upload.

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
4. Check `DynamicPrintConfig::validate(true)`. [Slice](mesh.cpp)
   `its_make_cube(8,8,1)` at the control placements, not imported STLs.
   Call `slice_mesh_ex` with the [regular-mode parameters][planes] and
   five midplanes at 0.1–0.9 mm. Require one positive, hole-free 64 mm²
   contour at the exact expected bounds on each plane. Reject a zero layer
   height, require the native compatibility predicate to refuse P1S process
   and PLA on H3C, and throw through the real mesh cancellation callback.
   This is not the print scheduler, infill, support or G-code stage.

| Printer, 0.4 mm | Machine | 0.20 mm Standard | Basic PLA | Matte PLA |
| --- | --- | --- | --- | --- |
| P1S (C12) | GM014 | GP004 (X1C) | GFSA00_34 / GFA00 | — |
| H3C (N10) | GM060 | GP259 | GFSA00_44 / GFA00 | GFSA01_39 / GFA01 |

## Independent replay and differences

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
1.3.2 are probe inputs; Eigen, Clipper, JSON and semver come from the
same manufacturer archive. [Verify](build.sh) the linked ELF, 14 loader
and library entries and all ten serialized configurations by SHA-256.
This is not evidence of the release compiler or a complete dependency audit.

Use one compile job, one CPU, 3,200 MiB RAM with no swap, 512 MiB executable
tmpfs and 128 PIDs, non-root, no capabilities, no network, no host mounts,
read-only root and a 1,200 s outer limit (45 s for the probe). Limit TBB
to one worker. Only checked JSON crosses to the release build. The
[release sandbox](../README.md#reproduce) retains separate limits.

The link discards unused functions. To avoid pulling in STEP, `Print`,
HTTP logging and wxWidgets it takes only filament limits and the enum
from `Model.hpp`, width/flow helpers, the log recursion guard, mesh edge
IDs and box constructor, `RGB2HSV` and the minimum-purge helper from
their pinned translation units. No substitute preset or slicing algorithm.
The compiler warns about the fallback reference in `Config.cpp:1965` and
deprecated OpenSSL MD5 calls in `utils.cpp`. Do not use those as checks.

Both `Print.cpp` and `Format/bbs_3mf.cpp` reach `Model.hpp` →
`Format/STEP.hpp` → missing `XCAFDoc_DocumentTool.hxx` with these inputs.
The [full upstream build][deps] requires OpenCASCADE even without a GUI.
Separate STEP or pin and review the necessary dependency closure before
extending the link. Remove the extractions as their owning units become
buildable. Preserve [licenses, ancestry and notices](../README.md#provenance-and-outstanding-review),
including Boost, libigl, Eigen, Clipper and corresponding source. No
distribution review, WASM build or qualification is implied.

[source]: https://github.com/bambulab/BambuStudio/tree/7aff212e8ab491fb29065973e65de5e5fe0918b8
[loader]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PresetBundle.cpp#L6771-L7139
[full]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PresetBundle.cpp#L5122-L5448
[purge]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L4494-L4599
[planes]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintObjectSlice.cpp#L200-L215
[rack]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L7614-L7637
[writer]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Format/bbs_3mf.cpp#L8545-L8552
[split]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintConfig.cpp#L1674-L1700
[tool]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode/GCodeProcessor.cpp#L6032-L6053
[deps]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/CMakeLists.txt#L721-L751
