# Stock OrcaSlicer 2.5.5 through the plate SDK

**No-go for enabling, distributing or printing.** This is a source-built
serial wasm32 candidate for [#22](https://github.com/prism3d-app/prism3d-slicer/issues/22),
not an approved package. It has a new entry point, worker and artifact
identity. Neither the [frozen smoke bridge](../orca/browser.cpp) nor the
[#78 diagnostic worker](../../tools/ci/orca_cli/channel/results.md) is
called to slice a plate. The application and its native executor are not
required. Snapmaker here is a **printer vendor in stock Orca**, not the
Snapmaker Orca distribution.

## Reproduce

From the root with Bun 1.4.4, Python 3.11+, native Linux ARM64 Docker
with BuildKit, cgroup v2 and `shasum`:

```sh
bun install --frozen-lockfile --ignore-scripts
bun test engines/orca-adapter
python3 -B -m unittest tools.ci.tests.orca_plate_test
docker pull mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
sh engines/orca-adapter/verify.sh
```

For the independent comparison, run the following **instead of** the last
line. It also needs the [existing ARM64 CLI launcher prerequisites](../../tools/ci/orca_cli/README.md#reproduce-locally),
including a local Prism3D Git checkout containing `e3ac339c`. This checks
both references via the [#7 gate](../../qualification/comparisons/README.md),
not a second invocation of the SDK as the native oracle.

```sh
sh engines/orca-adapter/verify.sh /path/to/prism3d > target/orca-plate-report.json
```

Exit zero means the **blocked** evidence reproduced. Inspect `noGo`,
`refusals`, `jobs` and (with the app checkout) `u1.comparisons` and
`u1.blocked`. Unknown drift or a missing capture fails the command.
Only generated geometry enters the browser and native tests. Keep the
JSON and the launcher's `target/orca-cli.*` local. No live hardware,
printer credentials, uploaded assets or third-party engine services.

## Boundary

1. [Build](build.sh) from the pinned [#19 inputs](../../docs/orca-wasm-smoke.md),
   layering the reviewed [geometry changes](../../tools/ci/orca_cli/channel/results.md)
   on that core. [The new link](plate.cmake) excludes `browser.cpp`,
   `smoke.cpp` and embind. The [catalog generator](catalog.py) stages
   28 files from the verified source archive and records ordered
   root-to-leaf input hashes. Its projection checks the selected rows;
   only upstream `PresetBundle::resolve_preset_config` supplies the
   actual inherited settings. The canonical U1 ancestors and model must
   still match [the original pins](../orca/u1.sha256); adding other leaves
   changes the two projected indexes, not the prior profiles.
2. The host selects a complete [target row](targets.json), not a cross
   product of names. [select](selection.ts) projects only the bed and
   numeric process `layer_height` (0.10–0.20 mm) to the SDK. Other keys
   are unsupported. The bed has one allowed value per row. Recipes bind
   catalog, build, native selections, ordered slots, placement, settings,
   overrides and input bytes. `validate` checks the protocol and profile
   selection, **not** upstream printability. No profile path or native
   template comes from a document.
3. [The offline consumer](consumer.ts) calls public `createClient`,
   validates then submits the saved recipe, and reads the resulting Blob.
   The [test host](test.worker.ts) supplies a trusted, locally compiled
   module factory to the [shared worker](../../families/slic3r/worker.ts).
   [Artifact locks](artifacts.sha256) are checked before execution.
   A private test-only channel collects the native settings export and
   measurements; it is not an extension to protocol 1. This Emscripten
   host is **not** approved for `serial-v1`, package delivery or app use.
4. [The port](port.ts) accepts at most 16 objects, one solid part each,
   and 2,048 triangles total, counting repeated meshes once per instance.
   Shared mesh handles remain immutable. The SDK keeps the part ID and
   uses the object ID as Orca's STL label. The [binding](binding.hpp)
   uses the default millimetre transform exactly once, reverses winding
   on reflections and refuses floating, outside or partial plates instead
   of silently changing placement. It uses Orca's STL repair path, not
   a general project importer. No modifiers, paint, local overrides,
   variable heights, manual rearrangement, physical spool selection or
   arbitrary tool permutations. A request outside this subset fails;
   there is no fallback.
5. [session.patch](session.patch) splits the pinned Muon CLI bridge into
   invocation-owned setup, `Print::process` and `Print::export_gcode`.
   The session retains the model, print, status sink and job directory
   through export. Keep upstream printer, process, plate and conflict
   checks. Apply the [mixed-slot initialization](../../tools/ci/orca_cli/candidate/results.md)
   before defaults. Single-slot uses Orca's automatic T0 path; for the
   pair assign slot 0 to T0 and slot 1 to T1 (`filament_map=1,2`) and
   set each object's one-based extruder. This does not prove safety on
   other tool areas. Forward validation, slicing **and** processor
   warnings; never infer a clean result from a quiet CLI.
6. The [post-processing hook](../../qualification/resources/probe/postprocess.patch)
   checks final blocks through the shared bounded writer **before**
   `fwrite`. Abort the whole result on a refused write, an exception,
   or a failed cleanup check. Guard [MEMFS growth](../../qualification/resources/probe/worker.mjs)
   separately. Remove the local patches when upstream exposes equivalent
   lifecycle, diagnostics and stream boundaries. The default SDK kills
   the disposable worker on cancellation or deadline, not by sending a
   message that waits behind synchronous WASM. Destructors are not relied
   on after hard termination.

The [shared adapter decision](../../docs/adr/0002-distribution-adapters.md)
is unchanged. Preserve the [source and notice inventory](../../docs/orca-license-review.md)
for OrcaSlicer, Muon3D, PrusaSlicer, Slic3r and dependencies. This adds
modified bridge sources, the generated projection and vendor profiles
to the work still requiring corresponding source, notice, relinking,
template rights and license review. No distribution clearance inferred.

## Observed output, not supported printers

Offline Linux ARM64 Chromium 161.0.8219.4. For each case compare the
complete output twice, replacing **only** the generator timestamp. Raw
hashes varied. Run the shared C++ conformance suite on the same worker
module for each selection and geometry, including zero, half, one-byte
short and exact output limits, revocation, cancellation, cleanup and retry.

| Plate, 0.4 mm nozzle | Layers | G-code bytes | Seconds | Grams |
| --- | ---: | ---: | ---: | ---: |
| U1 box and +30 mm X, each | 15 | 84,070 | 90 | 0.27 |
| U1 channel south | 15 | 140,038 | 143 | 0.86 |
| U1 channel rotated west | 15 | 140,084 | 143 | 0.86 |
| U1 two boxes, Generic PLA and Generic PLA High Speed | 15 | 448,971 | 388 | 1.68 |
| U1 box, layer override 0.10 mm | 28 | 118,106 | 148 | 0.27 |
| A250 box, Snapmaker PLA, High Temp Plate | 14 | 55,304 | 186 | 0.24 |

The four standard U1 cases match the independent Linux release and
same-source native controls for all 790 resolved keys, 740 effective
lines and entire normalized G-code. The [earlier six-layer failure](../../tools/ci/compare_orca_u1_trace/direction.md)
remains a negative control: it required changes to region choice,
crosshatch ordering, project initialization, extrusion width and
intersection rounding, not tolerances. Neither the pair, A250 nor fine
override has an independent native result here. The pair exercised two
PLA presets, a prime tower and 15 changes, not dissimilar polymers.

**All eight gate rows are blocked.** `GCodeProcessor::update_slice_warnings`
reports `1000C001` on U1: the highest bed temperature (55 °C) reaches
the filament's `temperature_vitrification` (45 °C). The older bridge
forwarded these warnings only for Bambu printers. The CLI receipt and
native validation channels don't report it; the adapter preserves it
with its slot parameters rather than silently passing the comparison.
No warning appeared for A250. Evaluate message applicability separately
before offering a user-facing warning or claiming equivalence.

The runner checks 15 refusals/interruption cases, including a partial
plate, stale recipe, unsupported hooks, wrong worker, bad tool, deadline
independent cancellation during processing, an output one byte too small
and subsequent exact-size recovery. The [nine-knurl mesh](../../qualification/resources/README.md)
exceeds the 73,728-byte triangle input budget at **both** heights; both
refuse before a worker is loaded. This does not claim a 700-layer slice.
The worker starts at 256 MiB, caps WASM at 512 MiB, cumulative logical
scratch growth at 8 MiB and final output at 512 KiB. The full suite
closed 23 workers. A 2 GiB test container crashed during repeated jobs;
the 4 GiB replay completed with no cgroup OOM events. Its peak includes
the browser, Playwright and conformance retries, not just a slice.
These observations do not constitute resource qualification. Keep
[#1602](https://github.com/prism3d-app/prism3d/issues/1602) blocked.
