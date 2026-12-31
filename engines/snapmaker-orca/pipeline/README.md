# U1: Snapmaker Orca 2.4.3 source vs release

**Historical only.** Commands and build files refer to the
[retired experiments at `7e49db8`, not the current release control](../README.md).

**No-go.** With [CLI project initialization](#cli-project-replay), even
the date-normalized whole files match. The original `--pipeline` control
matches only the executable blocks at both placements. The source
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
sh engines/snapmaker-orca/run.sh --project
bun install --frozen-lockfile --ignore-scripts
bun test engines/snapmaker-orca/wasm/plate.test.mjs
sh engines/snapmaker-orca/run.sh --wasm
python3 -B -m unittest discover -s tools/ci/tests -p 'snapmaker*_test.py'
```

Use `SNAPMAKER_INPUTS` as in the [factory replay](../factory/README.md)
to reuse the three verified downloads. Exit zero requires reproduction
of the differences, including diagnostics. The old runner (`../run.sh`) compares
the source outputs in **two fresh** release containers. The release
still receives separate system presets, not a
combined source configuration or a source toolpath to reprocess.
The leaves, flattened settings, flattened slice, factory slice and
export-only exclusion control all still run. The sixth CLI invocation
slices the translated STL with the same system presets. No arrangement,
orientation, repair override or substitution.

The [first hosted ARM64 run](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52672736067)
stopped on a oneTBB scheduler notice before the first source processor
result. On four available CPUs the library reported a limit of three
workers for a request of five. The [transcript checks](../../../qualification/snapmaker/diagnostics.py)
accepts that exact notice and blank line once at that position on a
four-CPU host. It stays visible on stderr. Other messages, including both
`1000C001` records, are still compared in order.

The [release trace](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52702112994)
showed the same notice after a blank line at the end of a slice, not
during settings export. On four available CPUs only, report that exact
suffix on stderr separately from the CLI messages. Duplicate, changed or
misplaced notices still fail comparison. Settings, loader requests, the
exclusion error, plate warnings and G-code pins remain unchanged.

## CLI project replay

`--project` retains `--pipeline` below, including its pinned ELF and
all eight mismatches. A second ARM64 [probe](project.cpp) starts with
an empty project, **not** `full_config()` or the release export. Both
native implementations receive the same three [hash-checked system
files](../factory/pins.json). The source probes finish **before** the
first release invocation.

The build (`../factory/Dockerfile`) extracts functions and statements from
the pinned [Snapmaker_Orca.cpp](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/Snapmaker_Orca.cpp)
instead of linking the desktop entry point. `defaults.inc` supplies
technology detection and G-code defaults. `load.inc` uses the CLI's
substitution policy, `load_config_file`, `update_full_config` and slot
creation; reject any reported substitution. `finish.inc` retains the
missing-color diagnostic, defaults to FFF, applies the bed override,
normalizes and synchronizes both ways with `FullPrintConfig`. Reject
the GUI flush-volume branch and non-FFF inputs. Replace the excerpts
when upstream provides a headless project initializer.

| Difference vs `full_config()` | What the CLI path does instead |
| --- | --- |
| `inherits_group`, `different_settings_to_system` | Allocate process, filament and printer slots even when empty. |
| `compatible_printers_condition`, `compatible_machine_expression_group`, `compatible_process_expression_group` | Keep the process condition. The one-system-filament mapping (lines 2654–2761) places its conditions into the two groups at indices 1 and 0. |
| `filament_multi_colors` | No project color alignment. Use the FFF default, not a color copied from the PLA. |
| `nozzle_volume_type` | Keep the deserialized machine vector, without the later singleton project overlay. |
| `overhang_totally_speed` | Legacy handling drops it on file load; the FFF default supplies a singleton. |

The [comparison](../../../qualification/snapmaker/project.py) requires
byte equality of the entire **38,996-byte, 620-key** export (SHA-256
`8410ba5db6a9eeb875876a2a5019aa51e3a6a3b0e742d93bbed87888bb622313`).
No patching, exclusions or vector expansion in the comparator. Recheck
the complete applied config, stages and warnings below. Both toolpaths
match every parsed field and whole-file hash after removing only the
generator date/time:

| Placement | Bytes each | Source and CLI normalized SHA-256 |
| --- | ---: | --- |
| Original | 70,692 | `26840b28e56c2ccdb72bb5baad84a50abbd0264d2ccee75bca1a8c6146f53b2c` |
| Translated | 70,509 | `3ffc6c9a92265c83042f1259f5758238b61cc4e2f0ee609c58d8b4dd136b8ced` |

This mode caches the serial Ninja compilation in offline, non-root
BuildKit steps and relinks with the new entry point. Both executables
and loader inventories are verified before use in the offline probe
container (64 MiB no-exec scratch). The separate release sandbox is
unchanged. This is not a general CLI parser or a release attestation.

## Browser mesh stage

`--wasm` runs `--project` first. The [ARM64 reference](slice.cpp)
reloads the two verified STLs through `TriangleMesh::ReadSTLFile`
and runs the manufacturer's multi-plane `slice_mesh` at each `Layer::slice_z`
from `Print` (float32, 0.125 to 2.95 mm, **not** the print Z markers).
The offline Chromium comparison (`../wasm/browser.mjs`) pins the native
records, passes only vertices, indices and planes to each control worker (`../wasm/worker.mjs`)
and checks every signed XY coordinate in order, including collinear
intersections. No ring rotation, sorting or tolerance.

| Placement | Native and WASM ring words SHA-256 (little-endian int32, point count then XY pairs per plane) |
| --- | --- |
| Original | `dabbd50f5e50cd94c77d3d71cc0bc850d12c25cd4ae9cd84b94f31d3ec5eba95` |
| Translated | `fdeeacae4a0a26fb7ec3e6827905f88427403c07516a031fa633f03ad03c81d2` |

Both matched all 15 rings in Chromium 161.0.8219.4 in [#94](https://github.com/prism3d-app/prism3d-slicer/pull/94). Bad digest,
truncation and out-of-range vertex index fail before the valid retries;
five disposable workers in this control. The [203,517-byte module](../wasm/mesh.sha256)
has fixed 16 MiB memory, 1 MiB stack and a fixture-only bounded
[input/output buffer](../wasm/mesh.cpp). The host supplies an empty
environment and bounded stderr, checks the `slice_mesh` debug message
and rejects descriptor reads, seeks, closes and other imports. Network
is disabled; Playwright fulfills only the test page, worker, local
plate helper and module.

The cross-build (`../wasm/Dockerfile`) uses pinned Emscripten and the
same Snapmaker tree and Debian headers. It compiles `TriangleMeshSlicer.cpp`
with serial ranges, standard locks and allocation, routes Boost logging
to stderr, omits an unused OpenSSL include and takes just the edge-index
functions from `TriangleMesh.cpp` to avoid STEP/OCCT. Retire these
adaptations with upstream headless support. Retain manufacturer, Clipper,
Boost, Eigen, cereal, Emscripten, musl and LLVM notices for review. This
is **only** raw mesh slicing. Native supplies repair and scheduling to
this control.

## Raw STL and layer metadata

`--wasm` also starts a fresh worker for each **raw binary STL**. It
receives the placement name, 684 bytes encoded as base64 and only the
two height strings from the CLI-matched project, not native vertices,
indices, planes, layer results or G-code. The [fixture helper](../wasm/plate.mjs)
requires the exact STL digest for that placement. These closed boxes
allow indexing in first-encounter order without a repair step. This
is not a replacement for ADMesh on other inputs.

1. For this fixed-height, no-raft case, use the first layer (0.25 mm)
   then 0.2 mm steps while the midpoint is below the STL top, as in
   [Slicing.cpp](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Slicing.cpp#L747-L805).
   Keep integer nanometres for print Z; round **only the midplanes**
   to float32. The last cut is at 2.95 mm, but the last print Z is
   3.05 mm. Check all 75 input words and every ordered output word
   against the control using the same pinned WASM.
2. Compute signed areas from the counted rings, including collinear
   points. Compare every `(zNm, areaNm2)` to the native `Print` islands.
   Emit only the three comment lines `;LAYER_CHANGE`, `;Z:` and
   `;HEIGHT:` for each layer and compare them byte for byte, including
   LF, with the [manufacturer export](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/GCode.cpp#L5391-L5403).
   The host extracts these from the source executable block already
   compared with the release. No motion commands enter the worker.
3. Require refusal of a placement swap and a changed first height,
   recovery on the valid inputs, and nine worker closures including
   the five controls. Keep the same module, sandbox and time limits.

The [Bun tests](../wasm/plate.test.mjs) check both input digests and
exercise synthetic ring mutations without Docker. They do **not** prove
the Chromium checks passed. The extra processing and comment formatting
are fixture-specific JavaScript, not a port of `Print` or `GCode`.
Browser preset resolution, general repair and scheduling, toolpaths,
executable export, diagnostics and estimates remain open. Still **no-go**.

## Original `--pipeline` control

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

The headless target (`CMakeLists.txt`) uses the pinned manufacturer tree
and catalog (`../factory/Dockerfile`). It compiles intact `PresetBundle.cpp`,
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

The build script (`../factory/build.sh`) runs serial Ninja in the existing
offline, non-root, read-only sandbox (5 GiB memory, 1 GiB tmpfs, two
CPUs, 128 PIDs, 900 s). Verify the ELF and 15-entry loader closure
before the 30 s probe with an 8 MiB file cap. The [probe](slice.cpp)
uses a one-slot TBB arena: [thread initialization](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Thread.cpp#L212-L248)
waits for every slot and timed out with a global cap alone. Export may
use its own arena. Synthetic source settings, stage observations and
G-code cross via temporary JSON and stdin only; the release containers
return summaries. No host mounts or network at execution. No browser
candidate, general loader, publication or enablement.
