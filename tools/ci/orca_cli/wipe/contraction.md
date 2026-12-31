# Can the same contraction flags produce different feeds?

> **Historical experiment.** The modified build commands are retired.
> `7e49db8` was the last revision with both build stages. The standalone
> probe below is not a build procedure. These results are not evidence
> for current builds.

**Yes, for the earlier box control.** With the same `-ffp-contract=on`,
Clang emitted separate multiply and add instructions for baseline x86-64
and a fused instruction for AArch64 in the [isolated expressions](contraction.cpp).
The difference crosses the #71 feed formatter boundary. This is not a
measurement of the pair or nine-knurl driver. Both full-output failures
in [#20](https://github.com/prism3d-app/prism3d-slicer/issues/20) remain.

## What was isolated

The [native core](../../../../engines/orca/native/CMakeLists.txt) defaults to
`-ffp-contract=off`. The [wipe](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/orca_cli/wipe/Dockerfile.append) and
[plate](../../../../engines/orca-adapter/reference.Dockerfile) stages select
`on` for three translation units. This permits contraction within an
expression; it does not require a fused result or enable a CPU feature.
The probe uses runtime operands and no Orca headers, shims or linker.

| Unit and operation | Separate | Fused |
| --- | ---: | ---: |
| `VariableWidth.cpp` [width conversion](results.md#why-the-difference-appears-at-a-wipe), binary32 mm | `0x1.ae145p-2` | `0x1.ae1452p-2` |
| `Flow.cpp` non-bridge area at those widths, narrowed to binary32 | `0x1.34e732p-4` | `0x1.34e734p-4` |
| Box feed at 0.98 flow ratio and 12 mm³/s cap, before cooling (mm/min) | 9741.909541474113 | 9741.90857903816 |
| `Flow.cpp` [grid spacing](../channel/results.md), binary32 mm | `0x1.a0d97cp-2` | `0x1.a0d97ap-2` |
| Clipper2 [interior Y](../channel/results.md), truncated | −7,227,259 | −7,227,258 |

For the box, preserve the call boundary of
[`unscale<float>`](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/libslic3r.h#L138):
round `377079 × float(1e-6)` first. The contraction of interest combines
**height × corner** with that spacing, not the scale with a rounded
correction. At either fixed width, fusing only the binary64 subtraction
inside `Flow::mm3_per_mm` leaves the narrowed area unchanged. The
[test](../../tests/orca_wipe_test.py) checks this separately. Changing
width is sufficient here to change a three-decimal feed from `9741.910`
to `9741.909`. Cooling can rewrite a wall feed but leave its wipe intact.

For the #78 controls, the spacing change gives the previously measured
crosshatch pitches 2,930,973 and 2,930,972. The intersection uses the
same rounded `t` on both sides; the fused result is one binary64 step
closer to zero before the cast. These are two independent ways to change
geometry in the [channel matrix](../channel/matrix.sh), not evidence that
either particular intersection or pitch occurs in nine knurls.

## Reproduce without an engine build

From the repository root, run the numeric regression with Python 3.11+
and a native C++17 compiler. The [driver](contraction_main.cpp) prints
width, area, feed, spacing and Y before truncation in hexadecimal. The
first row uses ordinary arithmetic; the second uses explicit `std::fma`
for width, spacing and Y even when automatic contraction is disabled.
The regression checks both rows against [#71](width.py) and
[#78](../channel/decisions.py) with no tolerance.

```sh
python3 -B -m unittest tools.ci.tests.orca_wipe_test
```

For the code generation comparison use a Clang with both backends. This
only emits assembly; it does not execute a translated binary.

```sh
src=tools/ci/orca_cli/wipe
for target in x86_64-linux-gnu aarch64-linux-gnu; do
    for mode in off on; do
        echo "$target $mode"
        clang-19 --target="$target" -std=c++17 -O2 -DNDEBUG -fsigned-char \
            -ffp-contract=off -ffp-contract="$mode" -S "$src/contraction.cpp" -o -
    done
done
```

Observed with Debian Clang 19.1.7 for both targets. Also repeated the
x86-64 compilation with the [pinned AMD64 emsdk](../../../../engines/orca-adapter/amd64.py)
Clang 24.0.0git (`a06d9165905ce89b5ffef2bbb84c886d60a9b8bf`).
That compiler has x86 and WebAssembly backends, not AArch64.

| Target | `off` | `on` |
| --- | --- | --- |
| x86-64 baseline | `mulss/addss`, `mulsd/addsd` | same separate instructions |
| x86-64 with `-mfma` (probe only) | `vmulss/vaddss`, `vmulsd/vaddsd` | `vfmadd231ss`, `vfmadd231sd` |
| AArch64 baseline | `fmul` then `fadd` | `fmadd` (S for width/spacing, D for area/Y) |

In each fused build the scale multiply in `bead_width` and final
multiply in `bead_area` remain separate. On an FMA-capable x86-64 host
I also ran the following with each compiler, first as written and then
adding `-mfma` **only** to the kernel compilation. Only the combination
of `on` and `-mfma` made the ordinary row equal the fused row. This is
a probe control, not a proposed engine flag or a reason to require FMA.

```sh
src=tools/ci/orca_cli/wipe
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for mode in off on; do
    clang-19 --target=x86_64-linux-gnu -std=c++17 -O2 -DNDEBUG -fsigned-char \
        -ffp-contract=off -ffp-contract="$mode" -c "$src/contraction.cpp" -o "$tmp/kernel.o"
    c++ -std=c++17 -O2 -ffp-contract=off "$src/contraction_main.cpp" "$tmp/kernel.o" -o "$tmp/probe"
    "$tmp/probe"
done
```

## Test the hypothesis against the actual plates

At `6b8c712c`, the [ARM64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52886706772/job/163728598859)
and [AMD64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52886720226/job/163728648064)
traces identify different feed words, not their magnitudes or inputs.
For pair layer 2, measure the two internal-solid feeds (68, 662), outer
wall (643) and wipe (650); for nine layer 4 start at outer wall 265.
Compare tool, scaled spacing, height, width, area, effective flow, cap,
writer speed and final feed. If operands match, evaluate both width
roundings at those operands and check whether the observed area and feed
follow. If the cap does not bind, this feed prediction does not apply.
Inspect the actual object instructions before attributing any change to
contraction. For the later sparse-infill extrusion and XY changes, compare
the first grid cuts and intersection decisions separately. A matching
feed alone cannot explain them.
