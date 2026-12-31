# Can the 700-layer export keep every move below 2 GiB?

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

**Yes: 1.793 GiB of Wasm linear capacity, with all 15,003,316 moves
and the same native export.** The job still exceeded 60 s. This
[#21](https://github.com/prism3d-app/prism3d-slicer/issues/21)
experiment is a separate serial wasm32 diagnostic, **not**
a product limit, a preview build or a change to the [stock no-go](../README.md).

```sh
bun test qualification/resources
sh qualification/resources/run.sh             # frozen deadlines
sh qualification/resources/run.sh --history   # control, then smaller records
```

Use the [full prerequisites](../full/README.md#reproduce) and warm
BuildKit caches. The [new stages](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/history/Dockerfile) verify the pinned
[compact worker](../export/compact.sha256) before rebuilding with `-j1`.
Changing a common header recompiles its consumers, not just one source
file. Each arm gets its own offline Chromium container (ARM64, two CPUs,
5 GiB, no extra swap). Only build inputs and driver acquisition need
network. Check the exit status and both `ready` / `closed` pairs.

## Where did the time go?

In the [original smaller-record run](#observations), Arachne alone took
84.04 s of the 115.972 s slice (about 72%). Even that one interval
exceeded the entire 60 s page budget. The [independent replay](https://github.com/prism3d-app/prism3d-slicer/issues/21#issuecomment-8208155946)
reported 146.13 s elapsed versus 111.39 s for the control. Those totals
don't tell us whether the difference arose during walls, move generation
or later. Don't attribute it to the record layout.

On a new `--history` replay, compare the two `costs` JSON lines by
`target`. Each summarizes **only the first successful 700-layer job** in
its container, after checking the arm's native comparison, refusals and
retries. Still require `closed` and exit 0. The [driver](../history-costs.mjs)
uses the existing worker clocks; neither binary changes.

`exclusiveMs` splits `sliceMs` into non-overlapping wall times:

- `loadToLoop`: from loading presets (1%) to `done = 0`, just before the
  serial layer loop. Worker startup is not part of the slice.
- `voronoi`, `otherSkeleton`, `paths`, `otherArachne`: add these for
  Arachne time. Add `otherLoop` for the whole perimeter loop. The raw
  [wall counters](../phases/README.md#reading-the-trace) are nested;
  e.g. Voronoi is already in skeleton time.
- `loopToGenerate`: final wall checkpoint to G-code generation (80%).
  `generateToLastLayer`: 80% to the last layer milestone (97%).
  `lastLayerToCollect`: 97% to result collection (98%). The
  [port](https://github.com/Muon-3D/muon3d-slicer-engine/blob/207d6dd47db10fa61afd51e854b8ffd54043943b/engine/bridge/slice_job.cpp#L184-L192)
  interpolates progress by layer. These are intervals between callbacks,
  **not** isolated move allocation, CRC or postprocessing timers.
- `outsideMilestones`: the remaining slice time before 1% and after
  98%, including final file comparison and cleanup. Keep these together:
  worker timestamps start at ready, slightly before the slice clock.

`cpu` reports container-wide cgroup v2 `cpu.stat` deltas (`usageMs`,
`throttledMs`, `throttledPeriods`) from before page dispatch through trial
return and worker closure, before hashing in the page. Compare these with
`elapsedMs` for context on scheduling. They include the driver and
browser, can span multiple CPUs, and don't isolate the worker or measure
all host contention. Don't subtract throttling from elapsed time. Compare
the same intervals across repeated runs on an otherwise idle host before
drawing performance conclusions.

## What is retained

The [control](history-control.sha256) uses the [segmented layout](../export/README.md)
and its 2,560 MiB ceiling. The [new worker](history.sha256) links at
**2,047 MiB**. Check `emscripten_get_heap_max()` in both, not just the
observed capacity after a successful slice. The [smaller layout](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/history/history.patch)
omits the preview color index, per-vertex copies of travel
distance, pressure advance, acceleration and jerk, and the unused
layer duration placeholder. `internal_only` takes the color byte's
place rather than occupying a separate aligned slot. The headless
fixture never requests a preview. Don't use this layout as a desktop
ABI or assume it can answer those visualization queries.

Travel totals still accumulate from `m_travel_dist`. The removed jerk
and acceleration calculations were for the stored visualization
fields, not the planner. The patch leaves both duration fields,
actual-speed interpolation, arc subdivisions, seam markers, extrusion
checks, statistics, printable area checks and line synchronization
intact. No quantization or early disposal of move data. Remove this
patch if the headless path needs those fields or upstream supplies
an equivalent representation.

Both workers [record a CRC-32](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/history/timings.patch) immediately before
postprocessing over **every** vertex in order: first-pass G-code ID,
move type, internal marker and the raw float bytes of both per-move
durations. No padding or host clock readings. This is a regression
check between Wasm layouts, not a cryptographic digest or a comparison
with native internal data. The independent [native check](../full/check.mjs)
still requires the same STL, resolved settings, 700 layers, `PRINT_END`
and SHA-256 of the entire export, including all commands and estimates.
Only the generator timestamp is normalized.

## What must pass

Use the same nine 140 mm knurls, Snapmaker U1, 0.4 mm nozzle, Generic
PLA, 0.20 mm process and exact diagram reuse as `--export`. The full
plate gets 900 s, 12,591 wall calls, 149,463,694 output bytes and
299,117,005 cumulative scratch bytes. Both arms run a fresh-worker
recovery pair after the first plate, cancellation, a refused wall call,
output and scratch refusals, allocation pressure and simulated access
loss. The smaller worker also repeats the **full** plate one byte below
each file limit, with an exact-budget pair after each. Require no
delivered bytes on failure, retained input, worker closure, zero cgroup
OOM events and no outstanding jobs or streams on return.

## Observations

One run on shared ARM64 Docker, Chromium 161.0.8219.4. Both first jobs
completed 6,300 diagram constructions and 6,291 hits. Both returned
149,463,694 bytes with native normalized SHA-256
`8ae02a0933dbe865159c458f1a1992c4db97e123a0d5b0b5577fdbf13c059076`
and charged 299,117,005 scratch bytes, including 149,437,282 in the
first pass. Both matched the control timing CRC-32 `668586106`.

| First job | Control | Smaller records |
| --- | ---: | ---: |
| Bytes per vertex | 96 | 72 |
| Vertex bytes alone | 1,440,318,336 | 1,080,238,752 |
| Linked maximum bytes | 2,684,354,560 | 2,146,435,072 |
| Linear bytes at 80% | 386,662,400 | 386,662,400 |
| At 89% | 1,292,632,064 | 1,067,712,512 |
| At 97% | 2,085,486,592 | 1,655,373,824 |
| Final linear bytes | 2,337,079,296 | 1,924,923,392 |
| Cgroup peak bytes | 3,365,744,640 | 3,332,689,920 |
| Startup (ms) | 348.7 | 295.2 |
| Slice including export (s) | 101.052 | 115.972 |
| Page elapsed / driver to close (s) | 101.410 / 101.421 | 116.278 / 116.294 |

At 149,463,693 output bytes the smaller worker refused the final
11,155-byte block before `fwrite`, after accepting 149,452,539 bytes.
At 299,117,004 scratch bytes the writer accepted the full stream but
MEMFS refused the same growth at 299,105,850 bytes charged. Both
full-plate refusals matched the control timing checksum and used
1,924,923,392 linear bytes. Across the 32 jobs, all 14 interruptions
and refusals delivered zero bytes, all 16 recovery pairs matched
native, and all cleanup and cgroup checks passed.

The vertex payload shrank by 25%. Linear capacity fell 17.6%, not
25%: it also includes other allocations, allocator overhead and
growth slack. The cgroup peak fell only 1.0% and remained **above**
2 GiB. It includes the driver, browser, file caches and hashing.
Worker closure is not proof of reclamation. This was not a speed test:
the smaller worker spent 84.04 s in Arachne alone. Both frozen builds
still timed out at 15% and cancelled at 5%, then recovered. No claim
about real access revocation or host OOM, warning parity, other
browsers, the fine build, threads, memory64 or production support.
