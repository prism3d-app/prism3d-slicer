# U1: settings match, four release toolpaths still blocked

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

For [#20](https://github.com/prism3d-app/prism3d-slicer/issues/20), the
[initialized worker](worker.sha256) matches **790/790** resolved settings
and the entire effective G-code configuration in all four independent
OrcaSlicer 2.5.5 Linux ARM64 CLI slices. It matches **none** of the four
complete release exports. This is not qualification or a change to the
[no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14).

## What changed

The [appended stages](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/candidate/Dockerfile.append) start the worker from the
[region and arc ordering experiment](../../compare_orca_u1_crosshatch/results.md).
Only the disposable build gets [these rules](project.hpp) in the
[configuration helper](initialize.patch):

1. After the process merge, project nozzle volume types take precedence
   over printer defaults. Read short lists using Orca's `get_at`, fall back
   to Standard if neither exists, and store one value per nozzle.
2. Before flush calculation, create a missing palette and grow a short one
   to the loaded slot count. Option creation supplies the first colour;
   only new entries are white. Growth itself triggers recalculation.
   Ensure diameter and support vectors cover the slots, as in the
   [release](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L3977-L4009).
   Leave the existing multiplier, matrix sizing and flush calculator in
   charge. No CLI nozzle or colour overrides are accepted here.

See [#63's source locations and controls](../README.md). The
[observation patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/candidate/observe.patch) saves the actual worker's resolved
settings before plate mapping, not a reconstruction from its G-code. The
10,583,022-byte WASM ran twice per mesh in fresh offline Chromium
161.0.8219.4 workers. Both runs matched each other after replacing only
the generator timestamp. Against #64 exactly three effective lines change:
`nozzle_volume_type`, `flush_multiplier`, `flush_volumes_matrix`. **No
executable changes.** The prior matches were against the independent
native core, not the release binary.

## Independent release comparison

The [capture](../capture.rs) uses `--export-settings u1.json --slice 1`
on each digest-checked STL named `box.stl` (the translation and rotation
are already in the vertices). No settings or output from a candidate
enter the CLI. All resolved exports match the standalone 45,726-byte
`u1.json` pin. The 740 lines inside `CONFIG_BLOCK` hash to
`6a3ac8279a658264086f4f2254ffe01af8edb743342757d1a991b30914ee8327`
on both sides, including `filament_map = 1`, `enable_prime_tower = 0`
and four diagonal zeros. The resolved tower was enabled. Each stream
selects `T0` three times, with identical ordered M104/109/140/190 commands.
Startup macros are compared as commands, not executed or expanded.

| STL | Commands CLI / worker | Layer G1s | XY deposits | Travel | Wipes | First different command / first different XYZ |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Original | 1,619 / 1,619 | 1,252 / 1,252 | 574 / 574 | 441 | 30 | 232 / none |
| +30 mm X | 1,619 / 1,619 | 1,252 / 1,252 | 574 / 574 | 441 | 30 | 232 / none |
| South | 3,524 / 3,532 | 3,014 / 3,022 | 2,028 / 2,030 | 569 | 43 | 392 / 1008 |
| West | 3,525 / 3,532 | 3,015 / 3,022 | 2,033 / 2,040 | 565 | 42 | 133 / 722 |

Command indices are zero-based. Counts use the [existing G1 parser](../../compare_orca_u1.md):
positive E with X or Y for deposits, zero E with explicit XYZ motion
words for travel, `WIPE_START` markers for wipes. Equal counts do not
mean equal moves. Align by layer and ordinal; after insertions a large
feed delta can pair travel with deposition.

- **Both boxes:** on layers 2–15 the outer wall wipe has `G1 F9741.909`
  in the CLI vs `G1 F9741.91` in the worker. Those 14 lines account for
  the entire difference. Estimates: 91.97 mm, 0.27 g, 1m 30s.
- **South:** the first command difference is also a wipe feed. Layer 4
  leaves the same wipe for sparse infill via `X41.028 Y43.813` in the CLI
  vs `X41.74 Y34.013` in the worker. The first sparse extrusion ends at
  `X39.595 Y46.03` vs `X38.03 Y32.03`. XYZ differs on layers 4–11.
  Both estimate 289.84 mm, 0.86 g, 2m 23s.
- **West:** `M73 P15 R2` moves relative to extrusion on layer 1. On layer 3
  the same internal solid fill ends at `X51.645 Y28.414` before a travel
  to `X51.984 Y29.257` vs `X50.743 Y28.016`. The next three depositions
  traverse the small triangle in different orders. XYZ differs on layers
  3, 10, 11 and 13. Estimates: **289.79 vs 289.81 mm**, both 0.86 g, 2m 23s.

All four Linux `result.json` receipts had one successful plate, an empty
`warnings` array and an empty plate `warning_message`. The worker's `SliceResult`
reported zero warnings; its captured console error log was empty. Tests
reject substituted settings, either warning channel and incomplete plates.
These are **not** equivalent warning APIs: the launcher discards stdio,
not every validation log enters the receipt, and the bridge filters
processor warnings on non-Bambu printers. No real positive-warning fixture
yet. No feed tolerance or progress reordering is allowed. The source of
the release differences is unknown; trace the layer-4 sparse connection
and layer-3 triangle before attributing them to a toolchain or #64.

## Two slots, settings only

The [native probe](project_test.cpp) exercises nonuniform and short
nozzle lists and preservation of an existing palette. Only this
[settings-only build](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/candidate/pair.patch) requires two slots; all slicing still
requires one. Load the same pinned Generic PLA twice on both sides.
The initial `#F2754E` and padded `#FFFFFF` give `[0,538,309,0]` per nozzle,
with multipliers `[0.3,1,1,1]`, matching the independent CLI. This is
not a measured purge or a multi-material slice.

**Baseline: 783/790 fields agree.** The candidate (47,834 bytes) leaves seven
mixed-filament vectors at one entry; the CLI (47,879 bytes) sizes them
to two. After saving the unmodified result, calling Orca's
[metadata resizer](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/PrintConfig.cpp#L11516-L11529)
alone matches the release bytes. The [CLI calls it before FFF fill](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L4278-L4300).
That late control accounts for the discrepancy but cannot prove correct
initialization.

**Native settings-only correction: 790/790.** A [separate stage](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/candidate/Dockerfile.append)
keeps that baseline and [calls the upstream resizer](metadata.patch) after
mixed-slot validation and before the full FFF defaults, as the CLI does.
The first export (`prepared-pair.json`) now matches all 47,879 release
bytes; resizing again has no effect. This is not a change to the
single-slot browser worker, nor evidence of two-slot slicing or flushing.

## Reproduce

Use the [pinned release prerequisites and isolation](../README.md#reproduce-locally)
plus [#64's cached browser setup](../../compare_orca_u1_crosshatch/results.md#reproduce-locally).
Run from the slicer root:

```sh
bun install --frozen-lockfile --ignore-scripts
sh tools/ci/compare_orca_u1_crosshatch/run.sh
sh tools/ci/orca_cli/run.sh /path/to/prism3d --candidate
python3 -B -m unittest discover -s tools/ci/tests -p '*_test.py'
```

The first runner repeats the frozen and #57 refusals and #64 matches.
The second includes the unchanged #63 regression. Each official invocation
gets a fresh network-disabled, read-only container with no host mounts,
the app's stock verifier and mandatory sandbox. Read at most 512 KiB per
settings or toolpath file and 64 KiB per receipt. The [regression](evidence.py)
succeeds only on reproducing the above differences. Keep outputs local.
Set `out` to the second runner's reported directory. For each of `original`,
`moved`, `south`, `west`, the [strict report](report.py) exits **1** here
(`blocked`), **2** on invalid reference evidence, **0** only for equality:

```sh
python3 -B -m tools.ci.orca_cli.candidate.report "$out" west
```
