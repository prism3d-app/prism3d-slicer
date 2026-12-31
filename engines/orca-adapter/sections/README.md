# Exact section reuse in the serial Orca SDK

The [#139 extent SDK replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52776515514/job/163354315192)
reduced the measured container peak, not the nine-knurl elapsed time.
Its first and repeat downloads took 214.16 and 216.73 s. Subtracting
successive `endMs` values puts **190.19 and 193.14 s in `process`**
versus 21.92 and 21.80 s in `export`. These are observed SDK phases,
not isolated engine timers. The 60 s watchdog still fired at 40%.

The [#131 path replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52763418731/job/163309691197)
breaks down a **different worker**. Even with its Voronoi reuse and
junction views, the `paths` arm spent 94.35 of 125.59 s in the
perimeter loop. The mutually exclusive `costs` fields were:

| Interval | Seconds |
| --- | ---: |
| Voronoi | 10.56 |
| Other skeleton construction | 20.84 |
| Path generation | 31.54 |
| Other Arachne | 16.48 |
| Other perimeter work | 14.93 |

The extent SDK doesn't have either #131 optimization. Instead of
assuming those timings transfer, test whether an exact repeat across
layers can avoid **both** skeleton construction and path generation.
Neither a hit rate nor a speedup is established for this candidate.

## Boundary and controls

The [patch](sections.patch) wraps just the [skeleton and raw path call](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Arachne/WallToolPaths.cpp#L527-L574)
in the serial `PrintObject::make_perimeters` loop. Both upstream
single- and multi-inset passes, outline preparation, factory construction,
stitching, short-line removal, inner contours, simplification, top-surface
selection, ordering and layer cancellation checks stay in place.
The cached function receives no job reporter or profile handle. Its
internal Boost warning/error logs are below the SDK's existing fatal-only
log level. It must not be used for a build that surfaces those messages.
No validation, print-status or processor warning path is modified.

The [#131 warning against cross-pass reuse](../../../qualification/resources/paths/README.md#change)
still applies. **The same geometry is not enough.** A single inset can
widen a bead where the full pass adds one. The two passes have their own
entries even if their outlines and first few output points coincide.
Do not key by layer number: the [effective parameters](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Arachne/WallToolPaths.cpp#L47-L104)
already reflect first-layer minimum width, and [the caller](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/PerimeterGenerator.cpp#L2690-L2802)
sets the top/bottom flag and selects each inset count. A hit returns
from `Cache::generate`, not `WallToolPaths::generate`. The build checks
that every byte following the original raw generation call, beginning
with stitching, still immediately follows the cache call. In particular
the caller still tests the top zone against the actual neighboring slices.

- The [key](cache.hpp) includes the ordered prepared integer polygon
  (including its starting point), **all** explicit beading inputs,
  including the pass's maximum bead count, the skeleton parameters
  and coordinate scale. It also compares the original inset count, layer
  height and every `WallToolPathsParams` field, including top/bottom
  policy and unscaled transition settings. Two policy values that round
  to the same scaled distance still miss. Compare floating inputs by
  representation. No hash-only lookup, translation, rotation, rounding
  or layer prediction.
- The first encounter stores a deep copy. The second **regenerates**
  the whole section and compares every ordered inset, line, odd/closed
  flag and junction (point, width and perimeter index). Disagreement
  throws; it is never a reason to relax comparison or return a hit.
  Subsequent matches return a fresh copy, never a mutable shared graph.
- Only one polygon of 3–256 points and an initially empty destination
  are eligible. Keep at most 24 entries in FIFO order, each with at most
  four nonempty insets, 64 nonempty lines per inset and 16,384 junctions
  total. This bounds retained element counts, **not** peak RAM. Bypass
  other inputs; leave allocation failures to the existing job boundary.
  Destroy the cache on loop exit or unwind, before infill and export.
  Never share it across objects, retries or threads.
- [Private evidence](../sections.ts) counts `calls` at this boundary
  inside the loop, `checks` for matching regenerations and `hits` for
  actual copies from checked entries. On completed jobs `calls - hits`
  is the count of real generations, including bypasses and checks. The
  counter snapshot precedes any test-only conformance invocations.
  No change to the SDK protocol or public settings.

Remove or re-audit on upstream changes to graph inputs, determinism,
output ownership or diagnostics. A change in allocation order could
affect downstream choices. Only the exact complete-export checks can
rule out drift on the tested plates.

## Build-only digest collection

Use the [SDK prerequisites](../README.md#reproduce) and native ARM64
Docker, or dispatch `orca-sections-build` on a reviewed branch:

```sh
python3 -B -m unittest tools.ci.tests.orca_sections_test
bun test engines/orca-adapter tools/ci/tests/engine-replay.test.js
sh engines/orca-adapter/build.sh --sections
```

The [build](Dockerfile) extends the compact link, not the native oracle.
The launcher first verifies all four compact and extent files, checks
the compact link again in the build stage, checks the pinned sources,
header and exact patch, and rebuilds into `target/orca-sections`.
Compare the **last four** records (`catalog.json`, `plate.mjs`,
`plate.wasm`, `test.worker.js`) from two independent jobs at one SHA.
Require the same catalog as extent and different loader, Wasm and worker.
This command never writes a lock or runs the candidate.

The [section lock](../sections.sha256) records the reviewed proposals
from [job A](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52843076221/job/163581398416)
and [job B](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52843096400/job/163581454644)
at `2acee43f8be648eb27f876e37d219ca1c6e1a3fd`. All 12 ordered digest
records agreed on distinct ARM64 runners. The first eight matched the
[compact](../compact.sha256) and [extent](../extent.sha256) controls.
This establishes build identity only, not output or performance.

The synthetic [cache test](cache_test.cpp) with nine repeating inputs,
two independent passes, distinct top/bottom policy and a single-pass
last layer exercises 12,591 calls, 18 checks and 12,528 hits. Negative
controls vary one key field at a time (one representable step for
floating inputs), shift and reverse point order, and change one coordinate.
Real prepared polygons, first-layer settings and capacities
may differ. This is a work-count control, not browser evidence.

## Capacity comparison

Use `orca-extent-capacity` and `orca-sections-capacity` on fresh ARM64
runners at the **same head SHA**, or with the [full SDK prerequisites](../README.md#reproduce):

```sh
sh engines/orca-adapter/verify.sh --extent --capacity /path/to/prism3d > target/extent.json
sh engines/orca-adapter/verify.sh --sections --capacity /path/to/prism3d > target/sections.json
```

Both commands require the historical launcher checkout. No short section
replay or fallback to a control. The verifier checks the four rebuilt
artifacts before launching Chromium, then verifies the capture identities
and includes the section inputs in `buildSha256`. Require both runs to
exit zero with `status: blocked`, native settings and exact normalized exports (including
the 149,460,362-byte SDK plate), warnings including `1000C001`, the
blocked release matrix, extent retirement without scratch refunds,
one-byte refusals, 2,047 MiB Wasm ceiling, 5 GiB container, normal
60 s watchdog, cancellation, worker closure and exact-budget recovery.
Report any changed refusal outcome as a failed comparison.

`capacity.sections` (`sections` in the workflow summary) records `nine`
and `wide` after exact count agreement across each download and retry.
Expect 12,591 and 81 calls respectively: nine islands, two passes except
on the final layer. Every check needs two real generations. Require
positive checks and hits for `nine`; don't impose the synthetic hit count
or assume a hit on just five layers. All three wide export refusals
must show the same work as their control. The interrupted 700-layer
worker does not return counters. `generations` includes checks, initial
encounters and bypasses. Counters are not wall times.

Compare `native`, `normalized`, both `runs[].output.bytes`, scratch and
worker identities in the workflow summaries before interpreting timing.
For each first download and exact retry separately, subtract
`memory.startup.endMs` from `memory.process.endMs` for observed process
time. Compare `elapsedMs`, Wasm `capacity` and whole-container `peakBytes`
too. Do not infer a general speedup from a single pair or a lower work
count. No qualification, deadline change or enablement.

## Paired standalone SDK comparison

Dispatch `orca-sdk-sections-native` for two fresh jobs per architecture.
For a single native host, use the [SDK prerequisites](../README.md#reproduce)
and run `sh engines/orca-adapter/verify.sh --sdk-sections amd64` (or
`arm64`). No application checkout or release launcher is involved.

Each host rebuilds and verifies the segmented, compact, extent and
section locks before launching either browser. Only the segmented and
section workers run. Each gets a separate offline Chromium container,
the same packed caller and the [full SDK exercise](../README.md#full-standalone-sdk-comparison).
The two native drivers run once each, outside both containers. The original
AMD64 discrepancies must still appear as negative controls.

Check all nine recipes, including plate, preset, override and runtime
identity. Verify each variant's module, adapter and manifest digests
before excluding just those three fields from the within-host comparison.
Require identical normalized exports, estimates, warnings and refusals.
The cross-host comparison retains both sets of build pins and the checked
section work counts. A missing or changed control is a failure.

Compare `nine` elapsed times, phase boundaries and `peakBytes` by
variant within each job. The segmented worker always runs first. This
measures the combined compact history, extent storage and section changes
on these fixtures, not section reuse alone or a general speedup. A green
result still records the normal-budget failures and remains blocked.

### Separating scratch exhaustion from the watchdog

In [one AMD64 job](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52975366501/job/164021178195)
the first optimized download matched but the standard attempt returned
`limit` instead of `timeout`. The original log cannot identify which
limit fired. The [repeat](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52975366501/job/164021178054)
hit the watchdog during export at 92% progress.

Read `nine-deadline attempt` for the actual standard result. After
the exact retry and the common 36-worker peak measurement, the paired
section run uses a 37th worker for `nine-scratch`. Keep the 512 KiB
output and 8 MiB scratch limits but use the expanded 900 s deadline.
Require the same section work, no file, positive first-pass bytes, no
postprocessing and a refused growth exceeding remaining scratch space.
The logged peak after this probe is cumulative, not probe-only memory.

The separate probe does **not** replace the standard run. Even a
confirmed scratch refusal on the standard attempt fails the required
timeout comparison. Check the attempt counters before interpreting a
failure; a generic `limit` alone is insufficient to attribute it.
