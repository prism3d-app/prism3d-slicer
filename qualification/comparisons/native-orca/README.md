# Official Orca CLI reference for the #22 generic box

This captures one fixed input with an independent native engine. The manual
`orca-generic-comparison` Engine replay acquires the two pinned archives,
captures the native result, and compares it to a fresh packed-SDK smoke run
on one AMD64 runner. It does not rerun on every PR, update any acceptance
lock, qualify a printer, or provide a production executor.

From the slicer repository root on Linux AMD64 or ARM64, with Node and Python
3.11+, stage and verify the 684-byte box and see the exact required upstream inputs
without Docker or any downloads:

```sh
stage=$(sh qualification/comparisons/native-orca/run.sh --stage)
cat "$stage/inputs.json"
```

To capture, supply the two already-acquired local files listed in `inputs.json`:
the official Ubuntu 24.04 AppImage for your CPU and the pinned GitHub source
tarball (the same source archive as `engines/orca/Dockerfile`). A native Linux
Docker daemon on a local socket, BuildKit, default seccomp and working cgroup
limits are required. The build can access Debian's signed snapshot to install
runtime dependencies. The runner itself does not fetch vendor archives.

```sh
sh qualification/comparisons/native-orca/run.sh /absolute/path/to/official.AppImage /absolute/path/to/source.tar.gz
```

On AMD64 with the frozen Bun dependencies and the pinned Playwright image
already available, compare that capture with the real browser worker:

```sh
sh engines/orca-adapter/verify.sh --amd64 --compare-native /absolute/path/to/capture.tar
```

The browser still verifies the exact worker lock and its refusal and retry.
This replay slices the same box once with the installed browser adapter from
the local tarball. The installed download must match the diagnostic worker
after timestamp normalization; the diagnostic worker supplies the full settings
receipt not exposed by the public SDK. The comparison records the installed
worker's digest separately.
The comparison prints bounded evidence, not raw toolpaths. The first changed
move includes its resolved start, end, relative extrusion and feed. Its
neighbors show where deposition resumes. A separate per-layer comparison of
ordered deposition detects changes hidden by matching total extrusion or an
extra travel waypoint. These observations explain where to look; they do not
declare a difference harmless or change the comparison's exact-match policy.

The runner verifies both archive digests before extraction, and verifies the
direct CLI ELF against the prior release control's digest and the native
architecture before running it. It never launches AppRun, FUSE, the GUI, or the
browser adapter. The [upstream Linux release workflow][build] can replace bundled
preset JSONs with caches. The runner stages the original Custom and
OrcaFilamentLibrary trees and their manifests from the pinned source archive;
the [upstream CLI][cli] resolves the three selected presets and their ancestry.
No profile is flattened or edited here. Arrangement and orientation are off,
and the bed is explicitly `High Temp Plate`.

The CLI runs only in the offline, non-root capture container: clear environment,
read-only image, no host volumes or passed devices, no added privileges, and
bounded time, processes, memory, scratch and file writes. The loader check also
runs in that container. On success the printed temporary directory contains
`capture.tar` and the local Docker `image-id`. The archive contains:

- `settings.json`: actual `--export-settings` output before plate-specific slicing.
- `plate_1.gcode`: the complete unedited toolpath, including the emitted config
  and estimates. `effective-config.gcode-comments` is an exact copy of that config block.
- `result.json`, `cli.log`, and `loader.txt`: original receipt, combined CLI log
  and runtime loader report. Keep them even when the structured warnings array
  is empty.
- `evidence.json`: input identities, observed profile-chain digests, exact command
  and warning channels. This is capture evidence, not an acceptance record.

Keep the temporary directories and raw results outside Git. Remove them when no
longer needed. No partial capture is published if extraction, execution or output
checks fail.

[build]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/.github/workflows/build_orca.yml#L732-L748
[cli]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp
