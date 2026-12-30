# U1: Snapmaker Orca 2.4.3 source vs release

**No-go.** The executable blocks match at both placements. The source
G-code processor also reports `1000C001` (level 1,
`bed_temperature_too_high_than_filament`, parameter `0`). The release
`result.json` has an empty plate warning. Do not describe either slice
as warning-free or use stock Orca instead. Keep the [refusal, settings
and source-offer blockers](../README.md).

## Replay

From the repository root, with Python 3.11+, curl, native ARM64 Docker,
BuildKit and amd64 translation:

```sh
sh engines/snapmaker-orca/run.sh --pipeline
python3 -B -m unittest discover -s tools/ci/tests -p 'snapmaker*_test.py'
```

Use `SNAPMAKER_INPUTS` as in the [factory replay](../factory/README.md)
to reuse the three verified downloads. Exit zero requires reproduction
of the differences, including diagnostics. The [runner](../run.sh) builds
one source probe and compares its two outputs in **two fresh** release
containers. The release still receives separate system presets, not a
combined source configuration or a source toolpath to reprocess.
The leaves, flattened settings, flattened slice, factory slice and
export-only exclusion control all still run. The sixth CLI invocation
slices the translated STL with the same system presets. No arrangement,
orientation, repair override or substitution.

## What changed, and where

Both paths read the [same synthetic binary STLs](../../../qualification/snapmaker/prepare.py).
The original is the [frozen plate](../README.md#what-the-same-plate-establishes).
The second translates every vertex by 30 mm in X, SHA-256
`e29c854f4635a1cbbf0d3ff630d7562cd2f7919977bb9ffb4113cd2d36cf2437`.
No stock executable or helper builds these inputs.

| Stage | Observed and checked |
| --- | --- |
| Factory and project | Same four source serializations as `--factory`, 412 presets and no substitutions. Source configuration validation passes. Both release settings exports are identical and still differ from source on [eight keys](../factory/README.md#where-did-the-56-differences-go). |
| [STL](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Format/STL.cpp#L16-L40) and build volume | One instance, 12 facets, X 33–43 or 63–73, Y 27–35, Z 0–3 mm. One printable instance. Release plate 1 reports 12 triangles. |
| [Print::apply](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PrintApply.cpp#L1293-L1297) | One object, extruder 0. Across all 615 source settings only `enable_prime_tower` changes, from `1` to `0`. Both G-code configs say `0`. |
| Validation and process | Temperature compatibility and `Print::validate` pass without warnings on the original bed. No warning callback or path conflict. Fifteen single, hole-free 80 mm² islands per plate, one per layer. Compare internal print Z rounded to the native 1 nm grid with each release layer marker (0.25–3.05 mm); not a motion tolerance. |
| Export | 818 processor move records per source plate, bed match, no outside flag, timelapse code 0. One processor warning each. The CLI does not expose this record count. Compare the emitted commands, not that count, to the release. |

| Placement | Bytes, source / CLI | Depositing X endpoints | Time | Executable block SHA-256, both paths |
| --- | ---: | --- | --- | --- |
| Original | 70,494 / 70,692 | 33.21–42.79 mm | 2m 3s | `ff5c407288283cca4da060c2dec69056808c9c768840eae61014cd2b40848725` |
| Translated | 70,311 / 70,509 | 63.21–72.79 mm | 2m 2s | `7675140c3448d2a33dc88c382826843efc7e1b8375b312a8e924a508d5e4300c` |

The [comparator](../../../qualification/snapmaker/pipeline.py) checks
whole outputs after removing only generator date/time, plus raw block
hashes and parsed fields. Both placements use T0, request auto-feed on
tools 0–3, heat to 65/220 °C, consume an estimated 91.87 mm / 0.27 g and
include 440 positive-E XY endpoints and 229 zero-E XYZ travels among
1,009 layer G1s. The config block still has the five CLI-only rows and
three changed values (multi-color, nozzle type vector, overhang speed).
Count every row, including both forms of `wipe_tower_x` and `wipe_tower_y`.
No claim about printer motion, macro expansion or other materials.

### Diagnostics are not interchangeable

- [GCodeProcessor](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/GCode/GCodeProcessor.cpp#L5319-L5348)
  compares the highest bed temperature against each used filament's
  nonzero vitrification temperature. Here 65 ≥ 45 °C. Both outputs
  contain those settings. The [CLI](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/Snapmaker_Orca.cpp#L5142-L5194)
  reads slicing callbacks **before** exporting. Its empty plate warning
  does not reveal the release processor's internal warning list. We check
  the source list exactly and retain the release missing-color warning
  and exclusion error. Do not change temperatures to make this pass.
- The one-point `0x0` contour produces zero display vertices but does not
  block either box in [layered clearance validation](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Print.cpp#L1433-L1486).
  On a separate source `Print` only, a triangle inside the first box at
  (34,28), (40,28), (34,34) mm produces the expected layer-print collision
  and exclusion message. Never process or export that changed bed. This
  is not the non-overlapping display control or proof that a single point
  is safe.

## Build and limits

The [headless target](CMakeLists.txt) uses the [pinned manufacturer tree
and catalog](../factory/Dockerfile). It compiles intact `PresetBundle.cpp`,
`Flow.cpp`, model, FFF, validation and export units, not the narrow
factory-only adaptations. It links with dead section removal; the 3MF
unit supplies model backup symbols, not a project input. No desktop,
telemetry, network client, device service or post-processing script.
Retire this source selection when an upstream headless STL target exists.
`Print.hpp` is precompiled except where it conflicts with cereal
registration, OCCT/CGAL or the local RGB type. Compiler warnings remain
visible, including deleted defaulted copy constructors, operator
precedence, missing switch cases, numeric conversions and an empty
loop body in tool ordering. Matching output does not resolve them.

The additional Debian snapshot inventory pins Clang/LLD 14, OCCT
headers, CGAL 5.5.1 headers extracted separately from the signed archive
to retain Boost 1.81, GMP, Qhull, libnoise, JPEG and other build inputs.
This is not the publisher's toolchain. Review those libraries and headers,
including CGAL package-specific terms, bundled ADMesh, Clipper, QOI and
the [existing inventory](../README.md#port-and-source-offer-review)
before considering any distribution.

The [build script](../factory/build.sh) runs serial Ninja in the existing
offline, non-root, read-only sandbox (5 GiB memory, 1 GiB tmpfs, two
CPUs, 128 PIDs, 900 s). Verify the ELF and 15-entry loader closure
before the 30 s probe with an 8 MiB file cap. The [probe](slice.cpp)
uses a one-slot TBB arena: [thread initialization](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Thread.cpp#L212-L248)
waits for every slot and timed out with a global cap alone. Export may
use its own arena. Synthetic source settings, stage observations and
G-code cross via temporary JSON and stdin only; the release containers
return summaries. No host mounts or network at execution. No browser
candidate, general loader, publication or enablement.
