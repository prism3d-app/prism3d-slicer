# What runs behind 15% on the U1 knurls?

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

**15% marks the start of wall generation, not a fraction of completed
work.** The [scale replay](../probe/scale.md) repeatedly saw 15% at
the deadline. This separate Chromium diagnostic for [#21](https://github.com/prism3d-app/prism3d-slicer/issues/21)
measures the layers and Arachne calls still completing at that milestone.
The [#14 no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14)
stands. No faster toolpath, supported combination or product limit here.

## Reproduce

```sh
bun test qualification/resources
sh qualification/resources/run.sh --phases
```

Use the [scale prerequisites and containment](../probe/scale.md#reproduce):
native ARM64 Docker with BuildKit, two CPUs of quota, 4 GiB, no extra
swap, 512 tasks. Build inputs and the driver can require network; the
slice runs offline in the pinned Playwright 1.66.1 image. Expect JSON
lines for `ready`, 14 jobs, `closed` and exit 0. A crash, incomplete
trace, different refusal, OOM event or missing recovery fails the test.

The [appended stage](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/phases/Dockerfile) checks the [export probe](../probe/observations.md)
after its stock checks, applies a digest-checked [patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/phases/meter.patch)
and [meter](meter.hpp) and relinks serial wasm32 with one build job.
Only this mode runs the [new bytes](timed.sha256). Same OrcaSlicer 2.5.5,
U1 0.4 mm, Generic PLA, 0.20 mm process, one mesh, 512 KiB final output
and 4 MiB cumulative scratch ceilings. The [original deadline and
cancellation checks](../README.md) still use the frozen workers.

## Reading the trace

The [pinned source][object] emits 15% before restoring slices and
anchoring bridges. The next 25% is in `prepare_infill`, not necessarily
right after the layer loop. `walls` records:

- `done = -1` just after 15%, `0` immediately before the serial layer
  loop, then completed `Layer::make_perimeters` calls at 1, every 25
  layers and the last layer. `layers` is the actual vector size.
  `ms` is worker wall time since sending ready, not page startup.
- `single` and `multiple` count positive-inset `WallToolPaths::generate`
  calls during the loop. On these [fixtures](../fixtures.mjs) Arachne
  generates one inset per island, then multiple insets on all but the
  top layer. See the [single-wall top logic][islands]. They are **not**
  interchangeable: the first pass helps decide where to put inner walls.
- `arachneMs` times [generation][generate], including the
  `SkeletalTrapezoidation` constructor (`skeletonMs`) and the subsequent
  `generateToolpaths` call (`pathsMs`). `voronoiMs` is the
  [diagram construction][diagram] **inside** `skeletonMs`. Don't add
  nested times. All counters are cumulative, not per sample. Timers
  include scheduling, JIT and instrumentation, not just CPU time.

The worker posts checkpoints during the synchronous call so termination
doesn't erase the last completed sample. The [checks](check.mjs) require
an ordered prefix with consistent counts and timers. The page's 60 s
deadline still starts at worker construction. No inference about the
unsampled tail, final heap, files or cleanup inside a killed worker.

## Observations

One run on Apple Silicon, OrbStack, Linux arm64 Chromium 161.0.8219.4,
non-isolated tab. Rounded milliseconds. Each row used a fresh worker.
Loop time is the last checkpoint minus `done = 0`. For the last two
rows these are **prefixes**, not completed slices.

| Knurls | Wall layers observed | Single / multiple | Loop | Arachne | Page elapsed | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 × 1 mm | 5/5 | 5 / 4 | 213 | 188 | 994 | 184,132 bytes |
| 9 × 1 mm | 5/5 | 45 / 36 | 654 | 583 | 1,621 | Output limit |
| 1 × 5 mm | 25/25 | 25 / 24 | 439 | 395 | 1,210 | Output limit |
| 9 × 5 mm | 25/25 | 225 / 216 | 2,812 | 2,419 | 4 MiB scratch limit |
| 9 × 140 mm, 450-call cap | 25/700 | 225 / 225 | 2,427 | 2,067 | 3,489 | Wall limit |
| 9 × 140 mm, no call cap | 475/700 | 4,275 / 4,275 | 56,386 | 49,661 | 60,001 | Deadline |

Changing only Z left triangle counts unchanged (448 per shell) but
increased the wall work. At a fixed height, nine shells multiplied the
call count by nine. The 5 mm plate's last layer needs only the single
pass, unlike layer 25 on the 140 mm plate. Times don't scale exactly:
host load and startup varied. Use counts, not a fitted time per layer.

Without the call cap, startup took 253 ms. The worker reported 15% at
767 ms after ready, entered the layer loop at 768 ms and finished
layers 25, 100, 200, 300, 400 and 475 at 3,201, 11,028, 24,362, 38,129,
49,094 and 57,154 ms. **8,550 Arachne calls accounted for 88% of the
observed loop**. Of those 49,661 ms, 22,021 went to skeleton construction
(including 10,309 in Voronoi) and 19,204 to `generateToolpaths`.
This localizes the delay to repeated wall work, before infill and
export. It isn't evidence of an infinite loop, a single expensive
diagram or a file write stall. Don't project these times onto the
uninstrumented build, 0.10 mm, other browsers or a different machine.

## Refuse work before export

Rather than dropping a pass or reusing geometry without parity evidence,
the diagnostic can bound calls **before** entering the expensive work.
450 admits 25 complete non-top layers of nine islands × two calls. It is
a test boundary, not a time guarantee or a limit on the cost of a call.
The guard is active only during the perimeter loop: infill can also use
Arachne. Remove the instrumentation when the adapter can account for
this work directly.

- The capped long job refused call 451 after the same 25 layers the
  uncapped job completed in 2,433 ms of loop time. It unwound with
  216,029 scratch bytes charged, no first-pass or final writes, no
  open job streams or job directories, and zero bytes delivered.
- Two × 1 mm knurls took exactly 18 wall calls. A limit of 17 rejected
  call 18; a limit of 18 allowed the complete export. All six failures
  delivered zero bytes, retained the mesh and were followed in the same
  tab by a successful exact-limit pair (327,330 bytes, five layers,
  712,669 scratch bytes). Worker closure was checked before each retry.
- Container peak through tab close was 1,832,067,072 bytes including the
  driver, browser and caches, with zero cgroup OOM events. Not a heap
  measurement, physical OOM test, rendering or toolpath parity check.

[object]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/PrintObject.cpp#L536-L646
[islands]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/PerimeterGenerator.cpp#L2724-L2870
[generate]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Arachne/WallToolPaths.cpp#L493-L581
[diagram]: https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Arachne/SkeletalTrapezoidation.cpp#L342-L392
