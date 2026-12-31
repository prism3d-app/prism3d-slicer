# West-facing channel: a tie between two boundary connections

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

The [region-only worker](../compare_orca_u1_candidate/results.md) clips
the same lines as native. It joins them differently. A second, separately
[pinned worker](workers.sha256) matches the complete native exports for
both boxes and both channels twice in offline Chromium 161.0.8219.4 on
ARM64. This [#20](https://github.com/prism3d-app/prism3d-slicer/issues/20)
experiment does **not** change the [stock no-go](../compare_orca_u1.md),
the native references or the earlier west refusal.

## Where the paths split

1. In OrcaSlicer 2.5.5, [crosshatch][hatch] rotates the boundary, generates
   the pattern, clips it and removes small remnants. The [trace](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/compare_orca_u1_crosshatch/trace.patch)
   records the actual scaled coordinates. In the final layer-10 pass, the
   contour and all 13 pattern lines match. Both sides produce the same 12
   clipped lines, in the same direction and order, and keep all 12.
2. [Fill::connect_infill][order] enumerates arcs along the contour from
   each eligible endpoint to its next neighbor. Endpoint `2i` is the front
   of filtered line `i`, `2i+1` its back. The 24 input arc lengths match
   bit for bit. Line 1857 sorts by **length alone**. `std::sort` need not
   preserve the order of equal keys. For the seven arcs of binary64 length
   `414f9fbee23f0ea0`, the starting endpoints are:

   | Linux libstdc++ 13 | Emscripten libc++ |
   | --- | --- |
   | `23 21 20 19 16 15 12` | `23 12 15 16 19 20 21` |

3. Orca also scores two orders along the contour. On the first layer-10
   call ([bridge anchoring][anchor]) and layers 4–9, the initial orders
   score 8 and 9 joins respectively. Both yield to the same 10-join order.
   On the [actual layer-10 fill][fill] all three orders score 10 on both
   targets. Only a strict improvement replaces the first order.
4. [Joining consumes endpoints][take]. Linux takes `16 → 20`; the worker
   has already taken `12 → 16` when it reaches 16. The remaining open
   ends change the [hook direction][hook] at endpoint 1. Before rotating
   back, the first connected line starts at `(-369876,11867816)` on Linux
   and `(1665196,10572496)` in the worker.

The first different XYZ is travel just before `;TYPE:Sparse infill` at
zero-based command **1773**: `X34.347 Y45.13` vs `X36.702 Y45.653`.
The earlier layer-10 feed is 6194 vs 6193 after [cooling][cooling].
The last sparse extrusion ends at `X35.975` vs `X49.298`, both `Y28.347`.
On layer 11 only two wipe and 23 travel coordinates differ; the paired
extrusion values agree. Progress markers also move. Total filament is
289.81 vs 289.82 mm despite the same 2m 23s estimate.

**Intervention:** run one instrumented copy of the channel ELF twice.
The control reproduces the native export. `U1_SWAP_PAIR=1` swaps only
the priority of arcs 16 and 12 after scoring, when tied and 16 precedes
12. The [tests](evidence.py) require unchanged earlier passes, both
worker polylines and the complete blocked west export. The endpoint IDs
are diagnostic only, never part of the candidate.

## Candidate and limits

The [patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/compare_orca_u1_crosshatch/ties.patch) changes just the initial arc sort on top of #57,
not clipping, costs, contour alternatives or G-code. A trial breaking
ties by descending endpoint index matched west but broke **both boxes**.
Instead the [ordering helper](arc_order.hpp) follows the pinned Linux
partition behavior for finite lengths: median of the second, middle and
last samples, two inward scans exchanging equal keys, stable insertion
within partitions of at most 16. Compare the build image's
`/usr/include/c++/13/bits/stl_algo.h` lines 81–102 and 1848–1950 with
the SDK's `__algorithm/sort.h` lines 717–825 (different pivot and equal-key
handling). The [build check](orders.cpp) compares complete endpoint
permutations for 2,880 vectors, including all-equal keys and sizes on
both sides of 16 and 24, between actual Linux `std::sort` and wasm32.

| Input | #57 | Region + arc ordering, twice | Native commands / layer G1s |
| --- | --- | --- | --- |
| Original box | Match | Match | 1,619 / 1,252 |
| Box +30 mm X | Match | Match | 1,619 / 1,252 |
| South | Match | Match | 3,532 / 3,022 |
| West | Blocked: 3,531 / 3,021 | Match | 3,532 / 3,022 |

The new 10,572,585-byte WASM uses unchanged glue. Comparisons normalize
only the generator timestamp. West's executable SHA-256 changes from
`ae23e40b73b41648ee744ad787e8f4a667c9b8037016730bfa6f4221f2040bea` to
`63c96d6cb0ddc773e152ddb89262db2dadb92b7bc7fffb8d810ecad8507d184a`.

This is a compatibility experiment, **not** an upstream ordering policy.
The sort is shared with other fills. If recursion exhausts its depth
budget, the helper uses stable sorting, not Linux's heap fallback. A
separate forced-depth test verifies stability, not parity in that case.
Prefer an upstream explicit tie rule; retire
and remeasure on a toolchain or upstream change. No conclusion about
other meshes, fine layers, warnings, CLI settings parity, browser limits
or qualification under [SLC-0003](../../../docs/adr/0003-native-reference.md).

## Reproduce locally

Use the [stock setup and license inventory](../../../docs/orca-wasm-smoke.md),
native ARM64 Docker with BuildKit, Python 3.11+, Bun 1.4.4 and the cached
[Playwright image](../compare_orca_u1_trace/direction.md#reproduce-locally).
From the repository root:

```sh
bun install --frozen-lockfile --ignore-scripts
sh tools/ci/compare_orca_u1_crosshatch/run.sh
```

The [appended stages](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/compare_orca_u1_crosshatch/Dockerfile.append) inherit the locked controls.
The [runner](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/compare_orca_u1_crosshatch/run.sh) first repeats #57 unchanged, including the stock
refusals. Its second offline browser run mounts the crosshatch trace as
`instrumented` and the new worker as `candidate` and `repeat`. Inspect
`browser.json`, `hatch.json` and `trace/` under the reported `target/`
directory. BuildKit can reuse native runs. Keep exports local; never print.

[hatch]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillCrossHatch.cpp#L186-L242
[order]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillBase.cpp#L1843-L1933
[anchor]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/PrintObject.cpp#L3402-L3418
[fill]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/Fill.cpp#L1528-L1533
[take]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillBase.cpp#L1935-L1979
[hook]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillBase.cpp#L2048-L2079
[cooling]: ../compare_orca_u1_trace/direction.md#follow-the-decision
