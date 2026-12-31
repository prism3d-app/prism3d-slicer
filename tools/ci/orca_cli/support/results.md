# U1 cantilever: three matches and two distinct prime-tower failures

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

For [#20](https://github.com/prism3d-app/prism3d-slicer/issues/20), compare
the official OrcaSlicer 2.5.5 Linux ARM64 CLI, the serial native core and
a fresh Chromium worker twice. All four cases agree on **every byte** of
resolved settings and the effective config block. Only the three single-slot
cases agree on the whole export after replacing the generation timestamp.
The two-slot comparison **must fail**.

| Case | Layers | Commands | Layer G1s | Support / interface deposits | Filament (mm) | Normal estimate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `unsupported` | 15 | 2,094 | 1,658 | 0 / 0 | 156.68 | 1m 47s |
| `tree` | 15 | 8,995 | 8,546 | 4,848 / 78 | 226.24 | 2m 40s |
| `supported` | 19 | 2,593 | 2,125 | 159 / 124 | 229.11 | 2m 10s |
| `dual` | 15 | 11,133 | 10,509 | 198 / 124 | 265.16 + 243.70 | 5m 26s |

## Inputs and controls

The [generated STL](ledge.py) is one closed, 20-triangle L-section at
X 33–57, Y 27–37, Z 0–3 mm. A 1 mm roof extends 16 mm beyond the foot.
All paths see `box.stl` as the object name. Verify the [mesh](mesh.sha256)
before slicing. The release and native loader get the binary file; the
worker gets its 180 float coordinates in face order, with no transforms.

Keep [#78's source, U1 leaves, toolchain and arithmetic](../channel/results.md).
The [native executable](native.sha256) uses contraction for VariableWidth,
Flow and clipper.engine, and calls `Print` directly. The separate
[worker](worker.sha256) starts at `geometry` and calls `run_slice`.
They share a [fixed configuration experiment](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/support/options.patch) and
[#65's metadata resize](../candidate/metadata.patch) before FFF defaults.
The independent [release capture](../capture.rs) uses CLI arguments instead,
not their resolver, settings files or outputs:

- `unsupported`: no overrides, one Generic PLA.
- `tree`: `--enable-support` (preset `tree(auto)`).
- `supported`: also `--support-type 'normal(auto)'`. Independent support
  heights interleave with the 15 model layers.
- `dual`: also `--support-filament 2 --support-interface-filament 2`
  and load Generic PLA twice. This is a two-colour, two-tool slice,
  **not** a test of different polymers or physical purge volumes.

## Warning admission is separate from matching G-code

Without supports, [Orca detects a cantilever][need] and raises
`SlicingNeedSupportOn` at `NON_CRITICAL` severity. The [Linux CLI][receipt]
returns success in non-strict mode. Both `warnings` (class
`slicing_warning_non_critical`, plate 1) and the plate's `warning_message`
contain the following exact text:

> It seems object box.stl has a floating cantilever. Please re-orient the object or enable support generation.

The [native callback](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/support/native.patch) checks type, severity and object ID.
The [worker reporter](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/support/worker.patch) posts the actual event to the page,
separately from serializing `SliceResult.warnings`. Both must say
`need_support_on` for `["box.stl"]` exactly once, with that text, and the
page must receive the event before the final result. All three supported
cases require empty channels. No other warning is admitted. This does not
check `--strict`, discarded launcher stdio or processor warnings the
bridge filters for non-Bambu printers. This is test-only worker glue,
not a new host import or permission.

## Two-slot refusal

`filament_map = 1,2`, `enable_prime_tower = 1`. The resolved flush matrix
has `[0,538,309,0]` per nozzle; in the export the first group becomes
`[0,161,93,0]` with multipliers `0.3,1,1,1`. After four startup T0 selects,
tools alternate T1/T0 five times on layers 1–10. Count layer G1 moves with
positive E and explicit X or Y under the active tool and `;TYPE:`. T0
prints 831 model deposits and 1,935 tower deposits. T1 prints all 322
support/interface deposits and 5,504 tower deposits. Each change adds an
E reset. Tool selection or an annotation alone cannot supply a deposit.

These are **all** differing lines after timestamp normalization, indexed
by zero-based executable command. All are layer 1 T1 `Prime tower`, inside
`WIPE_TOWER_BRIM_START` / `WIPE_TOWER_BRIM_END`. The other axis, E,
feeds, ordering, temperatures, estimates and comments agree.

| Command | Release | Native | WASM (both) |
| ---: | ---: | ---: | ---: |
| 1432 | Y232.086 | Y232.085 | Y232.086 |
| 2438 | Y231.065 | Y231.066 | Y231.065 |
| 3129 | X39.063 | X39.064 | X39.063 |
| 3226 | X26.697 | X26.697 | X26.696 |
| 3565 | X26.891 | X26.891 | X26.892 |

The [type-2 brim loop][brim] repeatedly offsets a polygon and extrudes
float vertices. The [writer][writer] formats XY to three decimals before
[integration][integration] parses, transforms and formats again. Next
compare the integer offsets and first formatted coordinates at those
five points. The 0.001 mm differences are not evidence of a particular
compiler flag or permission to round the comparison.

## Reproduce

Use the [existing ARM64 prerequisites and isolated release launcher](../README.md#reproduce-locally)
and [offline Chromium setup](../channel/results.md#reproduce-locally).
Run from the slicer root with the cached BuildKit stages. Incremental
compiles are serial. No host mounts or network during release slicing.

```sh
bun install --frozen-lockfile --ignore-scripts
sh tools/ci/orca_cli/run.sh /path/to/prism3d --support
python3 -B -m unittest tools.ci.tests.orca_support_test
# Set out to the printed local evidence directory.
python3 -B -m tools.ci.orca_cli.support.report "$out" tree
python3 -B -m tools.ci.orca_cli.support.report "$out" dual
```

The [regression](evidence.py) requires the exact positive observations
and both distinct blocked export digests. The [report](report.py) returns
0 for a match, 1 for disagreement, 2 for invalid evidence. It reports
raw and normalized worker repeats separately. Keep exports local. Run
`--channel` separately for the unchanged #78 matrix and earlier controls.
No resource qualification, printing, publishing or enablement follows;
[#14](https://github.com/prism3d-app/prism3d-slicer/issues/14) stands.

[need]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/PrintObject.cpp#L988-L1008
[receipt]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L7207-L7244
[brim]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/WipeTower2.cpp#L2109-L2131
[writer]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/WipeTower2.cpp#L958-L973
[integration]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode.cpp#L2007-L2069
