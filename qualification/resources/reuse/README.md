# Can Arachne do less work without skipping a wall pass?

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

**Reuse the diagram, not the walls.** The [phase replay](../phases/README.md)
found that the single and full passes dominate a nine-knurl wall loop.
An exploratory cache of finished paths and inner contours keyed by exact
prepared polygon and all wall settings got no hits on the first 25 layers
of nine knurls. Rather than relax equality, this [#21](https://github.com/prism3d-app/prism3d-slicer/issues/21)
diagnostic moves the comparison inside the skeleton constructor.

## Reproduce

```sh
bun test qualification/resources
sh qualification/resources/run.sh --reuse
```

Use the [scale setup](../probe/scale.md#reproduce), plus Node (tested with
24) for fixed STL generation and Python 3.11+ for the native pins.
Build inputs and driver acquisition may need network. The [appended
stages](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/reuse/Dockerfile) build the ARM64 reference and serial wasm32 diagnostic
separately, with one build job for each new target. BuildKit can reuse
native exports. Slicing runs offline. Only digests and counters leave
the temporary replay directory. Check exit status, `ready`, 24 jobs
and `closed`. This does not replace the unmodified two-height replay,
the phase deadline test or the [stock no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14).

## What is equal?

- [Orca 2.5.5][skeleton] constructs one segment for every consecutive
  pair of points in each prepared polygon, in order, closing the loop.
  The only other input to [diagram construction][diagram] is the repair
  flag, fixed at its upstream default `true` in both arms. A source index
  must identify the same edge, so even a rotated start point is different.
- The [patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/reuse/reuse.patch) lets the next construction consume one
  [saved diagram](diagram.hpp) only inside the serial perimeter loop,
  for one polygon of 3–256 segments, with identical ordered integer
  points and `REPAIR_NOT_NEEDED`. A miss discards the previous diagram.
  Keep the original diagram alive through read-only traversal; don't
  copy its internal pointers or retain the temporary segment references.
  One disposable worker owns the state. Not safe for parallel jobs.
- Rebuild the half-edge graph and generate paths on **both** calls.
  Beading, transition parameters, inset count, layer height and top
  surface decisions are not diagram inputs. Neither a wall nor its
  inner contour is cached. Wall admission and accounting precede reuse.
  `builds` counts constructions, `hits` counts avoided constructions,
  `voronoiMs` times actual construction, and the enclosing `skeletonMs`
  includes the lookup. No time threshold is asserted.

## Full-output gate

Both arms use the [same worker](reuse.sha256), derived from the checked
phase worker with the [region](../../../tools/ci/compare_orca_u1_candidate/results.md)
and [arc ordering](../../../tools/ci/compare_orca_u1_crosshatch/results.md)
experiments held fixed. Those two fill changes are necessary controls
for known stock differences, **not** savings attributable to reuse.
The [original native executable](../../../engines/orca/native/reference.cpp)
supplies two boxes. A [fixture-only variant](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/reuse/native.patch) loads the
three generated knurl STLs with the unchanged Linux core and settings.

The [checks](check.mjs) require identical STL bytes, the original
resolved preset export and pinned full G-code digests from native and
each worker. Replace only the generator time on line two. Commands,
comments, estimates, configuration, line endings and final bytes count.
All use stock OrcaSlicer 2.5.5, Snapmaker U1 0.4 mm, Generic PLA and
0.20 mm. No evidence for other settings, warnings discarded by the proof
worker, independent CLI settings agreement or production qualification.

| Complete fixture | Layers | Builds off → on | Hits on | Native bytes |
| --- | ---: | ---: | ---: | ---: |
| Box, original and +30 mm X (each) | 15 | 29 → 15 | 14 | 84,071 |
| One short knurl | 5 | 9 → 5 | 4 | 184,133 |
| Pair | 5 | 18 → 10 | 8 | 327,329 |
| Taper | 5 | 9 → 9 | 0 | 375,258 |

The taper has the short knurl's 448 triangles but shrinks top XY by
15% about (50, 50). This exposes top surface. Its four second calls
are single insets on different inner outlines, not full passes on
the same outline. Reusing by call number or triangle count would fail.

## Same work budget on the long job

Run the original nine × 140 mm mesh in off/on/on/off order in the
same tab. Stop at call 901, after 50 of 700 layers (450 single and
450 full calls). The cap buys a repeatable comparison before export,
not a time guarantee. Use the last completed checkpoint minus the
`done = 0` checkpoint for loop time. All arms retain the 60 s page
deadline, 512 KiB output, 4 MiB scratch and 512 MiB linear-memory limits.

After each refusal, start a fresh worker and require a complete pair
matching native at the exact budgets measured without reuse (18 calls,
327,329 bytes out, 712,667 scratch). Also refuse one byte below each
byte budget with reuse enabled, then cancel a long job. Require no
delivered bytes, retained inputs and worker closure on all seven
failures; check stream and directory cleanup on the six that unwind.
There are no final counters for the terminated worker.

### Observations

Offline Linux ARM64 Chromium 161.0.8219.4, non-isolated tab, shared
Docker host, two CPUs of quota, 4 GiB without extra swap. Wall-clock
milliseconds rounded, in execution order. As in the phase replay,
Voronoi time is inside skeleton time, which is inside Arachne time.

| Reuse | Builds | Voronoi | Skeleton | Arachne | Loop | Page to refusal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Off | 900 | 1,468 | 3,367 | 7,483 | 8,521 | 10,239 |
| On | 450 | 734 | 2,453 | 6,341 | 7,370 | 8,927 |
| On | 450 | 836 | 2,880 | 7,501 | 8,636 | 10,197 |
| Off | 900 | 2,015 | 4,705 | 11,178 | 12,763 | 15,219 |

All four refused before any G-code write with 216,029 scratch bytes
charged. Both one-byte refusals stopped at a 65,130-byte final block.
Cancellation reached 5%. All 17 returned exports matched native,
including every recovery. Peak cgroup memory through tab close was
1,845,309,440 bytes including the driver, browser and caches; no OOM event.

**The reduction in diagram builds is real; a whole-job speedup is not
established.** One enabled loop took longer than the first disabled
loop. The other skeleton work and path generation remain. These are
prefix measurements, not native parity on a 700-layer export or proof
that it fits the deadline. Keep deadlines and write limits independent
of reuse. Retire this patch if the segment ordering, repair or diagram
ownership changes; remeasure on any other build or browser.

[skeleton]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Arachne/SkeletalTrapezoidation.cpp#L356-L465
[diagram]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Geometry/Voronoi.cpp#L34-L79
