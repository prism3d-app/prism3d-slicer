# U1: one width bit accounts for all 14 wipe feeds per box

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

Both box placements now match the **complete** pinned OrcaSlicer 2.5.5
Linux ARM64 release exports, including all 1,619 commands, estimates and
effective configuration. Only the generator timestamp is normalized.
The channels still fail. This [#20 experiment](https://github.com/prism3d-app/prism3d-slicer/issues/20)
does not change the frozen builds, the [#65 refusals](../candidate/results.md)
or the [no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14).

## Controlled native comparison

Apply the same [single-slot initialization](../candidate/initialize.patch)
and [trace](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/wipe/trace.patch) to two disposable copies of the native reference.
Keep the same Clang, `-O2`, serial shims, STL, profiles and G-code writer.
The first uses the native recipe's `-ffp-contract=off`; the second sets
`-ffp-contract=on` **only for `VariableWidth.cpp`**. This recompiles one
object before relinking. The [build](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/wipe/Dockerfile.append) checks each ELF
and the [regression](evidence.py) compares each complete box export:

| Placement | Off: matches #65 worker, not CLI | On: matches CLI, not #65 worker |
| --- | --- | --- |
| Original | `c3af92a99ebf07f9a92d59492e61f6b006ba8dce3dd66e40f5c41577b48d8a3e` | `2e1f25cfd728faabcbf0d78de5541e6aa376d5be0e645987f6b2b24237740353` |
| +30 mm X | `b2ebea462e09f875b73f9d3bfd18f660098ae108ed0d134439318607712058b3` | `361d06ca320e8d18f713320d456e2bed4d7cf64ea3bc46f1aab06dfa5d0241ce` |

This establishes a sufficient source-level explanation, not the release
binary's exact compiler invocation. The upstream [Linux job][job] selects
[Clang][clang]. The CLI ran only through the [pinned launcher](../README.md);
neither its binary nor its inputs were instrumented.

## Why the difference appears at a wipe

1. [Arachne][arachne] passes thick lines to [the width conversion][width].
   On layers 2–15 the four outer edges each have scaled spacing `377079`.
   `unscale<float>` gives `0.3770790100097656` mm. To recover bead width,
   Orca adds `height * float(1 - π/4)` to this spacing. With contraction off
   the product rounds to binary32 before addition. A fused multiply-add
   rounds once. The printed `;WIDTH:0.419999` hides the difference.
2. [Flow][flow] computes the rounded rectangle area and narrows it to float.
   [GCode][ratio] applies the 0.98 filament ratio. The [volumetric cap][cap]
   of 12 mm³/s binds before the requested 200 mm/s. The [numeric check](width.py)
   predicts each native trace value exactly, not by fitting the output.

   | Trace value | Separate | Contracted |
   | --- | ---: | ---: |
   | Width (binary32, mm) | `0x1.ae1450p-2` | `0x1.ae1452p-2` |
   | Area (binary32, mm²) | `0x1.34e732p-4` | `0x1.34e734p-4` |
   | Wall and wipe feed (mm/min) | 9741.909541474113 | 9741.90857903816 |
   | Exported wipe | `G1 F9741.91` | `G1 F9741.909` |

3. The [writer][writer] saves the wall feed before [formatting][format].
   [Role-based wiping][wipe] takes that speed, divides by 60 and converts
   back. [Cooling][cool] can subsequently rewrite the wall feed without
   rewriting the wipe. On layer 2 both walls read `G1 F3281`, but command
   232 after `;WIPE_START` exposes the rounding boundary. The first layer
   uses a different height and a lower requested speed.

## Explicit operation in the worker

The [patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/wipe/fused.patch) uses float `std::fma` at the three equivalent
spacing-to-width conversions, not a global fast-math flag, feed correction
or change to the comparator. Applying it just at line 78 matched both
boxes but left two south wipes and other internal fill feeds unchanged.
The [pinned final worker](worker.sha256) (10,583,191 bytes of WASM) matched
the contracted native core on **all four** meshes twice in offline
Chromium 161.0.8219.4. All 790 resolved settings and the 740 effective
lines still match the release. The observed warning channels remain empty,
with the [same limitations](../candidate/results.md#independent-release-comparison).

| Mesh | Changed vs #65 (wipe / other feed lines only) | Release result | First different command / XYZ |
| --- | ---: | --- | --- |
| Original | 14 / 0 | match | — |
| +30 mm X | 14 / 0 | match | — |
| South | 16 / 16 | blocked | 468 / 1008 (layer 4) |
| West | 13 / 12 | blocked | 133 / 722 (layer 3) |

The changed feed counts and preceding markers agree with the CLI, including
two south `F10500.908` → `F10500.907` changes. Counts do not prove path
parity. Both channels first differ at `M73`; the south sparse connection
and west triangle still diverge on the [same layers](../candidate/results.md#independent-release-comparison).
Changing width arithmetic did not move a single XYZ. The next investigation
should trace the path choices independently. No inference about other
geometries, toolchains, multi-material slicing, performance or enablement.

The [cross-target contraction probe](contraction.md) isolates what
`-ffp-contract=on` permits on baseline x86-64 and AArch64. It uses these
box operands and the later channel controls, not new engine traces.

## Reproduce locally

Use the [same ARM64 prerequisites and cached inputs as #65](../candidate/results.md#reproduce).
From the slicer root, with the pinned Playwright image already local:

```sh
bun install --frozen-lockfile --ignore-scripts
sh tools/ci/orca_cli/run.sh /path/to/prism3d --wipe
python3 -B -m unittest discover -s tools/ci/tests -p '*_test.py'
```

The opt-in runner repeats the settings and initialized-worker regressions.
The extra native and WASM stages run sequentially with `-j1`. Inspect
`separate/`, `contracted/`, `worker.json` (#65) and `fused.json` in the
reported local directory. Set `out` to that directory. The regression
requires both remaining refusals; the [strict report](../candidate/report.py)
itself returns 0 for either box, 1 for either channel, 2 for invalid input.
Omit `--fused` to reproduce #65's four blocked results. Keep exports local.

```sh
python3 -B -m tools.ci.orca_cli.candidate.report "$out" original --fused
python3 -B -m tools.ci.orca_cli.candidate.report "$out" west --fused
```

[job]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/.github/workflows/build_orca.yml#L708-L713
[clang]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/build_linux.sh#L123-L126
[arachne]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Arachne/utils/ExtrusionLine.cpp#L299-L306
[width]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/VariableWidth.cpp#L77-L90
[flow]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Flow.cpp#L226-L236
[ratio]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode.cpp#L9524-L9527
[cap]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode.cpp#L9696-L9699
[writer]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCodeWriter.cpp#L861-L872
[format]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCodeWriter.cpp#L1692-L1700
[wipe]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode.cpp#L685-L730
[cool]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/CoolingBuffer.cpp#L983-L1019
