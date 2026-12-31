# Monotonic region direction: diagnostic only

**Historical only.** Commands and build files refer to the
[retired experiments at `7e49db8`, not the current release control](../README.md).

The [four-surface comparison](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52785895664/job/163386409273)
failed on both bottoms. Each single 40-span path agreed on attributes
but had 14 reversed and 26 different spans by index. Only 18 spans were
shared ignoring order and direction. Both tops matched exactly, 29 paths
each. No gap entities were reported. Keep these [scan controls](../scan/README.md)
and the ordered gate. The [stock direction finding](../../../tools/ci/compare_orca_u1_trace/direction.md)
does not establish a cause for Snapmaker.

## Test one decision

Snapmaker [starts a new generator](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2910-L2915)
for a monotonic search. The first trial [samples an index and then an orientation](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2423-L2428).
An index of zero does not tell us whether the distribution consumed a
draw. And the first orientation need not win: compare the
[relative costs](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2171-L2182)
and [strict shortest-path choice](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2542-L2563).

Instrument (`instrument.sh`) the original unit in native `Print` and its
verified prefix in the standalone WASM build. Preserve the actual sampler,
orientation expression, seed, costs and search. The [probe](draw.hpp)
compares engine states before and after the index call. Preview two values
on a copy, split into high/low words so no 64-bit precision is lost. Record
queue size, index, consumption (zero, one or unknown), first direction,
region count, both relative costs, trial count and selected direction.
The native build has no intervention. Only a separate WASM mode can
advance one draw after each index call, and only when that call selected
the sole entry without consuming a draw. Never change a seed or inject
an expected orientation.

## Collect proposed identities

From the repository root with native ARM64 Docker and BuildKit, Python
3.11+ and curl, run `sh engines/snapmaker-orca/run.sh --draw-build`
or dispatch `experiment=snapmaker-draw-build`. Verify all previous
locks. Compare the `draw-observer` and `draw.wasm` hashes and sizes on
two fresh jobs at the same SHA before considering a diagnostic lock.
No candidate execution, AppImage acquisition, lock updates or uploads.
This is not a change to a production engine or evidence of qualification.

## Replay after review

The [diagnostic lock](draw.sha256) records the matching results from
[163400163703](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52789912620/job/163400163703)
and [163400120007](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52789899977/job/163400120007)
on `9fa7289feb2519e193b0b3620bd50fdfdd8b9a15`. Both verified the wall,
fill and scan pairs, then reported 61,061,248 bytes for `draw-observer`
and 226,172 bytes for `draw.wasm`. Neither build ran the probes.

Use the [scan replay prerequisites](../scan/README.md#compare-the-locked-pair),
including amd64 translation and frozen Bun dependencies, or dispatch
`experiment=snapmaker-draw`:

```sh
bun test engines/snapmaker-orca/draw/compare-draw.test.mjs
sh engines/snapmaker-orca/run.sh --draw
```

1. Keep the original native scan observer as the independent reference.
   Run the traced native probe separately with the same presets and
   loader and diagnostic checks. Require byte-identical geometry, project
   and stage records and equal G-code after the existing date-only
   normalization. Read two trace rows per exterior layer, in the fixed
   original-then-moved plate order. Keep both release repetitions.
2. Run the unchanged locked scan module for each of the four surfaces.
   Require the traced baseline to reproduce its entire word stream. Use
   a fresh worker for every invocation, including a bad trace digest
   refusal and each isolated intervention. Require 33 closed workers.
   No native path, preview, selected direction or cost enters a worker.
3. Interpret the `draw` section of each `Solid scan:` record. Require one
   region and queue entry, index zero, identical generator previews and
   a first index draw count (`consumed`) of one on native and zero on
   WASM. Check `first` against the actual preview selected by that count
   plus the intervention. `costs` are low/high relative lengths. If the
   first trial costs zero it must win immediately; otherwise inspect
   `trials` and `selected` separately. Only the intervention may report
   `advanced`, one per trial. Its preview and costs must not change.
4. `interventionOrdered` compares **all** adjusted extrusion attributes,
   path breaks and ordered XY points with the uninstrumented native run.
   A changed first direction alone is not a causal result. Check whether
   the intervention reproduces the native selection and complete path
   stream in both placements and whether the tops remain unchanged.
   Never substitute this diagnostic for the locked scan: the original
   exact gate still fails on any mismatch, even if the intervention works.

No claims about larger queues, internal infill, gap fill, browser
classification, travel, G-code or other distributions follow. Retain
the [diagnostic, warning and provenance blockers](../README.md).

## Observed result

The [ARM64 replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52792477559/job/163409042757)
on `3f1cd19` reproduced all controls, closed 33 workers and failed the
original ordered gate on both bottoms. With identical generator previews
the singleton selection consumed one draw natively and none in WASM.

| Surface at both placements | Relative costs | Native first → selected | Browser first → selected | Intervention first → selected |
| --- | --- | --- | --- | --- |
| Layer 0, bottom | `0, 0` | 0 → 0, one trial | 1 → 1, one trial | 0 → 0, one trial |
| Layer 14, top | `0.15072154998779297, 0` | 0 → 1, two trials | 1 → 1, one trial | 0 → 1, two trials |

Only the isolated intervention matched the complete native pattern
stream on all four surfaces. That motivates the separate
[uninstrumented build](../singleton/README.md); it does not test it.
