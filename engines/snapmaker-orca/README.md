# Snapmaker Orca 2.4.3 on the U1: no-go

[Issue #26](https://github.com/prism3d-app/prism3d-slicer/issues/26) now has
[repeatable native output](native.json) from the **Snapmaker Linux x86-64
release CLI**, not a qualified reference. [Snapmaker's source loader](factory/README.md)
confirms **Klipper**, not the raw leaf export's Marlin. [CLI project
initialization](pipeline/README.md#cli-project-replay) resolves the eight
`full_config()` differences: source and release now agree on every
exported byte and on date-normalized G-code at both placements. Source
still reports a bed-temperature warning absent from the CLI plate result,
and the release still logs an exclusion error. Keep
[#28](https://github.com/prism3d-app/prism3d-slicer/issues/28) blocked.
The stock comparison ran and failed independently. Differences *between*
distributions are informational ([SLC-0002](../../docs/adr/0002-distribution-adapters.md),
[SLC-0003](../../docs/adr/0003-native-reference.md)).

| Distribution, target and output | Evidence | Decision |
| --- | --- | --- |
| `snapmaker-orca` 2.4.3, Linux x86-64 under translation on ARM64, U1 0.4 mm, one PLA, Textured PEI, G-code | Two offline runs of the direct release ELF. Factory presets change metadata but not executable bytes vs the flattened control. | **No-go** for qualification: exclusion handling and build provenance. |
| Same selection, ARM64 source vs factory-fed x86-64 release | Original and translated STLs, 15 layers each. Eight differences with `full_config()`, zero with CLI initialization. Only the tower changes at source `Print::apply`. | **No-go**: source processor warning `1000C001` (65 °C bed vs 45 °C PLA vitrification), CLI plate warning empty. |
| Same selection, Linux ARM64 Flatpak | Source, packaged inputs and geometry checked. No execution, settings export or toolpath. | **No-go**. Do not launch the desktop bundle. |
| Same Snapmaker fixtures, serial wasm32 in offline Chromium 161.0.8219.4 | [Mesh control](pipeline/README.md#browser-mesh-stage) matched all 30 native rings using native meshes and slice planes. [Raw STL replay](pipeline/README.md#raw-stl-and-layer-metadata) adds independent indexing, scheduling and layer metadata checks. | **No-go**; no browser settings resolution, `Print`, executable G-code, warnings, estimates or resource qualification. |
| Separate [classic walls candidate](walls/README.md), same boxes | [Hosted ARM64 replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52756268081/job/163285417099) matched 29 ordered pre-seam wall paths per placement against native `Print`. [Fill boundaries](fill/README.md) are a separate experiment. | **No-go**. Not full browser `Print`, export or native parity. |
| Same boxes, [exterior infill](scan/README.md) | [The fill run](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52768825146/job/163328053468) matched both masks on all 30 layers. The separate scan comparison starts with native-classified first and last surfaces. | **No-go**. Not browser classification, internal infill or G-code. |
| `orca` 2.5.5, same plate, Linux ARM64 vs serial wasm32 in offline Chromium 161.0.8219.4 | Frozen helper and worker both sliced. Effective config matches; six layers differ. | **No-go** for this worker. The helper is a test control, not an approved engine. |
| Other nozzles, beds, tools, transitions, multicolor, sliced 3MF or other runtimes | Not exercised here. | Unsupported; no extrapolation. |

On reopen: “Snapmaker Orca 2.4.3 for this U1 is unavailable. Your plate
and settings are unchanged.” Use [exact recipe lookup](../../docs/recipe-identity.md)
with no available selection, not a stock one. Keep the original native
settings, pins, overrides and plate editable; only an explicit switch
can create a new recipe after revalidation. Never relabel a previous
result, upload the plate or use another executor. The report is read-only;
it neither creates a production recipe nor handles user files.

## What the same plate establishes

Use the [synthetic box](../orca/native/reference.cpp), `original.stl`,
684 bytes, SHA-256 `6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3`.
No arrangement or orientation: X 33–43, Y 27–35, Z 0–3 mm. The
[baseline](../../qualification/snapmaker/baseline.py) checks every vertex
against each preset's rectangle (X 0.5–270.5, Y 1–271, height 270.05 mm),
not an imported project or a bed illustration. Both select Textured PEI
Plate, Klipper, four 0.4 mm nozzles with zero XY offsets, one
`Generic PLA @U1 0.4 nozzle`, requested tool 0. No tool swap is implied.

| Explicit inputs or output | Snapmaker Orca | Stock OrcaSlicer |
| --- | --- | --- |
| `Snapmaker U1 (0.4 nozzle)` catalog | `02.03.09.00` ([17 pins](u1.sha256)) | `02.04.00.25` plus OrcaFilamentLibrary `02.04.00.36` ([15 pins](../orca/u1.sha256)) |
| Default process before ` @Snapmaker U1 (0.4 nozzle)` | `0.20mm Standard` | `0.20 Standard` |
| Machine / process / filament setting IDs | `SM_U1` / `GP004` / `GFSL991` | `UeTP4RqAd7xAMHVE` / `XR5r9SuWmSag5Qjo` / `Uilm8oVmZzyxE3ba` |
| PLA parents, leaf first omitted | `Generic PLA @U1 base` → `fdm_filament_pla_category` → `fdm_filament_common` | `Generic PLA @System` → `fdm_filament_pla` → `fdm_filament_common` in the stock library |
| Initial and subsequent bed / nozzle inputs | 65 / 220 °C | 55 / 220 °C |
| Observed generator | `Snapmaker Orca 2.4.3` ([source][generator], x86-64 CLI) | `OrcaSlicer 2.5.5` (ARM64 helper) |
| Tool selections, effective tower and estimates | T0, tower off, 15 layers, 91.87 mm / 0.27 g, 2m 3s | T0, tower off, 15 layers, 91.97 mm / 0.27 g, 1m 30s |

Both process inputs enable a prime tower. The checker follows only each
locked catalog's listed paths and parent names, applying explicit child
values last. It does **not** implement either engine's normalization,
compatibility rules, template language or plate mapping. Machine start,
end and tool-change templates differ, as do both filament templates;
before/after layer and pause agree. Compare SHA-256 of UTF-8 strings after
JSON decoding only: Snapmaker's change and end strings still contain
literal `\n` sequences. Do not rewrite them or infer emitted commands.

The stock helper export matches the selected fields and all eight strings
(two nozzle-temperature entries for the two stock extruder variants).
This is **not** a release CLI match: [three project vectors differ](../../tools/ci/orca_cli/README.md).
The [existing comparator](../../tools/ci/compare_orca_u1.md) checks stock
against stock only: 1,252 layer moves each, first command difference at
zero-based index 107, feed 2719 vs 2720 mm/min; XYZ differences on layers
1, 2, 3, 11, 12, 13. No tolerance. Matching estimates do not clear this.

## Snapmaker CLI: what reproduced

The [fixture builder](../../qualification/snapmaker/prepare.py) writes
the same pinned box without running stock. The [capture](../../qualification/snapmaker/capture.py)
runs three separate processes with fresh data directories, one-based
filament ID 1, no color override and no arrangement or orientation:

1. Export settings from the three packaged **leaves** only. The native
   JSON has 606 keys. It is not a factory-resolved preset.
2. Export from the same leaves **overlaid on their pinned parents**.
   The native JSON has 607 keys. Across the union, 56 differ, including
   Marlin → Klipper, single-extruder multi-material on → off, default
   acceleration 500 → 10,000 and tower off → on. This is a control for
   missing inheritance, not independent proof of the overlay.
3. Repeat the second export with `--slice 0` (all plates; one STL).
   The 37,908-byte settings export is byte-identical to step 2. All
   selected fields agree. Of eight template strings, six agree directly;
   for end and tool change, reversing only the CLI's decoding of `\n`
   and `\"` reproduces the original hashes ([deserialization][decode]).
   No input is rewritten. The G-code disables the tower. T0 is selected
   three times, **but startup macros request auto-feed on tools 0–3**.
   These are emitted instructions, not observed machine behavior.

The CLI reports `01.10.01.50` ([internal version][version]); the export
and generator identify `2.4.3`. All three processes warn about missing
filament colors and log `calc_exclude_triangles:Unable to create exclude triangles`.
The [plate code][polygon] constructs a polygon from the exclusion points
and [logs this error][triangles] if model initialization fails. The
effective exclusion is the single `0x0` point, not a rectangle. Do not
dismiss the error based on exit 0, `Success.` or the empty plate warning.

The [report](native.json) pins the 70,336-byte G-code after removing only
the generator date/time, and hashes the executable and effective config
blocks separately (interior bytes including final LF). Z runs from 0.25
to 3.05 mm in 0.2 mm steps. After the first layer marker, 1,009 G1s
include 440 positive-E XY endpoints and 229 zero-E XYZ travels. The
endpoint bounds are X 33.21–42.79 and Y 27.21–34.79 mm, not a swept
volume. Count arcs separately; do not expand macros or infer collisions.
The log comparison drops timestamps and thread IDs, not severity. Job
timings are not pinned or used as performance evidence.

## Source, release and admission

- Official [release v2.4.3][release], ID `487555797`, asset `900007728`
  (Linux aarch64 Flatpak, 111,981,184 bytes). Its downloaded SHA-256
  matches the release API:
  `f3f5864341a6495da94ffecfe4ee01d544043a9af50e4bf350771df6de2686b7`.
  The Linux AppImage is x86-64, not the ARM64 runtime.
- The tag resolves to [4e2cec3][source]. Its only gitlink,
  [submodules/Profiles][gitlink], points to [655b5b7][profiles], not
  the current `main` of that repository. [CMake sync][sync] checks out
  that revision and copies the index and three preset directories. A
  source tarball alone is insufficient. Include the model, four machine,
  four process and four filament files plus index and three filament rules.
- [Input verification](../../qualification/snapmaker/inputs.py) pins
  sizes, full archive hashes and Git archive revisions. It finds all 17
  exact byte strings, `LICENSE.txt` and `scripts/flatpak/entrypoint` in
  the release's inline XZ parts **after** checking the asset. This is a
  content check, not an OSTree path mapping, signature, build attestation
  or proof of the effective runtime catalog.
- The bundle declares `org.gnome.Platform/aarch64/49`, GNOME SDK 49
  and `entrypoint` (a wrapper for `/app/bin/snapmaker-orca`). Its default
  context shares network and IPC and asks for X11, all devices and home
  access. The [existing isolated capture](../../tools/ci/orca_cli/capture.rs)
  first requires `probe_stock_u1`, the stock direct ELF, loader, library
  closure and stock profiles. That path is not used for Snapmaker. No
  GNOME runtime was approved and the Flatpak was not installed or run.

### Separate x86-64 release inventory

- Same release, Ubuntu AppImage asset `900018607`, 137,730,552 bytes.
  The downloaded SHA-256 matches the release API:
  `6d87682e140862ebbcbb223d7854f3cc5919ba57d73f12ceeb57668d21407d94`.
  The [Dockerfile](Dockerfile) checks it before offline SquashFS extraction
  at byte 944632. No FUSE, `AppRun`, updater, device helper, other vendor
  catalog or bundled libraries. The entire extracted tree is checked:
  direct `bin/snapmaker-orca` (SHA-256
  `5edc30849e061c185f51db44e68723da39a00f9c1c87565b4cc645ba57ae10de`),
  all 17 exact profile paths from the gitlink and three resources matching
  the main source archive (`info/{filament,nozzle}_info.json` and
  `profiles/BBL/cli_config.json`, a CLI rules file, not a Bambu preset).
- The ELF build ID is `0be89a225ce9cc87ac67b287072d7030cddb6a6d`;
  `.comment` reports Ubuntu GCC 13.3.0. This does **not** attest that
  the publisher built the ELF from that commit, identify all statically
  linked inputs or establish a reproducible source build.
- Pin Ubuntu by digest, signed Noble snapshot `20261220T000000Z`, package
  inventory and the sorted paths and SHA-256s of all 128 loader entries
  including the interpreter. GTK and WebKit remain linked. The empty
  trailing RUNPATH component makes a read-only working directory important.
  Compare `LD_DEBUG=files` initialization paths with that list on every
  invocation. Slicing additionally probes `libiomp5.so`, `libirml.so.1`
  and `libtbbmalloc.so.2`; none appears in the initialized set. This
  observation is not a loader sandbox or a claim about other inputs.

## Port and source-offer review

The [manufacturer CLI][cli] reads settings and filaments and has a
`project_settings` JSON export before slicing. It is not the stock adapter.
`flush_multiplier` is [scalar][scalar] rather than a [vector][vector].
Both declare `Print::export_gcode`, but the [manufacturer Print class][print]
lacks stock's `set_extruder_filament_info` and
`set_check_multi_filaments_compatibility` used by our stock reference.
Check tool ordering and bed resolution independently. The G-code
[header path][header] conditionally writes generator, layer count,
filament data and height; compare actual emitted metadata, not labels.

The [standalone performance target][perf] links `libslic3r` and TBB and
is worth evaluating separately. It [requires a 3MF][format], not this
STL. [U1 conversion][conversion] can preserve existing project settings;
it is not a clean machine/process/filament CLI resolution. No such binary
is a separate release asset. The [top-level build][build] still syncs
profiles via Git, finds Boost, TBB, OpenSSL and OpenCASCADE, and
`src/CMakeLists.txt` adds MQTT independently of the GUI switch. These are
configuration requirements, not proof of the final linked libraries.

The report extracts upstream `URL_HASH` SHA-256 values from the pinned
[dependency recipes][deps]: Boost 1.84.0, CGAL 5.4, Cereal 1.3.0, GMP
6.2.1, MPFR 4.2.2, NLopt 2.5.0, OpenCV 4.6.0, OpenSSL 3.5.7 and oneTBB
2021.5.0. These are **declared inputs**, not independently rebuilt
archives. Do not copy the stock CGAL 6.2.1 or serial shims by assumption.
The [Flatpak recipe][flatpak] follows a wxWidgets branch, not a commit.
The [alternate packaging recipe][pack] references a vendor download cache
and stages a Connect CLI. Do not infer which pipeline built the release.
The build toolchain, vendor inputs and full source link closure remain
unverified. Exclude device, updater, telemetry, network and desktop code
from any new headless build.

| Material | Notice and release blockers |
| --- | --- |
| [Source license][license] and [credits][credits] | AGPLv3. Retain Snapmaker, SoftFever/Orca, Bambu Studio, PrusaSlicer and Slic3r history, authors, modification notices and the GPLv3 calibration credits (Ellis, Sineos). The desktop web asset `resources/web/flutter_web/assets/NOTICES` is not a core license inventory. |
| [Bundled sources][bundled] | Inspect actual linked files and headers. Examples: `libnest2d/LICENSE.txt` LGPLv3, `mcut/LICENSE.txt` and `LICENSE.GPL.txt` GPLv3 option, `minilzo/minilzo.c` GPL-2.0-or-later, Expat and miniz permission notices. Eigen's `COPYING.README` mentions MPL2, BSD and LGPL; do not assume all referenced texts are included. Review CGAL per header. |
| Profiles, templates, bed art and branding | No separate license/notice file found in the pinned profile repository. No redistribution grant inferred from bundling or from the parent project. Keep these out of Git and resolve rights independently of [stock](../../docs/orca-license-review.md). |

Before reconsidering: resolve the warning discrepancy, review
the degenerate exclusion beyond the [fixed collision control](pipeline/README.md)
and establish reference provenance. Compare the same plate's effective config,
paths, temperatures, extrusion, tools, warnings and estimates with a
matching Snapmaker browser build. Test real transitions and limits
separately. Require corresponding source including build scripts and
changes, complete notices, applicable relinking materials and a reviewed
source offer. Nothing here authorizes publication, printing or enablement.

## Reproduce

### Manufacturer only

From the repository root, use Python 3.11+ with `lzma`, `curl` and
Linux amd64 Docker with BuildKit (tested under translation on ARM64):

```sh
sh engines/snapmaker-orca/run.sh
sh engines/snapmaker-orca/run.sh --factory  # also needs native ARM64 Docker
sh engines/snapmaker-orca/run.sh --pipeline # includes factory controls and both plates
sh engines/snapmaker-orca/run.sh --project  # also compare CLI-initialized source slices
bun install --frozen-lockfile --ignore-scripts
bun test engines/snapmaker-orca/wasm/plate.test.mjs
sh engines/snapmaker-orca/run.sh --wasm     # includes --project and offline Chromium layer checks
sh engines/snapmaker-orca/run.sh --walls-build # proposed digests only, not a replay
sh engines/snapmaker-orca/run.sh --walls    # require the observer and wall module locks
sh engines/snapmaker-orca/run.sh --fill     # also compare both fill boundaries per layer
sh engines/snapmaker-orca/run.sh --scan     # also compare exterior solid patterns
sh engines/snapmaker-orca/run.sh --draw     # trace decisions; keep the same failing scan gate
sh engines/snapmaker-orca/run.sh --singleton-build # proposed WASM digest only
sh engines/snapmaker-orca/run.sh --singleton # original scan control and locked candidate
python3 -B -m unittest discover -s tools/ci/tests -p '*_test.py'
```

The [runner](run.sh) downloads public inputs only. It checks source and
profile archives against the existing pins, then builds a local test
image. Each replay uses a fresh non-root container, read-only root,
no network or host mounts, no capabilities, no new privileges, two CPUs,
2 GiB memory, 128 PIDs, 64 MiB no-exec `/tmp`, 8 MiB per file, 25 s per
CLI and 90 s overall per container. No app launcher or stock approval.
Only the summary leaves each release container. Both must match `native.json`.
The optional [factory run](factory/README.md) repeats these controls
before checking source-resolved inputs, output and a diagnostic variant.
Success reproduces a **refusal**, not qualification. `--wasm`, the
[lock-gated `--walls` replay](walls/README.md), [fill boundary
comparison](fill/README.md), `--scan`, [draw diagnostic](draw/README.md)
and [singleton comparison](singleton/README.md#locked-replay)
require the frozen Bun install and run the
pinned Chromium image.
No stock build, printer, account or service is required.

### Original Flatpak input review and stock comparison

From the root, use Python 3.11+ with `lzma`, Bun 1.4.4 and the existing
[native ARM64 Docker and pinned Chromium setup](../../tools/ci/compare_orca_u1_candidate/results.md#reproduce).
Download only public inputs to a fresh ignored directory. No slicer is
involved in acquisition. Never install or launch the downloaded bundle.

```sh
set -eu
mkdir -p target
in=$(mktemp -d "$PWD/target/snapmaker.XXXXXX")
curl -fLsS https://codeload.github.com/Snapmaker/OrcaSlicer/tar.gz/4e2cec3ab81a332c18b27d05e69ddbc63438189a -o "$in/snap.tgz"
curl -fLsS https://codeload.github.com/Snapmaker/snapmaker-profiles/tar.gz/655b5b7f1711d1aa64d5fd00e061ba76514b0e4c -o "$in/profiles.tgz"
curl -fLsS https://codeload.github.com/OrcaSlicer/OrcaSlicer/tar.gz/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a -o "$in/stock.tgz"
curl -fLsS https://github.com/Snapmaker/OrcaSlicer/releases/download/v2.4.3/Snapmaker_Orca_Linux_flatpak_V2.4.3_aarch64.flatpak -o "$in/release.flatpak"
bun install --frozen-lockfile --ignore-scripts
sh tools/ci/verify-orca.sh --with-native
PW_CORE="$PWD/node_modules/playwright-core" sh tools/ci/compare_orca_u1_candidate/run.sh
```

Set `out` to that run's printed `Local evidence` directory. Only its
frozen `stock` worker and `native` box are used here, not the trial worker.
The following step is offline. Exit 0 means the **no-go was reproduced**;
missing or altered evidence is an error, not an alternative result.

```sh
python3 -B -m qualification.snapmaker.baseline "$in" "$out"
python3 -B -m unittest discover -s tools/ci/tests -p '*_test.py'
```

[release]: https://github.com/Snapmaker/OrcaSlicer/releases/tag/v2.4.3
[version]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/version.inc
[decode]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Config.cpp#L123-L144
[polygon]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/slic3r/GUI/PartPlate.cpp#L3104-L3168
[triangles]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/slic3r/GUI/PartPlate.cpp#L748-L753
[source]: https://github.com/Snapmaker/OrcaSlicer/tree/4e2cec3ab81a332c18b27d05e69ddbc63438189a
[gitlink]: https://api.github.com/repos/Snapmaker/OrcaSlicer/contents/submodules/Profiles?ref=4e2cec3ab81a332c18b27d05e69ddbc63438189a
[profiles]: https://github.com/Snapmaker/snapmaker-profiles/tree/655b5b7f1711d1aa64d5fd00e061ba76514b0e4c
[sync]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/cmake/SyncSnapmakerProfiles.cmake
[cli]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/Snapmaker_Orca.cpp#L4761-L4765
[scalar]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PrintConfig.cpp#L6286
[vector]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/PrintConfig.cpp#L8322
[print]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Print.hpp#L881
[generator]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/utils.cpp#L1195-L1199
[header]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/GCode.cpp#L2756-L2808
[perf]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/slicer_perf_test/CMakeLists.txt
[format]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/slicer_perf_test/main.cpp#L212
[conversion]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/slicer_perf_test/U1Config.cpp#L158-L210
[build]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/CMakeLists.txt
[deps]: https://github.com/Snapmaker/OrcaSlicer/tree/4e2cec3ab81a332c18b27d05e69ddbc63438189a/deps
[flatpak]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/scripts/flatpak/io.github.Snapmaker.Snapmaker_Orca.yml#L111-L115
[pack]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/scripts/flatpak/io.github.Snapmaker.Snapmaker_Orca.gitlab.yml
[license]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/LICENSE.txt
[credits]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/README.md#license
[bundled]: https://github.com/Snapmaker/OrcaSlicer/tree/4e2cec3ab81a332c18b27d05e69ddbc63438189a/deps_src
