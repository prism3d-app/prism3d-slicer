# U1 channels: two rounding boundaries change the path

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

The [experimental worker](worker.sha256) matches the complete pinned
OrcaSlicer 2.5.5 Linux ARM64 release exports twice in offline Chromium
161.0.8219.4. Only the generator timestamp is normalized. This is evidence
for [#20](https://github.com/prism3d-app/prism3d-slicer/issues/20), not
qualification. The [stock no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14)
and [#71 channel refusals](../wipe/results.md) still stand.

| Fixture | Commands | Layer G1s | XY deposits | Travel | Wipes | Filament |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original and +30 mm X, each | 1,619 | 1,252 | 574 | 441 | 30 | 91.97 mm |
| South | 3,524 | 3,014 | 2,028 | 569 | 43 | 289.84 mm |
| West | 3,525 | 3,015 | 2,033 | 565 | 42 | 289.79 mm |

## Independent native interventions

Start from #71's initialized, width-contracted ARM64 channel core. Apply
only an [observation patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/channel/trace.patch). With the same Clang, `-O2`,
serial execution, STLs and settings, switch `-ffp-contract` from `off`
to `on` independently for [two translation units](matrix.sh). Check
each [ELF](native.sha256) before slicing. The table shows **remaining**
XYZ differences against the independently admitted release, not against
another worker. Command indices are zero-based.

| Native variant | South | West |
| --- | --- | --- |
| `neither` | 1008, layers 4–11 | 722, layers 3, 10, 11, 13 |
| `spacing` (`Flow.cpp`) | match | 722, layers 3 and 13 |
| `clipping` (`clipper.engine.cpp`) | 1008, layers 4–11 | 1773, layers 10 and 11 |
| `both` | match | match |

The [regression](evidence.py) requires `neither` to reproduce the entire
#71 worker exports, not just the first different XYZ. It checks both
partial interventions, including the full west export digests. With
spacing alone west has the right **number** of moves but still traverses
two triangles differently. Both factors together match both CLI exports.
This establishes sufficient changes, not the release build's exact flags.

### South 1008 and west 1773: the crosshatch grid

[Flow][flow] subtracts `height × float(1 − π/4)` from the 0.45 mm width.
At 0.2 mm height, rounding the product separately instead of rounding
once changes one binary32 bit. [Crosshatch][grid] scales the spacing,
divides by the binary32 density (15%), truncates to an integer, multiplies
by 1.08 and truncates again. The [numeric check](decisions.py) predicts:

| Rounding | Spacing (mm) | First cut | Final pitch (10⁻⁶ mm) |
| --- | --- | ---: | ---: |
| Separate | `0x1.a0d97cp-2` | 2,713,864 | 2,930,973 |
| Contracted | `0x1.a0d97ap-2` | 2,713,863 | 2,930,972 |

The grid changes **before** the [arc ordering experiment](../../compare_orca_u1_crosshatch/results.md).
[Connection scoring][scores] tests length order, then forward and reverse
contour orders. Only a strict improvement replaces the incumbent.

- South layer 4: scores change from `9/10/10` to `10/10/10`. Length
  order now wins instead of forward contour. After the wipe, travel
  starts toward `X41.028 Y43.813` instead of `X41.74 Y34.013`.
- West, final layer-10 fill: `10/10/10` becomes `9/10/10`. Forward
  contour now wins. Travel goes to `X34.87 Y45.653` instead of
  `X34.347 Y45.13`. The earlier layer-10 bridge anchoring pass is
  separate; the trace checks all eight passes on each mesh.

### West 722: the nearest corner of an internal solid loop

On layers 3 and 13 [Clipper2][hit] intersects a vertical edge from
`(9233985,9233985)` to `(9233985,-9233985)` with a diagonal from
`(9312095,-7149149)` to `(7149149,-9312095)`. The rounded binary64
parameter is `0x1.c85dbdff152e1p-1` in both traces. Separate multiplication
and addition give exactly `-7227259` for Y. A fused multiply-add gives
`-7227258.999999999`, one representable step toward zero. The **cast**
truncates that to `-7227258`. Matching release arithmetic is not a claim
that this is the more accurate integer intersection.

The [concentric fill][loop] rotates each closed loop to the vertex nearest
the local origin. Before contraction, `(8984385,-7743479)` and
`(7743479,-8984385)` tie; the [nearest-point scan][nearest] retains the
later vertex, index 2. After contraction those vertices are
`(8984385,-7743478)` and `(7743480,-8984385)`. Index 0 wins. The first
travel changes from `X50.743 Y28.016` to `X51.984 Y29.257`. The trace
checks both intersections and both loop rotations.

## Worker and limits

The [worker patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/channel/geometry.patch) uses float `std::fma` in the spacing
calculation and double `std::fma` for the two coordinates of interior
integer intersections. No global compiler switch, fixture lookup, path
rewrite or change to the comparator. These operations are shared beyond
the traced paths. Remeasure on other geometry and toolchains before
considering any broader use.

The 10,583,212-byte WASM uses #71's unchanged glue. All 790 resolved
settings, 740 effective lines, commands, estimates and comments agree
with the [release pins](../candidate/report.py). Observed warnings are
empty, with the [same limitations](../candidate/results.md#independent-release-comparison).
No positive warning, multi-material slice, runtime budget, other engine
or printer was tested. No package or enablement decision follows.

## Reproduce locally

Use [#71's ARM64 prerequisites, cached stages and pinned offline launcher](../wipe/results.md#reproduce-locally).
From the slicer root:

```sh
bun install --frozen-lockfile --ignore-scripts
sh tools/ci/orca_cli/run.sh /path/to/prism3d --channel
python3 -B -m unittest discover -s tools/ci/tests -p '*_test.py'
```

The runner includes the settings, initialized-worker and wipe checks.
The new native and browser stages build serially with `-j1`. Inspect
`matrix/{neither,spacing,clipping,both}` and `geometry.json` under the
reported local directory. Set `out` to that directory and keep exports
local. The strict report returns 0 for all four with `--channel`, 1 on
both channels with `--fused`, and 2 for invalid reference inputs.

```sh
python3 -B -m tools.ci.orca_cli.candidate.report "$out" south --channel
python3 -B -m tools.ci.orca_cli.candidate.report "$out" west --fused
```

[flow]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Flow.cpp#L207-L213
[grid]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillCrossHatch.cpp#L196-L213
[scores]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillBase.cpp#L1857-L1932
[hit]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/deps_src/clipper2/Clipper2Lib/include/clipper2/clipper.core.h#L954-L976
[loop]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillConcentricInternal.cpp#L66-L80
[nearest]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Point.cpp#L206-L228
