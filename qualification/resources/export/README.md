# Where does the 700-layer export grow?

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

**A single move-vector growth added 1,610,612,736 bytes of linear
capacity.** The compact worker finished with 35.8% less capacity and
the same native export. It still needed more than 2 GiB and 60 s.

This [#21](https://github.com/prism3d-app/prism3d-slicer/issues/21)
diagnostic compares **two separately pinned serial workers**, not a
new engine selection or a proposed resource budget. Keep the
[original measurement](../full/README.md) and the [stock no-go](../README.md).

```sh
bun test qualification/resources
sh qualification/resources/run.sh             # both frozen deadlines
sh qualification/resources/run.sh --export    # trace, then compact
```

Use the [full prerequisites](../full/README.md#reproduce) and warm
BuildKit caches. The [added stages](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/export/Dockerfile) check the previous full
worker before patching and build with `-j1`. Changing the move type in
a common header rebuilds its dependents, not just the export routine.
Only build inputs and driver acquisition may need network. Check the
exit status and the JSON lines, including `ready` and `closed` per target.

## What changes

- [Trace](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/export/trace.patch) measures capacity before and after `push_back`
  and the time planner's `resize` in `GCodeProcessor.cpp`. Retain the
  largest move-vector reallocation, not a sum of all allocations.
  Sample final element count and `sizeof(MoveVertex)` just before
  `run_post_process` in **both** builds.
- [Segmented storage](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/export/segments.patch) replaces this one vector with
  `std::deque`. Random access and iteration order are retained; growth
  adds blocks instead of relocating every existing vertex. This also
  keeps Orca's internal actual-speed vertices, which aren't separate
  G-code commands. Don't skip planning, statistics, extrusion checks or
  synchronization to save space. The bridge and preheating iterator
  declarations must agree with the new type even on this fixed job.
- [Printable area](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/export/capture.patch) previously accumulated the non-custom
  extrusion XYs per object and filament, copied them to a temporary
  vector and copied that into a polygon just for `bounding_box()`.
  Accumulate integer extrema instead. Keep the original transformation,
  rounding, custom path, height and exclusion checks. `merge(point)`
  marks a singleton defined, which distinguishes empty input. Rebuild
  from min/max before testing containment so a point or axis-aligned
  line still has the same undefined box as `BoundingBox(points)`.
- [Single capture](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/export/capture.patch) keeps both MEMFS passes and changes
  the build-local copy of `export_bounded` to reserve the known fixture
  limit at the first admitted nonempty write. This avoids repeated
  string growth while the move list is live. Reserving an arbitrary
  product ceiling would be inappropriate for a small output.
  Instead of reading a second full string after slicing, hold the job
  directory through comparison, check the file's
  size, each 64 KiB chunk (including a short tail) and EOF. Swap the
  completed capture into the worker output only on success. The worker
  still copies from linear memory to a transferable buffer. This isn't
  zero-copy export, and it doesn't reduce logical scratch.

## What the replay requires

Use the same 0.20 mm Snapmaker U1 recipe, nine-knurl mesh, fill controls
and exact reuse as the earlier full worker. Each container runs offline
Chromium with two CPUs, 5 GiB and no additional swap. The full job runs
first, with 900 s, 12,591 wall calls, 149,463,694 output bytes and
299,117,005 cumulative scratch bytes. Match the native STL, settings
and **entire** 700-layer file with only the generator timestamp
normalized by [the existing gate](../full/check.mjs). Each target then
runs the same six interruptions/refusals and seven exact-budget recovery
pairs as `--full`, with the original 60 s deadline.

Only the compact worker repeats the **full plate** twice, once one byte
below output and once one byte below scratch. Require the exact final
rejected block or file growth, not a generic engine error or timeout.
Run an exact-budget pair on the same page in a fresh worker after each.
Verify retained mesh, no output on failure, worker close, zero cgroup
OOM events and, when the worker unwinds, no remaining jobs or open files.

## Earlier failed trial

An intermediate 2 GiB build with segmented moves and chunk comparison
but **without** incremental bounds or the output reservation (glue
`08953d80a1383d7bbca4e038e3536f287d54d63f19db6d65e49e90acc0d3a91d`,
Wasm `c96d1c24bc3bebc42140b5dc6502f263756abc1968fd6ea3f9c000d0dede03f3`)
failed at 97%, with 2,147,483,648 linear bytes and the full first pass
but no postprocessing writes. Generic failure, not a typed refusal or
cgroup OOM. No delivered bytes, remaining jobs or open streams; all
seven recovery pairs passed. The next trial links with **2.5 GiB**
instead of the trace's 4 GiB. Do not infer a minimum viable ceiling
or attribute that failure to a particular allocation.

## Full replay observations

One run on shared Linux ARM64 Docker, Chromium 161.0.8219.4. Both
[trace](trace.sha256) and [compact](compact.sha256) completed 6,300
diagram constructions and 6,291 hits, keeping 15,003,316 moves at 96
bytes each (1,440,318,336 bytes of elements alone). The traced vector
grew from 8,388,608 to 16,777,216 slots. Immediately around that growth
the heap went from 2,029,846,528 to 3,640,459,264 bytes: the increase
equals the **whole new allocation**, not just the extra slots.

| Nine knurls, first job in each container | Trace | Compact |
| --- | ---: | ---: |
| Startup (ms) | 316.6 | 223.5 |
| Slice including export (s) | 103.776 | 98.667 |
| Page elapsed / driver to close (s) | 104.105 / 104.128 | 98.901 / 98.915 |
| Linear bytes at 80% | 386,662,400 | 386,662,400 |
| At 89% | 2,029,846,528 | 1,292,632,064 |
| At 90% | 3,640,459,264 | 1,393,688,576 |
| At 97% | 3,640,459,264 | 2,085,486,592 |
| Final linear bytes | 3,640,459,264 | 2,337,079,296 |
| Cgroup peak bytes | 4,908,335,104 | 3,370,717,184 |
| Current bytes after close and digest | 549,482,496 | 660,946,944 |

Both returned 149,463,694 bytes and native SHA-256
`8ae02a0933dbe865159c458f1a1992c4db97e123a0d5b0b5577fdbf13c059076`
after timestamp normalization. Both charged 216,029 bytes before
G-code, 149,437,282 first pass and 149,463,694 postprocessing.

- With 149,463,693 output bytes, compact refused the last 11,155-byte
  block **before** `fwrite` after accepting 149,452,539 bytes.
- With 299,117,004 scratch bytes, the writer accepted the entire stream,
  but MEMFS refused the same 11,155 bytes at 299,105,850 charged.
- All 14 refusals and interruptions delivered zero bytes. All 16
  exact-budget pairs matched native. No cgroup OOM event. The frozen
  no-flag replay still timed out at 15% at both heights, cancelled at
  5%, recovered and remained `blocked` in the #7 parser.

The first-job cgroup peak fell 31.3%, but includes Chromium, driver,
verification, caches and hashing. Linear capacity isn't live memory;
worker close doesn't prove reclamation. This comparison measures the
combined changes, not a per-change saving or a speedup. It doesn't
establish warning parity, host OOM or real access revocation recovery,
preview, other browsers, fine layers, threads or production support.
