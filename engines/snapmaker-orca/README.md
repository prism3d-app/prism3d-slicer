# Snapmaker Orca 2.4.3 on the U1: no-go

[Issue #26](https://github.com/prism3d-app/prism3d-slicer/issues/26) has
**release and profile evidence, not a Snapmaker native slice**. Keep
[#28](https://github.com/prism3d-app/prism3d-slicer/issues/28) blocked.
There is no admitted Snapmaker execution path here. The stock comparison
ran and failed independently. Different results *between* distributions
would not themselves be failures ([SLC-0002](../../docs/adr/0002-distribution-adapters.md),
[SLC-0003](../../docs/adr/0003-native-reference.md)).

| Distribution, target and output | Evidence | Decision |
| --- | --- | --- |
| `snapmaker-orca` 2.4.3, Linux ARM64, U1 0.4 mm, one PLA, G-code | Source, packaged inputs and geometry checked. No verified executable installation, settings export, effective config or toolpath. | **No-go** for native reference admission. Do not launch the desktop bundle. |
| Same Snapmaker selection, browser | No matching candidate or native output. | **No-go**; no parity, warnings, estimates or resource results. |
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
| Generator | `Snapmaker Orca 2.4.3` expected from [source][generator], **not observed** | `OrcaSlicer 2.5.5` observed |
| Effective tool, tower and estimates | Unknown | T0, tower off, 15 layers, 91.97 mm / 0.27 g, 1m 30s |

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
  closure and stock profiles. There is no equivalent Snapmaker inventory
  or approved GNOME runtime here. Neither a Flatpak hash nor `--network none`
  alone satisfies admission. No installation, direct execution, emulation
  or host desktop fallback was attempted.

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
Compiler, runtime commits, vendor inputs and full link closure remain
unverified. Exclude device, updater, telemetry, network and desktop code
from any new headless build.

| Material | Notice and release blockers |
| --- | --- |
| [Source license][license] and [credits][credits] | AGPLv3. Retain Snapmaker, SoftFever/Orca, Bambu Studio, PrusaSlicer and Slic3r history, authors, modification notices and the GPLv3 calibration credits (Ellis, Sineos). The desktop web asset `resources/web/flutter_web/assets/NOTICES` is not a core license inventory. |
| [Bundled sources][bundled] | Inspect actual linked files and headers. Examples: `libnest2d/LICENSE.txt` LGPLv3, `mcut/LICENSE.txt` and `LICENSE.GPL.txt` GPLv3 option, `minilzo/minilzo.c` GPL-2.0-or-later, Expat and miniz permission notices. Eigen's `COPYING.README` mentions MPL2, BSD and LGPL; do not assume all referenced texts are included. Review CGAL per header. |
| Profiles, templates, bed art and branding | No separate license/notice file found in the pinned profile repository. No redistribution grant inferred from bundling or from the parent project. Keep these out of Git and resolve rights independently of [stock](../../docs/orca-license-review.md). |

Before reconsidering: pin an isolated Snapmaker reference and its full
toolchain, dependencies, patches and profiles, verify the settings export
against that release, then compare the same plate's effective config,
paths, temperatures, extrusion, tools, warnings and estimates with a
matching Snapmaker browser build. Test real transitions and limits
separately. Require corresponding source including build scripts and
changes, complete notices, applicable relinking materials and a reviewed
source offer. Nothing here authorizes publication, printing or enablement.

## Reproduce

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
