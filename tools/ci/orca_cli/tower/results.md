# U1 rib fillets: exact release exports, not full warning parity

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

The `--tower` builds match all four [ledge fixtures](../support/results.md)
against the stock OrcaSlicer 2.5.5 ARM64 CLI: raw settings, entire G-code
except the generation timestamp, and both release warning channels. The
dual export now matches at **all 11,133 commands**, including 7,439 prime
tower deposits. Its normalized SHA-256 is still the [independent release
pin](../support/report.py) `461fdc69fd02e3b85cac05a384cfa541c437aadc1d2065063892086b2c79c5c9`.
Both fresh offline Chromium 161.0.8219.4 runs and the native `Print`
reference agree. **All four remain blocked** when comparing all warnings.

## Where the five coordinates changed

The difference precedes the first [brim offset][brim]. I traced the
341 input points of the final 16 × 16.5 mm tower, the 3,638 extruded
vertices in loop order and `writer.pos_rotated()` immediately after
each extrusion. The two #87 traces reproduced their respective refusal
digests. Spacing was identical (0.446349531412 mm to 12 decimal places).
Seven integer input vertices differed, then 309 extruded vertices. Only
five crossed a boundary at the [first three-decimal formatting][format].
The [later translation][integration] preserved those differences.

| Command | Axis | #87 failing path | Integer vertex component before → after (10⁻⁶ mm) | Local writer before → after (mm) | Final release word |
| ---: | --- | --- | --- | --- | --- |
| 1432 | Y | Native | 8892503 → 8892500 | 7.607 → 7.608 | Y232.086 |
| 2438 | Y | Native | 9912498 → 9912503 | 6.588 → 6.587 | Y231.065 |
| 3129 | X | Native | −3575500 → −3575499 | 19.576 → 19.575 | X39.063 |
| 3226 | X | WASM | 8791500 → 8791484 | 7.208 → 7.209 | X26.697 |
| 3565 | X | WASM | 8596493 → 8596506 | 7.404 → 7.403 | X26.891 |

Two independent math-library choices in [Orca's type-2 rib
rounding][round] explain this result:

1. At corner `(0,10754077)`, the clamped binary32 dot product is
   `0x1.6f90a6p-1`. Native `acosf` returned `0x1.8a3f5ep-1`. Evaluating
   `acos` in binary64 and narrowing once gives `0x1.8a3f5cp-1`, also
   observed in the old worker. Halving this changes the sine used to
   locate the arc center. [That change alone](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/tower/fillet.patch) moved six
   input vertices by one grid unit each and matched the entire release
   on native. `-ffp-contract=on` for `WipeTower2.cpp` alone did not.
2. For another fillet, center X `8428195`, radius `4725296`, the angle
   `0x1.35dfb2p+0` needs the ARM binary32 cosine `0x1.6910ep-2`.
   Multiplying gives `1666155.6034317017`, rounded by [Point][point] to
   `1666156`. A double cosine narrowed to float (`0x1.6910dep-2`) gives
   `1666155.462606907`, rounded to `1666155`. That reproduces the old
   worker's X `10094350` instead of `10094351`, and its two command
   differences when isolated on native. More precision everywhere is
   not the answer.

The [worker-only patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/tower/direction.patch) uses [Arm's reduced-range
polynomials](arm_trig.hpp) for the sine/cosine pair of the wrapped arc
angle. The coefficients and evaluation order are from [Arm optimized
routines][arm] under the MIT option. Native retains its own `std::sin`
and `std::cos`. Both use the same half-angle patch. No changes to the
offsets, writer, comparator, tool settings or compiler flags. This
establishes sufficient arithmetic for these inputs, not the release's
exact compiler or libm implementation, nor accuracy on arbitrary angles.

## Why `1000C001` is absent from the CLI receipt

The pinned Linux CLI [consumes slice statuses **before** `export_gcode`][export].
It checks the exported path for errors, but does not add the processor's
warning vector to [the `result.json` writer][receipt]. The vector is
populated [during processor finalization][finalize]. A successful receipt
does not establish whether the release binary produced that vector.

Read the [report](report.py) by phase:

| Phase | Evidence | Limit |
| --- | --- | --- |
| `validation` | The [native driver][native] rejects any `Print::validate` warning before export. Its successful export implies validation passed. | The [CLI logs validation warnings][validate]; the [launcher](../capture.rs) does not request a pipe or capture logs. The [worker sink][sink] merges nonempty validation messages with other events. Neither has a separate raw validation vector here (`null`). |
| `release` | CLI `warnings` and `plateWarning` (the plate's `warning_message`), native status callback, worker messages and page events. Only `unsupported` must report the [noncritical cantilever](../support/results.md#warning-admission-is-separate-from-matching-g-code). | Empty `[]` and `""` are affirmative observations for the three supported cases on those receipt fields only. Unexpected receipt fields are invalid evidence, not proof of silence. |
| `processor` | Native `GCodeProcessorResult.warnings` and both unfiltered worker vectors, including raw level, code, message and ordered parameters. The page must receive the tagged event after any status and before completion. | `processor.match` checks only these sources against the fixture. `processor.cli` is **`null`**, not an empty vector. This blocks every case, even if all other captures disappear. |

`processor.trigger` independently checks whether the **release inputs**
explain the expected parameters. For these pinned exports only, take the
maximum integer `S` from actual [M140 and M190 commands][bed], not nozzle
temperatures or the last bed command. Check resolved `temperature_vitrification`
for each zero-based slot and require a depositing tool per slot (T0,
also T1 for `dual`). This one-to-one mapping is specific to these fixtures.
The [upstream check][processor] includes a used filament if its nonzero
threshold is at or below the bed maximum. Here 55 °C reaches 45 °C:
expect `1000C001`, level `3`, `bed_temperature_too_high_than_filament`,
once with `["0"]` or `["0","1"]` for `dual`. The trigger is an explanation,
never a synthesized CLI warning. Unknown processor rows remain in the
report and fail comparison. This does not qualify [the separate adapter](https://github.com/prism3d-app/prism3d-slicer/pull/88).

## Reproduce

Use [the same prerequisites and verified offline launcher](../README.md#reproduce-locally).
The new stages derive from #87, build serially and require the new
[native](native.sha256) and [worker](worker.sha256) pins before slicing.
The release never sees a host mount or network. Keep exports local.

```sh
bun install --frozen-lockfile --ignore-scripts
sh tools/ci/orca_cli/run.sh /path/to/prism3d --tower
# Set out to the printed evidence directory.
python3 -B -m tools.ci.orca_cli.support.report "$out" dual
python3 -B -m tools.ci.orca_cli.tower.report "$out" dual
python3 -B -m unittest tools.ci.tests.orca_support_test
```

The runner requires both [old refusals](../support/evidence.py) and the
[new observations](evidence.py). Both dual reports exit 1 for different
reasons: #87 differs in geometry; the new report requires
`release.status = match`, `processor.match = true` and only the missing
CLI processor channel as a blocker. Missing evidence exits 2. Run
`--channel` separately for #78. No distinct polymers, physical purge,
resource qualification, printing or enablement are inferred. [#20](https://github.com/prism3d-app/prism3d-slicer/issues/20)
remains open.

[round]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/WipeTower2.cpp#L128-L196
[point]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Point.hpp#L208
[brim]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/WipeTower2.cpp#L2109-L2131
[format]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/WipeTower2.cpp#L958-L973
[integration]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode.cpp#L2007-L2069
[arm]: https://github.com/ARM-software/optimized-routines/tree/3752b981a6f3b89b5468476a87568a29fd9e0822/math
[processor]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/GCodeProcessor.cpp#L8459-L8489
[export]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L7207-L7276
[receipt]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L534-L608
[validate]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L7073-L7152
[finalize]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/GCodeProcessor.cpp#L4099-L4110
[bed]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/GCodeProcessor.cpp#L6942-L6956
[native]: ../../../../engines/orca/native/reference.cpp#L78-L90
[sink]: https://github.com/Muon-3D/muon3d-slicer-engine/blob/207d6dd47db10fa61afd51e854b8ffd54043943b/engine/bridge/slice_job.cpp#L477-L484
