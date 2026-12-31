# Compare stock U1 settings with the OrcaSlicer 2.5.5 release CLI

This is the independent settings check for [#20][issue], not a new
reference engine. Compare the [native helper's export][native] and the
official CLI's `--export-settings` **before** plate mapping and `Print`
normalization. Neither JSON is the effective configuration in the G-code.

Only the settings control is active. The following modified-kernel runs
are [historical evidence](https://github.com/prism3d-app/prism3d-slicer/tree/7e49db8/tools/ci/orca_cli),
not current commands or eligible builds.

For the separate `--candidate` run, see [initialized worker vs release
slices](candidate/results.md). It keeps this settings-only refusal as a
control and additionally checks the effective output and warnings.
The [optional `--wipe` experiment](wipe/results.md) keeps both prior
runs and isolates the box feed differences in Arachne width conversion.
The [optional `--channel` experiment](channel/results.md) retains those
controls and tests spacing and intersection rounding independently.
The [separate `--support` experiment](support/results.md) uses a new ledge
to check warning delivery, two support strategies and a two-slot refusal.
The [`--tower` replay](tower/results.md) retains that refusal and tests
rib fillet arithmetic and processor-only warnings in separate builds.

## Result: three project vectors differ

The release CLI reproduced the [published digest][qualification] on
native ARM64 Linux `7.3.7-orbstack` (Debian 13, Rust 1.101.0). Two fresh
offline invocations gave byte-identical files. Both exports contain **790
keys**: 787 exactly equal, none added or removed.

| Export | Bytes | SHA-256 |
| --- | ---: | --- |
| Frozen helper (`original.json`) | 45,771 | `b92e016e83cf40512c19340e0eb6d49621ef4c2334b243f9dda462658f6e4f06` |
| Release CLI (`u1.json`) | 45,726 | `58c34c7bc67d32819dd3e2f138b445f6a337145efd3caae0ea646afb29bb93bf` |

| Key | Frozen helper | Release CLI | Byte delta |
| --- | --- | --- | ---: |
| `nozzle_volume_type` | `["Standard"]` | four `"Standard"` entries | +42 |
| `flush_multiplier` | `["0.3"]` | `["0.3","1","1","1"]` | +21 |
| `flush_volumes_matrix` | 16 entries, `"0"` at indices 0, 5, 10, 15 and `"280"` elsewhere | four `"0"` entries | −108 |

Replacing only those vectors **in memory** and using [Orca's JSON
format][format] reproduced the CLI file byte for byte, accounting for
all −45 bytes. The [regression test](evidence.py) checks both independent
raw pins before checking that calculation. No numeric tolerance, singleton
expansion or change to either resolver. In particular `curr_bed_type`
is `Textured PEI Plate` and `different_settings_to_system` is `["","",""]`
on both sides. All six machine templates, four nozzle diameters, Generic
PLA, temperatures and enabled input tower agree.

### Why these three?

1. The [2.5.5 CLI][nozzles] assigns one volume type per nozzle to the
   project, using the [printer defaults][defaults] here. The [helper][helper]
   builds local vectors for comparison but does not assign the project's
   vector there. The later full FFF fill supplies the [singleton][singleton].
2. None of the twelve preset files supplies `filament_colour`. The
   [CLI creates a missing project palette][palette] before the flush
   calculation. The [helper requires one already present][flush] to enter
   that branch; the [later defaults][fill] give it the [stock matrix and
   multiplier][purge]. The final palette itself agrees (`["#F2754E"]`):
   [creating the option][colour] already supplies the first colour.
3. The [CLI resizes][resize] to one multiplier per tool (preserving `0.3`,
   padding with `1`) and `filament_count² × nozzle_count` matrix entries.
   For one filament and four tools, [every transition is diagonal][diagonal].
   These settings are in the export [before the plate-specific copy][plate].

The frozen G-code config also contains the helper's three vectors. Do not
waive these differences or infer equivalent purge behavior from a
single-filament tool-0 box. A future candidate should port both initialization
steps and compare its resolved **and** effective output independently.
This experiment did not slice with the release CLI, measure warnings,
test multi-material transitions or address the [rotated channel][channel].
It does not clear the [no-go][refusal] or authorize release or printing.

## Reproduce locally

Use a native ARM64 machine with Linux ARM64 Docker, BuildKit, cgroup v2,
Landlock, seccomp, Python 3.11+ and a local [app][app] Git repository
containing commit `e3ac339c77614f7a19626884f79b6149a4c77f83`. From the
slicer repository root:

```sh
sh tools/ci/orca_cli/run.sh /path/to/prism3d
```

The opt-in [runner](run.sh) reads that commit with Git, not the working
tree. The app supplies the [pinned release extraction recipe][proof],
runtime verifier, sandbox and launcher for this experiment only. The SDK,
ordinary tests and frozen native build do not need the app. Build inputs
may require network access; neither slicer runs with networking.

- Build the unchanged `comparison` target plus the staged profiles. Check
  both native placements with [the existing verifier][pins]. Use only
  `original.stl` ([`box_stl(3)`][box], 684 bytes, SHA-256
  `6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3`)
  and the 15 [pinned files][profiles] as release inputs. No helper JSON,
  G-code, modified profiles or caller-supplied models go to the CLI.
- Verify the official ARM64 AppImage **before** extraction and its direct
  ELF before dependency discovery. Build [capture.rs](capture.rs) and
  `slicer-launch` with the app's frozen lockfile in a disposable stage.
  [Stock admission][stock] checks the read-only ELF, loader and library
  closure, file inventory, profiles and mandatory isolation before export.
  There is no direct-execution fallback.
- Follow the [explicit-bed reference][reference]: machine and process
  leaves, one Generic PLA, Textured PEI Plate, no arrangement or orientation.
  Keep the non-root UID, private cgroup, two CPUs, 4 GiB memory, 128 PIDs,
  read-only root, no capabilities, no new privileges, default Docker
  seccomp and no host mounts. The launcher applies the child policy,
  including Landlock and seccomp, with 256 MiB private scratch. Read only
  the bounded `u1.json` and verify scratch cleanup.

Keep exports local. The runner succeeds only on reproducing the recorded
disagreement. Set `out` to the reported directory to inspect the exact
field diff separately. [The comparator](compare.py) returns **1** here
(different), **2** on missing or unpinned inputs, **0** only for equal
settings. It checks the SHA-256 of the original files before parsing.

```sh
python3 -B -m tools.ci.orca_cli.compare "$out/original.json" "$out/u1.json"
python3 -B -m unittest discover -s tools/ci/tests -p '*_test.py'
```

[issue]: https://github.com/prism3d-app/prism3d-slicer/issues/20
[native]: ../../../engines/orca/native/reference.cpp
[pins]: ../../../engines/orca/native/verify.py
[profiles]: ../../../engines/orca/u1.sha256
[app]: https://github.com/prism3d-app/prism3d/tree/e3ac339c77614f7a19626884f79b6149a4c77f83
[proof]: https://github.com/prism3d-app/prism3d/blob/e3ac339c77614f7a19626884f79b6149a4c77f83/docker/orca-proof.Dockerfile
[box]: https://github.com/prism3d-app/prism3d/blob/e3ac339c77614f7a19626884f79b6149a4c77f83/crates/test-support/src/slicer.rs#L62-L100
[stock]: https://github.com/prism3d-app/prism3d/blob/e3ac339c77614f7a19626884f79b6149a4c77f83/apps/slicer/service/src/orca/stock.rs
[reference]: https://github.com/prism3d-app/prism3d/blob/e3ac339c77614f7a19626884f79b6149a4c77f83/apps/slicer/service/src/orca/u1_reference.rs
[qualification]: https://github.com/prism3d-app/prism3d/blob/e3ac339c77614f7a19626884f79b6149a4c77f83/docs/development/orca-u1-qualification.md#pinned-native-reference
[format]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Config.cpp#L1557-L1606
[nozzles]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L3478-L3493
[defaults]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L489-L499
[helper]: https://github.com/Muon-3D/muon3d-slicer-engine/blob/207d6dd47db10fa61afd51e854b8ffd54043943b/engine/bridge/cli_config.cpp#L462-L466
[singleton]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/PrintConfig.cpp#L6320-L6340
[palette]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L3903-L3920
[flush]: https://github.com/Muon-3D/muon3d-slicer-engine/blob/207d6dd47db10fa61afd51e854b8ffd54043943b/engine/bridge/cli_config.cpp#L630-L652
[fill]: https://github.com/Muon-3D/muon3d-slicer-engine/blob/207d6dd47db10fa61afd51e854b8ffd54043943b/engine/bridge/cli_config.cpp#L751-L759
[purge]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/PrintConfig.cpp#L8312-L8326
[colour]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/PrintConfig.cpp#L3090-L3095
[resize]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L4004-L4009
[diagonal]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L4041-L4072
[plate]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L6990-L7052
[channel]: ../compare_orca_u1_candidate/results.md
[refusal]: https://github.com/prism3d-app/prism3d-slicer/issues/14
