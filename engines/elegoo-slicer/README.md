# ELEGOO Slicer 1.5.3.5: Centauri release evidence

Only the pinned, prebuilt release control is active. The source probes,
factory-fed comparisons and partial links below are historical evidence at
[`7e49db8`](https://github.com/prism3d-app/prism3d-slicer/tree/7e49db848a368215da8c3c1420199f265ba12d2c/engines/elegoo-slicer).
The release uses source resources, not a downstream kernel build.

**Two no-go decisions.** [#29](https://github.com/prism3d-app/prism3d-slicer/issues/29)
is a native-reference investigation under [SLC-0002](../../docs/adr/0002-distribution-adapters.md)
and [SLC-0003](../../docs/adr/0003-native-reference.md). The verified Linux
release can export settings and G-code offline without a display. A separate
[ARM64 factory probe](factory/README.md) now resolves both selections from
manufacturer source. **Use 68 mm, not the flattened control's 65 mm**, when
comparing the resolved `extruder_clearance_radius`. This is not a physical
clearance recommendation. A [source wall replay](factory/walls.md)
also slices the same STLs and reproduces 36 Carbon and 72 Carbon 2
wall extrusion commands per bed. [Scheduled paths](factory/paths.md)
extend this to all five layers of solid fill, fill widths and travels,
and Carbon 2 tower and filament changes. Separate checks compare wall
arrival XY with each source loop's fixed seam, reconstruct the outer-wall
departure into fill, check startup and layer events, and track Z at
model and tower extrusions. A narrow rib tests gap
extrusion and a different first tool. These are not complete exports. Do not use
these results as an approved reference, package, print file or fallback.

The independent [Carbon partial link](print/README.md) builds the real
`Print` lifecycle entry points from source, without the AppImage. It
does not link a runnable slicer or execute the candidate.

| Exact target | What reproduced on both beds | Decision and remaining evidence |
| --- | --- | --- |
| [Centauri Carbon](ECC.json), ECC04, one black PLA | Five layers; T0 only; 402 G1, one G2, five G3; 10 wipes; no CLI warnings. 1m 50s, 222.95 mm / 0.67 g. | **No-go.** Seven source vs CLI settings differences. No safety conclusion about off-bed cleaning or end moves. No multicolour claim. |
| [Centauri Carbon 2](ECC2.json), ECC204, black and white PLA | Five layers; 3,381 G1, one G2; 43 wipes; five filament changes. 13m 18s, 439.36 / 1,186.15 mm, 1.32 / 3.57 g. | **No-go.** Eight differences. `SupportSpotsGenerator` reports first-material-only behavior twice even with two PLAs and an empty plate warning. No mixed-material, support or physical purge claim. |

Both also require traceable same-source builds and the dependency and rights
work below. No other bed, material, nozzle, printer, format, desktop GUI,
browser, Cura or resin path is covered.

## Replay

From the repository root, with `curl`, `diff`, local Docker/BuildKit and
Linux amd64 execution (tested via x86-64 translation on ARM64, Docker
29.10.2, Buildx 0.39.1, kernel 7.3.7-orbstack):

```sh
sh engines/elegoo-slicer/run.sh
python3 -B -m unittest discover -s tools/ci/tests -p 'elegoo*_test.py'
```

[The opt-in runner](run.sh) accepts no arguments and downloads public inputs into a private build
context. Use a local builder, not a remote service. Only dependency staging
requires network. No upstream script, AppImage launcher, FUSE mount,
post-processing hook, model supplied by a caller, printer or account is
needed. No source tree, executable, preset or full G-code is checked in.

The [Dockerfile](Dockerfile) verifies before extraction and checks the
direct ELF, libraries and resources before use. The runner uses the local
image ID, one fresh container per printer, no network, no host mounts,
read-only root, UID/GID 65534, no capabilities or new privileges,
Docker default seccomp, two CPUs, 2 GiB, 128 PIDs, 64 MiB no-exec `/tmp`,
25 s per CLI and 90 s per printer. Each invocation gets a new working,
data and home directory and an explicit log file. The runner compares
JSON exactly and removes its temporary tag and staging directory. An
error, timeout or diff is not a pass. Only the last command is the
ordinary offline CI test; it does not fetch or run the release.

## What was measured

- [Release v1.5.3.5](https://github.com/elegooofficial/ElegooSlicer/releases/tag/v1.5.3.5)
  added selectable build plates and specifically called out first-layer
  temperatures. [Source](https://github.com/elegooofficial/ElegooSlicer/tree/3f1042e9e44c4ad10a721d7c9432c8fe15205202)
  `3f1042e9e44c4ad10a721d7c9432c8fe15205202`, archive SHA-256
  `1a2786f66c7f52bc651a1a6151934905548e16f4d6fc976530fee29ad28c1163`.
  The release API lists Linux asset `543711277`, SHA-256
  `7b3b3f08e0d0d51bb472c85865d1be9b0c28385423daba1cb0c3b225d0101afc`.
  The version log and G-code say `1.5.3.5`; the JSON export says `2.4.2`
  ([compatibility field](https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/ElegooSlicer.cpp#L5570-L5575)),
  **not** the identity of the engine.
- [Resource pins](profiles.sha256) must agree byte-for-byte between source
  and AppImage, including catalog `01.05.03.05`, model descriptors, nozzle
  and filament information, flush datasets and the CLI's hard-coded
  `BBL/cli_config.json` safety lookup (no Centauri entry; no BBL preset).
  [Fixture generation](fixtures.py) follows the catalog, replacing whole
  options parent first. For both 0.4 mm leaves: `fdm_machine_common` →
  `fdm_elegoo_3dp_001_common` → machine; `fdm_process_common` →
  `fdm_process_elegoo_common` → `fdm_process_elegoo_04020` → default
  0.20 mm Standard CC or CC2; `fdm_filament_common` → `fdm_filament_pla`
  → `Elegoo PLA @base` → `Elegoo PLA @ECC` or `@ECC2`.
- Original 8 × 8 × 1 mm boxes at Y=124, Z=0. ECC starts at X=124;
  ECC2 at X=116 and 132. No arrangement or orientation. One STL plate
  (`--slice 0`, verify only plate 1), one-based filament IDs 1 or 1,2.
  No preset default inferred from the machine's string `"4"`: explicitly
  pass Textured PEI Plate and Cool Plate. On both printers `M140`/`M190`
  and first-layer metadata switch from 60 to 35 °C; `M109` stays at
  210 °C. This tests CLI selection, not physical plate compatibility.

[Capture](capture.py) runs three manufacturer CLI invocations per bed:

1. Export the AppImage's **unmodified leaves** without a palette.
2. Export the source-derived **flattened** settings without a palette.
   Both controls log `no filament colors found in projects`. Compare
   every JSON key, counting missing keys and preserving vector order.
   The [loader](https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/ElegooSlicer.cpp#L1950-L2008)
   reads supplied files, not a recursive factory bundle. The first
   path yields 45 instead of 60 °C textured first layer, density 0
   instead of 1.25, blank filament IDs, wipe distance 1 instead of 1.2 mm
   and default acceleration 500 instead of 10,000 mm/s². An exploratory
   raw-leaf export with explicit colours terminated with SIGSEGV for
   each printer. Do not slice the leaves or use partial outputs.
3. Add the explicit palette to the flattened inputs and export before
   slicing. Only `filament_colour` and `flush_volumes_matrix` change from
   step 2. Check selected fields and all supplied G-code templates against
   the native export (641 / 642 keys), then measure the completed G-code
   separately. Keep these reports as **flattened controls**, not factory
   profiles. The retired `--factory` ran a fourth invocation per bed using the
   [actual vendor preset loader](factory/README.md), without changing the
   earlier pins. Three [settings controls](factory/README.md#export-versus-plate)
   per printer and bed trace the seven/eight differences. **The CLI can
   export an impossible second nozzle without a mapping warning and then
   silently use nozzle 1.** Do not use that export as proof of routing.
   For Carbon 2 it also runs two [warning controls](factory/README.md#carbon-2-warning-controls)
   per bed: remove one box or turn off overhang slowdown, never both.
   `--walls` compared a separate source-generated trace with the original
   factory-fed slice. `--paths` additionally compared the ordered trace
   with that same slice, then ran another invocation with
   the first box replaced by a 1.25 × 8 × 1 mm rib. Verify the same preset
   export and warnings, separate whole-file hashes, and a new ordered
   trace per printer. This is not a GUI session or project round trip.

Both reports pin raw exports, STL and flattened input bytes, the executable
block including comments, and the entire G-code replacing only the
generator timestamp. Fresh invocations reproduced the pins; no numeric
tolerance or timestamp removal from commands. The motion summaries are
positive-E `G1` XY **endpoints** by feature and tool, not arc bounds, macro
simulation or a safety analysis. Notable observations:

- The nominal bed is 256 × 256 mm with the front-right 10 × 20 mm
  excluded. ECC issues `M729`, starts its purge at (128, −1.2) and
  reaches Y=264.5 after `M749`. ECC2 uses `G180 S7/S8/S9`, starts at
  (127, −1.2), and its `0x1.5` extruder offset corresponds to a −1.5 mm
  shift of the wall endpoints in Y. Do not clip or silently waive these.
- Both export a tower at (30,170); metadata emits both decimal and
  integer forms. [Single-filament normalization](https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PrintConfig.cpp#L8721-L8741)
  disables ECC's tower. ECC2 retains it; positive extrusion there spans
  X=26.526–68.474, Y=163.959–179.541, clear of the two small boxes.
- ECC2's export `filament_map=["1"]` becomes `1,1` at
  [plate application](https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/ElegooSlicer.cpp#L6025-L6040).
  Two logical tools share one nozzle. After initial T0 and an extra
  zero-length T0, the five changes alternate T1/T0/T1/T0/T1. Black →
  white is 900 mm³ and white → black 187 mm³ at multiplier 1. Dividing by
  the 1.75 mm filament area gives the observed `M6211` lengths 374.177
  and 77.7456 mm. Times and masses are slicer estimates, not measurements
  of firmware purge, support behavior or elapsed printing.

### Stock comparison (data only)

Compared the same default chains with the [frozen stock archive](../orca/Dockerfile)
at `3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a` (OrcaSlicer 2.5.5).
To repeat, call `fixtures.profiles(Path("…/resources"), target, {})` from
this directory for `ECC` and `ECC2` on each verified extracted archive,
comparing the union of keys separately per preset. Stock catalog
`02.04.00.17` differs at 6/4/2 machine/process/filament keys for ECC
and 7/4/2 for ECC2. Temperatures agree, but stock lacks `support_mms`
and uses 29/28 s load/unload on ECC2 versus 51/0 here. No stock code,
settings or outputs enter the vendor runs.

## Build and distribution blockers

- The release build here is a **test runtime**, not a rebuilt desktop
  executable. No release patches. Ubuntu 24.04 amd64 base by digest,
  pinned CA bootstrap, signed 2026-12-20 snapshot, full `dpkg-query -W`
  digest, SquashFS tools 4.6.1, Python 3.12.3, glibc 2.39, binutils 2.42,
  WebKitGTK 2.52.6. [Release file hashes](release.sha256) cover the ELF
  and six bundled libraries. Check the sorted path/content inventory of
  140 loader and linked library entries, not runtime addresses. This is
  not an attestation of the upstream compiler, static link or source.
- No Git submodules in the tagged slicer tree. Git trees
  `a94a2f3f51fab57dc35a588bc3125528ec4512f9` (`deps`) and
  `bd1cbd3c015e68cea6c2e96f27889b69b6a8ba53` (`deps_src`) pin the
  recipes, patches and in-tree libraries. The [Linux recipe](https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/build_linux.sh)
  uses Ninja, C++17 and static dependencies, defaults Docker CMake to
  4.3.0 but permits fallback. Boost 1.84, CGAL 5.6.3, Eigen 5.0.1,
  oneTBB 2021.5.0, OCCT 7.6.0 and OpenVDB have archive hashes in `deps`.
  Reviewed tag resolutions: wxWidgets v3.3.2
  `89844cb1f80b17a5916d5274cd88317cac3e2a3c`, Paho MQTT C++ v1.5.3
  `17ff3dc0270738adc710667be44847eebc038ae0`, Sentry 0.14.2
  `b2f85c8909999349b8a40f0562597f84a767125f`. These are **not**
  evidence of what the publisher compiled. The original compiler, flags,
  recursive dependencies and link manifest remain unverified.
- [elegoolink](https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/deps/elegoolink/elegoolink.cmake#L28-L55)
  tracks `origin/main` with cloud features enabled. `readelf -d` shows
  direct requirements for `libagora_rtm_sdk.so` and `libaosl.so`; their
  bytes match [these binary blobs](https://github.com/elegooofficial/elegoo-link/tree/ec2d2269b588608a1b9ccb4ff9627ddb758ea482/thirdparty/agora/linux).
  That does not identify the historical link revision or grant rights
  to those binaries. GUI classes participate in plate and flush logic;
  Sentry is required by `src/CMakeLists.txt`. Offline operation is not
  removal. Isolate and rebuild the core without these services, freeze
  a compiler and dependency closure and recheck against these captures.
- [Upstream notices](https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/README.md#license)
  identify AGPLv3, Orca/Bambu/Prusa/Slic3r ancestry, GPLv3 calibration
  work and a non-free optional networking plugin. Retain attribution,
  license texts, modification notices and complete corresponding source
  including build/install scripts; review AGPL §13 for modified network
  use. Audit linked components separately (including CGAL GPL/LGPL
  portions, miniLZO GPL, Eigen MPL, Boost, TBB, GTK/WebKit and LGPL
  relinking rights). No separate redistribution clearance established
  for presets, macros, artwork or Agora. Do not distribute this image
  or profiles. No change to SDK, runtime authorization or enablement.
