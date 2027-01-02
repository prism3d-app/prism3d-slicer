# Bambu Studio: isolated H3C sliced-3MF experiment

The pinned, prebuilt release control is the active slice reference. The
separate stock writer check below exercises archive I/O but does not slice.
The modified source core, observer and factory comparison are historical evidence at
[`7e49db8`](https://github.com/prism3d-app/prism3d-slicer/tree/7e49db848a368215da8c3c1420199f265ba12d2c/engines/bambu-studio).
The release uses source resources, not a downstream kernel build.

**Blocked for production.** This is a native comparison port for
[#23](https://github.com/prism3d-app/prism3d-slicer/issues/23), not a
browser build, upload service or authorized printer output. The release
CLI runs without a display, installed application, account or network
plugin. It still links GUI libraries. The [ARM64 source core](core/README.md)
resolves the BBL factory presets, validates the synthetic plates and writes
G-code and sliced 3MF without those libraries. Ordered commands match the
release for P1S and H3C single, **not** the two-material H3C plate. Both
paths log the H3C `T65535` error. Only the release imports and retargets
the P1S archive. A protocol binding for the standalone source path and a
qualified browser artifact for [#12](https://github.com/prism3d-app/prism3d-slicer/issues/12)
are outstanding. Never run this on a user's project.

## Stock WASM writer and archive I/O

```sh
sh tools/ci/replay-engine.sh bambu-stock-3mf
```

This check compiles the pinned Bambu Studio v02.09.02.65
`Format/bbs_3mf.cpp`, `Model.cpp`, and `Format/STEP.cpp` with Emscripten
6.0.10. It merges their objects and the upstream miniz objects with the
relocatable linker, checking for the stock writer and model backup
definitions. The source tree is read-only; the version header is
generated separately. OpenCascade and oneTBB contribute headers only to
that relocatable object.
No historical backup, position, or settings replacements are applied.

A separate small WASM executable uses Bambu Studio's stock miniz wrapper
to write, reopen, and read one ZIP member in private MEMFS. It runs without
networking, checks the member bytes, removes the ZIP, and confirms that
reopening the removed file fails. It does not call the 3MF writer or the
backup manager.

A second WASM executable runs Bambu Studio's unmodified `Thread.cpp`
startup, joins a worker created through the stock Boost.Thread helper,
and checks that Boost.Filesystem can create and remove a private directory
from that worker. The pinned oneTBB v2021.5.0 build refuses the same
x86-specific flags as the Prusa control; the isolated runtime uses the
unmodified v2023.3.0 candidate and Bambu's pinned Boost 1.84.0.
The build requires the linker to refuse the missing POSIX naming calls
without the two WASM-only wrappers. The wrappers return `ENOTSUP` and
do not replace thread execution or locale setup. Remove them when the
target provides those calls or upstream stops requiring them.

An object digest is build evidence, not a lock for a complete engine. Both
executables run under Node inside the network-disabled build, not Chromium.

### OpenCascade, Bambu STEP, and model backup replay

```sh
sh tools/ci/replay-engine.sh bambu-stock-cad
```

This separate, slower build compiles Bambu's pinned OpenCascade 7.6.0 and
FreeType 2.12.1 sources to WASM. It selects the STEP/XCAF and meshing
toolkits and their transitive dependencies, without OpenGL or a desktop
executable. The XCAF dependency on `TKService` is built with FreeType
instead of applying Bambu's OpenCascade patch. Neither dependency source
is edited.

Emscripten 6.0.10's legacy WASM exception mode emitted an invalid branch
table in `ShapeUpgrade_ShapeDivide::Perform`; both Binaryen and Node
rejected it. Standardized WASM exceptions instead crashed Clang in
`BRepCheck_ParallelAnalyzer::operator()` with both Emscripten 6.0.10 and
7.0.5. The standalone replay uses Emscripten's JavaScript-backed C++
exceptions and `setjmp`/`longjmp` instead. It does not change the
exception mode of the existing Bambu WASM objects or show that these
CAD libraries can link into that build. Recheck native WASM exception
handling on the next toolchain update using the same round trip.

Two Node/WASM executables use the same generated STEP box. The dependency
probe calls `STEPCAFControl_Reader` directly and requires six faces and
twelve triangles. The Bambu probe loads the file on Bambu's stock Boost
worker and requires twelve triangles through `Step::get_triangle_num`.
It also checks that the reader refuses a malformed file. Both probes
remove their private test files.

The Bambu probe links the stock STEP, logging, and path utilities against
OpenCascade and Boost 1.84.0 using the same exception mode. Building
Boost.Log pulls in Boost.Context through Asio, whose default i386 assembly
fails on wasm32. This replay selects Boost's existing `ucontext` build
option; the probe does not use its context-switching API. Remove the
override if upstream's default builds the same dependency set for WASM.

A third Node/WASM executable links Bambu's stock model and backup manager
with the same exception mode, the upstream oneTBB candidate, and Bambu's
pinned Qhull 8.0.1. It checks that the worker posts and delivers an explicit
backup request. A `Model` then creates `3D/Objects`, `Metadata`, and `lock.txt`
in its private backup directory. Adding the first instance of a 2 × 3 × 5 mm
box queues Bambu's stock mesh writer. The probe copies the resulting ZIP
out of MEMFS for an independent Python check of its member CRC, dimensions,
eight vertices, and twelve triangles. After destroying the model, the
probe drains the worker's queued cleanup and requires the private backup
directory to disappear before the deadline.

The same fixture calls `store_bbs_3mf` on that populated model. It uses
the reference harness's catalog resolver and pinned profile input digest,
then loads the H3C 0.4 mm machine, process, and PLA presets with Bambu's
stock JSON loader. The replay reports unrecognized keys and does not
substitute unsupported values. Python checks the project ZIP's CRCs,
plate-to-mesh links, thumbnails, preset identities, selected options,
and absence of G-code. A canceled second export must leave neither a
final archive nor a temporary file.

Initialize the dynamic config with `apply(FullPrintConfig::defaults())`,
as `PresetBundle` does. The direct `full_print_config()` clone path
timed out while serializing `cooling_slowdown_logic`; `apply()` creates
enum options through the stock definitions, including their key maps.
The replay verifies serialization without changing upstream values or code.

The project link uses Bambu's pinned OpenSSL for the writer's digest API.
The WASM build disables OpenSSL's Linux AF_ALG engine because it requires
kernel headers unavailable to this target.

`LocalesUtils.cpp` receives a compile-only `<sstream>` include because it
uses `std::stringstream` without including its definition; remove the flag
when the upstream source includes it. This is a project-settings export
check, not native CLI slice normalization or settings parity.

### Stock H3C mesh contours

```sh
sh tools/ci/replay-engine.sh bambu-stock-contours
```

This Node/WASM replay loads the same pinned H3C presets and asks Bambu's
stock layer scheduler and `slice_mesh_ex` to section an 8 × 8 × 1 mm box.
It requires five planes, one hole-free 64 mm² contour on each, and
propagation of the stock slicer's cancellation callback. All geometry
and Clipper code comes from the pinned, unmodified source.

The contours are raw mesh intersections, not extrusion paths. This replay
does not produce G-code or a sliced 3MF.

### Stock H3C sliced 3MF

```sh
sh tools/ci/replay-engine.sh bambu-stock-slice
sh tools/ci/replay-engine.sh bambu-stock-chromium
```

Both offline WASM replays run stock `Print::apply`, validation,
`Print::process`, `export_gcode`, and `store_bbs_3mf` on one placed
8 × 8 × 1 mm box. An independent ZIP and XML check requires five layer
changes, PLA extrusion, and the exact generated G-code bytes in
`Metadata/plate_1.gcode`, linked to the H3C plate. The real processor's
`Invalid T command (T65535)` diagnostic is not filtered.

The Chromium replay links the same stock objects and runs the same fixture
as Node. After the fixed job exits, the host reads both bounded captures
from MEMFS and passes them to the same archive verifier. Playwright serves
only the built module and runner on a cross-origin-isolated test origin,
without network access or service workers. Install the repository's
locked Bun dependencies before running the Chromium replay.

The build links the pinned PNG/zlib, Qhull, libnoise, CGAL/GMP/MPFR,
vendored tessellation and Clipper sources, and the TBB WASM candidate. It
uses GMP's portable build and the GNU platform recognizer from the pinned
GMP source for MPFR's configure step. Clang needs the existing
`ExPolygon.hpp` definition when compiling `LineSegmentation.cpp` and
accepts the pinned Boost QVM syntax with a compatibility flag for the two
units using it. No upstream source or slicer arithmetic is changed.
The replay gives the stock worker-startup barrier a two-slot TBB arena
with a matching worker cap, rather than replacing the barrier.

The replays produce a sliced artifact in Node and offline Chromium on
AMD64. They do not establish native-command parity, ARM64 behavior, or
printer qualification.

### Packed SDK H3C fixture

```sh
sh tools/ci/replay-engine.sh bambu-packed-sdk
```

The offline Chromium consumer is bundled against the installed public SDK
tarball. It describes and validates one H3C/0.4 mm/PLA fixture, then
dispatches the saved recipe and mesh bytes through the SDK's disposable
worker. The worker uses the shared Slic3r job unpacker and checks the
placement; the stock WASM fixture checks every incoming mesh coordinate
against its generated box. Other geometry, tools, settings, and formats
are not exposed.

The replay checks refusal of a switched format, changed placement and
changed mesh, followed by cancellation and a successful retry. It verifies
the recipe digest, archive digest and saved placement, then compares the
archived toolpath with the standalone Chromium run of the same build.
The known `T65535` diagnostic stays visible.
This is a fixed adapter fixture, not general Bambu support or a native
parity result.

#### Factory configuration for the slice

The slice fixture uses Bambu's `PresetBundle` system loader,
`NozzleInventory`, and `full_config_secure()` instead of overlaying
resolved JSON on defaults. The build verifies the same BBL JSON and
text resource inventory as the native replay, then embeds only those
files in the WASM artifact. The adapter loads 2,576 presets with forward
substitution disabled, selects the compatible H3C factory defaults and
sets Cool Plate and one Basic PLA with no flush transitions. It uses the
CLI's dense slot indices with no AMS nozzle assignment. No user
preferences, device history, desktop code, or network plugin are used.

The archive check verifies all nine factory nozzle entries against
the pinned machine preset, along with their diameters, volume types,
and zero flush volume. The smaller CAD and contour replays still use
the JSON overlay and report its unrecognized keys.

In a settings-only comparison, the ordered WASM commands were unchanged
from the overlay baseline. Comparing the stock [G-code config blocks][native-gcode-settings]
reduced the difference from 95 keys to 20 (six changed values, three
CLI-only keys, eleven WASM-only). The factory rack, flush matrix, and
Standard/TPU285 process rows now agree in that block. The factory
inventory still reports `Hybrid` where the CLI reports `Standard`;
drying options and additional exported fields also differ.
This isolates configuration drift without explaining the remaining
infill and travel order.

### H3C native comparison

```sh
sh tools/ci/replay-engine.sh bambu-h3c-native-comparison
```

**No-go for this single-part candidate.** This AMD64 replay compares the
packed SDK in offline Chromium with the pinned native `02.09.02.65` CLI,
not the retired source core. The CLI loads the same pinned preset inputs
and a separately pinned STL of the SDK mesh, with arrangement and
orientation disabled. This case requests the SDK fixture's Cool Plate and
green Basic PLA; it does not reuse the older Textured PEI/black comparison.
The replay composes the component and build translations in both 3MFs:
both boxes occupy `(128, 132, 0)` to `(136, 140, 1)` mm.

- Both outputs use plate 1, PLA `GFA00`, nozzle 0 and five 0.2 mm layers.
  Both report an estimate of 463 s and `0.11 g` for the used filament.
- The [original comparison](https://github.com/prism3d-app/prism3d-slicer/pull/250)
  differed on two `G29` probe extents (`I8 J8` vs `I8.00001 J8.00001`).
  The [STL loader][native-stl] passes already-placed vertices to `Model`.
  Applying the fixture translation before Bambu centers the volume
  removes both differences without changing world placement or kernel
  code. The verifier checks the composed placement rather than requiring
  it to reside in the 3MF build item's transform.
- **81 of 965 ordered commands still differ.** The first remaining
  difference is command 410, the layer-one `G3` lift before bottom
  infill. Travel and ordered infill still differ on layers 1 and 4;
  layers 2 and 5 also contain differences. The comparison ignores
  comments and outer whitespace only, with no numeric tolerance.
- Saved settings still differ: seven shared keys have different values,
  four keys are CLI-only, and ten are WASM-only.
  The 3MF assignment sequence is `[0]` versus `[]` for
  `optimal_assignment`. The shared `T65535` diagnostic remains visible.
- In a local CLI-only check, explicitly requesting one Standard nozzle
  instead of the [nine-slot rack][native-rack] changed the config but not
  the 965 ordered commands. Rack count alone does not explain the path
  differences.

#### Infill path diagnostic

The replay compares the entry point and every straight extruding XY move
in the box's bottom and internal-solid infill runs. It checks exact
identity or reflection across either diagonal through the box center,
and records relative extrusion separately. It does not reflect the
actual output or alter the command comparison.

| Layer Z (mm) | Infill moves | Browser XY relative to native | Relative E |
| --- | ---: | --- | --- |
| 0.2 | 25 | Exact antidiagonal reflection | First and last values swapped (`0.05782`, `0.05783`); same total |
| 0.4 | 44 | Identical | Identical, despite differences elsewhere in the layer |
| 0.6 | 44 | Identical | Identical |
| 0.8 | 44 | Exact diagonal reflection | Identical on all moves |

Both files select `monotonic` for the bottom and `zig-zag` for internal
solid infill. Bambu's [monotonic planner][monotonic-route] chooses an
initial region and orientation with two successive standard-library
random operations. An isolated one-region control with default-seeded
`std::mt19937_64`, `std::uniform_int_distribution<>(0, 0)(rng)` and
`rng() > rng.max()/2` selected region zero on both toolchains. GCC
14.3.0 consumed a draw in the distribution and returned a false
orientation bit; Emscripten 6.0.10 did not and returned true. This shows
a possible source of a bottom-path orientation difference, not which
regions or draws the shipped CLI actually used. The zig-zag layer takes
the separate [graph traversal][zigzag-route] and the exporter
[chains infill before traveling to its first point][infill-export].
The comparison does not yet locate where the layer-four route diverges.

The replay still exits nonzero for a mismatch. No ARM64, representative
resource, or printer qualification is implied.

[native-stl]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Format/STL.cpp#L17-L39
[native-gcode-settings]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode.cpp#L2715-L2752
[native-rack]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L7614-L7637
[monotonic-route]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Fill/FillRectilinear.cpp#L2497-L2505
[zigzag-route]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Fill/FillRectilinear.cpp#L1426-L1497
[infill-export]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode.cpp#L6883-L6909

## Reproduce

From the repository root, with Bun 1.4.4, Python 3.11+, curl, and local
Docker BuildKit with Linux amd64 execution (tested via translation on
ARM64):

```sh
bun install --frozen-lockfile --ignore-scripts
bunx tsc --noEmit -p engines/bambu-studio
bun test engines/bambu-studio/repeat.test.ts
python3 -B -m unittest discover -s tools/ci/tests -p 'bambu*_test.py'
sh engines/bambu-studio/run.sh
```

Use `run.sh` without arguments for the older release controls; the H3C
comparison above invokes its internal fixed-fixture mode. It downloads pinned public inputs unless
`BAMBU_INPUTS` names a directory containing `source.tgz` and `b.AppImage`.
Both paths verify the same pinned
bytes inside the build before extracting them. The release
requires the pinned artifacts in the [recipe](Dockerfile), including the
signed Ubuntu snapshot and GCC 14.3.0. Each scenario gets a fresh offline
container, no host mounts, a read-only root, no capabilities, UID 65534,
2 GiB memory, 128 tasks, a 64 MiB private no-exec scratch filesystem and
a 60 s deadline (25 s per CLI call). The local driver returns only reports
and recipe/output identities to the terminal. ZIP bytes stay in memory
on the test host. An exit of zero reproduces **blocked** evidence, not
permission to print. A changed command stream, unknown log line, partial
export or timeout fails the replay.

### Release pair repeatability

The [consumer](consumer.ts) prepares one original-profile pair and
[launches it three times](repeat.ts), serially in fresh containers with
the same image, plate bytes, single-CPU affinity policy and per-launch
limits. This is separate from the adapter's replay of a *saved* ZIP.
Single and retarget run once. No repeat count or retry-until-success
option. A command refusal still produces no archive. Collect the remaining
observations, then exit nonzero even if a later launch
matches or all three rejected streams agree. Other errors, including
timeouts and missing evidence, stop immediately.

`H3C pair repeat` records the variant, sample, full command and canonical
settings digests and whether the stream was rejected. `sameCommands` and
`sameSettings` compare with sample 1, **not** with a reference; drift
also fails the series. `versusFirst` and `versusReviewed` compare against
sample 1 and the [observed release fields](reviewed.ts) respectively.
Each is null without matching settings and aligned extrusion anchors.
Both report changed approaches, the first divergent waypoint and its
`nextXYE`, ordered heater changes and residual digest agreement. Event
and waypoint indices are one-based. Heater comparison ignores command
renumbering: compare the preceding extrusion count (`afterXYE`), filament,
target, phase and wait flag. The first difference shows both events,
with null for a missing side. Later unequal ordinals need not be independent
changes after an insertion or deletion. Missing heater detail is null.
These projections are diagnostics only, never command acceptance tests.

Keep `reference` (native amd64, `bambu-release`) separate from the
historical `comparison` and `factory` observations.
See the [native series and controlled route experiment](core/README.md#native-series-equal-counts-different-approaches).
Three matches cannot establish determinism or qualify the result.

## What the adapter binds

The [test consumer](consumer.ts) uses the actual public protocol-1
`validate` and `slice` operations with one fixed resolved selection per
case. The only supported parts are the generated 8 × 8 × 1 mm boxes.
Both slots map to tool 0. There are no caller-supplied settings, AMS
assignments, scripts or files. The test identity binds the local image,
fixture, source and profile pins. It is not a signed package manifest.

The [release binding](binding.cpp) uses the default [Slic3r adapter SDK](../../families/slic3r/README.md)
and millimetre placement. It stages one binary STL per part and preserves
the ordered material indices separately. The [driver](release.py) verifies
each placed STL digest before invoking the CLI. It converts zero-based
slots to `--load-filament-ids 1,2`; dark Basic PLA and white Matte PLA use
separate BBL filament IDs. No arrangement or orientation. The retarget
test first generates and checks a P1S project, then feeds that exact
archive to the H3C invocation. No stock Orca code or profile is used.

The CLI writes privately to the bounded scratch filesystem. Only after
[inspection](evidence.py) does the adapter stream the exact 3MF through
the 512 KiB bounded writer. Replay the inspected archive in the common
native conformance suite for deterministic exact-limit, refusal,
cancellation, cleanup and retry checks. The suite does not interrupt a
live vendor process or enforce the final byte limit inside the CLI's
ZIP writer. A production port must implement both, not expose this driver.

## Observations

| Case | Model ID | Material order | Predicted time | Weight |
| --- | --- | --- | ---: | ---: |
| Source P1S project | C12 | GFA00 | 416 s | 0.17 g |
| H3C single | N10 | GFA00 | 463 s | 0.11 g |
| H3C two materials | N10 | GFA00, GFA01 | 575 s | 0.60 g |
| P1S project retargeted to H3C | N10 | GFA00 | 463 s | 0.11 g |

- The CLI looks up model IDs under `machine_full`, missing from the
  AppImage. Without the matching model descriptors the 3MF carries an
  empty ID. Stage the verified factory descriptors there, plus the
  resolved source P1S printer and process at their expected paths.
- Retargeting without explicit rack state failed with “No valid nozzle
  found.” Supply the H3C preset's nine positions, including its TPU285
  position. Do not use `--estimate-mode`: it fills every position with
  Standard. The two-material archive reports `filament_maps="1 1"` and
  sequence `1,2,1,2,1,2` with nozzle indices `1,0,1,0,1,0`. This does
  **not** verify physical AMS trays or hardware availability.
- The release reports success and an empty plate warning, but logs
  `Invalid T command (T65535)` for H3C. Its end template contains
  `M620 S65535`, `T65535`, `M621 S65535`. Preserve these bytes and the
  diagnostic; do not reinterpret it as a spool assignment. The release
  also logs the support default and missing display. The archive has no
  rendered preview. `first_layer_time` varied implausibly in probes; do
  not use it for estimates.
- The archive contains variable UUIDs and metadata. Record each raw
  digest separately. Pin ordered executable lines after stripping comments,
  outer whitespace and blank lines. With unrestricted CPU affinity one
  pair run produced 2,772 rather than 2,769 commands, including different
  travel near the tower. Restrict the comparison to one permitted CPU;
  ten exploratory repeats then agreed. That does not explain the difference
  or establish general repeatability. Direct and retargeted H3C commands
  also have different digests; neither result qualifies the other.

## Provenance and outstanding review

- Official [v02.09.02.65](https://github.com/bambulab/BambuStudio/releases/tag/v02.09.02.65),
  Ubuntu 24.04 asset `849596308`, [source commit](https://github.com/bambulab/BambuStudio/tree/7aff212e8ab491fb29065973e65de5e5fe0918b8).
  Verify both archives, the direct ELF, installed packages, and the
  inventory of 131 loader/library entries. Do not execute AppRun or
  install the non-free networking plugin.
- [Profile preparation](presets.py) binds 40 source inputs against the
  release, including BBL catalog `02.09.00.89`, flush data, printer
  metadata and template fragments. Apply parents, ordered includes and
  leaf options. This is an experiment with the pinned explicit values:
  [factory resolution](https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PresetBundle.cpp#L6962-L6986)
  also compares includes to internal defaults. [The comparison](core/README.md)
  found different effective settings even though the command digests agreed.
- Retain the [AGPLv3 license and ancestry](https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/README.md#license),
  Bambu Studio, PrusaSlicer and Slic3r credits, upstream G-code notices
  and dependency notices. The pinned distribution is a comparison input,
  not proof of its compiler, source correspondence, third-party licenses
  or redistribution rights for the presets and templates. Audit the
  actual headless link, provide corresponding sources and required
  relinking materials, and pass the independent qualification suite before
  considering distribution. No upstream binaries or presets are vendored.
