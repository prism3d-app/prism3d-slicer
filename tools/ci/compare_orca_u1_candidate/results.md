# Deterministic first-region selection: still blocked

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

The candidate reproduces **both native box streams** and one three-region
channel. Rotate that channel clockwise 90° and the candidate still differs
from native. This [#20](https://github.com/prism3d-app/prism3d-slicer/issues/20)
experiment neither replaces the [stock refusal](../compare_orca_u1.md) nor
qualifies a build under [SLC-0003](../../../docs/adr/0003-native-reference.md).

## What changed

Start with the locked stock OrcaSlicer 2.5.5 `worker`, not the
[instrumented build](../compare_orca_u1_trace/direction.md). Replace just
[the initial queue index][choice] in a [derived stage](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/compare_orca_u1_candidate/Dockerfile.append).
The C++ standard does not specify how a distribution consumes generator
values. Advancing the generator only for singletons would leave other
queues implementation-dependent: with two choices the stock worker picks
index **0** on the first draw, but Linux picks **1**.

The [candidate](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/compare_orca_u1_candidate/region.patch) uses [multiply-high with rejection](region_index.hpp)
for every nonempty queue, matching the pinned Linux libstdc++ 13 behavior.
For a 64-bit draw times the queue size, discard products whose low half is
below `2^64 mod size`; use the high half of the accepted product. Size one
consumes a draw. No new seed, orientation rule, rounding or post-processing.
The [build test](draws.cpp) compares 12,288 index/next-draw pairs over 12
queue sizes and a forced rejection between actual Linux `uniform_int_distribution`
and the wasm32 helper under Node. This targets this toolchain, not all C++
libraries. Retire the patch if upstream defines the mapping or the reference
changes; remeasure rather than transferring these results.

The [candidate lock](candidate.sha256) pins unchanged glue and a new
10,571,635-byte module. The box oracle is still the [original ELF](../../../engines/orca/native/reference.sha256).
A [separate native fixture](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/compare_orca_u1_candidate/channel.patch) changes only geometry and fixture
selection in a copy of `reference.cpp`, not the native core or settings.
It extrudes a 20 × 20 × 3 mm square with an 8 × 14 mm notch, 28 triangles.
The build checks this second ELF separately. The browser receives the
[verified positions](controls.sha256) in STL face order, not an imported project.

## Results in offline Chromium 161.0.8219.4 on ARM64

| Fixture | Stock worker vs native | Candidate vs native, twice | Native / candidate layer G1 count |
| --- | --- | --- | --- |
| Original box | Blocked, first command difference 107 | All 1,619 commands match | 1,252 / 1,252 |
| Box +30 mm X | Blocked, first difference 107 | All 1,619 match | 1,252 / 1,252 |
| Channel opens south | Blocked, first difference 110 | All 3,532 match | 3,022 / 3,022 |
| Channel opens west | Blocked, first difference 133 | **Blocked**, identical to stock | 3,022 / 3,021 |

Indices are zero-based. The [evidence tests](evidence.py) require the original
box comparison and six differing XYZ layers for stock. They check complete
G-code including comments and estimates, replacing only the generated
timestamp. No numeric tolerance. The channel has its own full-output hashes;
its estimates are not permitted as alternatives in the box gate.

The tracing-only worker reproduced stock. For layers 1, 2, 3, 11, 12, 13,
14 and 15 it reported **three regions** for both channels. The south
queue sizes were `2,1,2,1,1,2,1,2`; west had only `1`. West's first
executable difference is an `M73` position. The first different XYZ
(command 1773, layer 10) is travel immediately **before** `;TYPE:Sparse infill`:
`X34.347 Y45.13` native versus `X36.702 Y45.653` in both workers. The next
extrusion also differs. XYZ differences continue on layer 11. Trace
the [crosshatch clipping and connection steps][crosshatch] next; the
monotonic trace does not explain this discrepancy. Do not waive it.

## Settings are not independently verified

All four have the [same resolved and effective digests](../../../engines/orca/native/verify.py).
The resolved export agrees with the [published CLI observations][cli] on
Textured PEI selection (55 °C), four 0.4 mm nozzles, one Generic PLA,
two 220 °C entries, relative E and enabled input tower (off in G-code).
The full resolved SHA-256 still differs: `b92e016e…` here versus
`58c34c7bc67d32819dd3e2f138b445f6a337145efd3caae0ea646afb29bb93bf` there.
[CLI override tracking][overrides] and [plate mapping][mapping] are distinct
from [settings export][export]. Neither source inspection nor agreement
between two callers of the same helper proves parity with that export.
No matching 2.5.5 CLI export was available locally for a field-by-field diff.
Still needed: the independently pinned CLI run, warnings (the proof worker
discards them), wider semantic and workload checks. No claim about other
targets, toolchains, fine layers, resource limits or the app importer.

## Reproduce

Use the [proof setup and source/license inventory](../../../docs/orca-wasm-smoke.md),
Python 3.11+, native ARM64 Docker, the locally cached [direction probe's
Playwright image](../compare_orca_u1_trace/direction.md#reproduce-locally)
and an absolute `PW_CORE` directory for `playwright-core` 1.66.1.
From the repository root:

```sh
PW_CORE=/absolute/path/to/playwright-core sh tools/ci/compare_orca_u1_candidate/run.sh
```

The [runner](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/tools/ci/compare_orca_u1_candidate/run.sh) checks the locks before serving local modules to
network-disabled Chromium. Each slice uses a fresh worker. BuildKit may
reuse native exports; the browser runs anew. Inspect `browser.json`,
`native/` and `channel/` in the reported `target/` directory. Keep them
local; never print them. **Passing the experiment requires reproducing the
west failure**, not a successful qualification.

[choice]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillRectilinear.cpp#L2436-L2440
[crosshatch]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Fill/FillCrossHatch.cpp#L186-L237
[cli]: https://github.com/prism3d-app/prism3d/blob/e3ac339c77614f7a19626884f79b6149a4c77f83/docs/development/orca-u1-qualification.md
[overrides]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L4187-L4276
[mapping]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L6990-L7052
[export]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/OrcaSlicer.cpp#L6383-L6391
