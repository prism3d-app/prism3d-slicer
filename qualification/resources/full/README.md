# What happens after the first 50 layers?

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

**Both 700-layer exports matched native.** [Exact diagram reuse](../reuse/README.md)
avoided 6,291 constructions but still needed about 3.64 GB of linear
capacity during export. This [#21](https://github.com/prism3d-app/prism3d-slicer/issues/21)
diagnostic uses a separate serial wasm32 build, not a proposed browser
budget. The [stock no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14)
stands.

## Reproduce

```sh
bun test qualification/resources
sh qualification/resources/run.sh          # frozen 60 s refusals, both heights
sh qualification/resources/run.sh --reuse  # capped at 900 calls
sh qualification/resources/run.sh --full   # separate worker, off then on
```

Use the [reuse prerequisites](../reuse/README.md#reproduce) and native
ARM64 Docker with Buildx `--resource` (tested with BuildKit 0.35.2).
Use warm build caches: the base recipes have their own parallel builds;
the [additional targets](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/full/Dockerfile) use `-j1`. Inputs and the driver
can require network. Native slicing is a network-disabled build step
with an eight-minute timeout; BuildKit can cache the result. Each
browser arm runs in a fresh 5 GiB cgroup without extra swap, two CPUs
of quota, 512 tasks, read-only mount, no network. No cross-origin
isolation. Check exit status as well as `ready`, 14 jobs and `closed`
**per arm**. No uploaded inputs or saved browser output.

## What is held fixed

- One synthetic [mesh](../fixtures.mjs), 4,032 triangles, nine 140 mm
  knurls, one placement. OrcaSlicer 2.5.5, Snapmaker U1 0.4 mm,
  Generic PLA, 0.20 mm process. Not a 0.10 mm result.
- [One pinned worker](full.sha256) for both arms. Both retain the
  two fill-order controls from the earlier diagnostic, not changes
  credited to reuse. Admission still charges every Arachne wall call.
  The single-use diagram, equality check and repair exclusions are
  unchanged; graph construction and both path decisions still run.
- The [native fixture change](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/full/native.patch) selects the same STL and
  checks the larger file after export. It doesn't modify native
  libslic3r. Verify the ELF before running, the mesh and resolved
  settings against the previous controls, and the entire export, not
  just a layer count or command subset. Native's file-size check is
  **not** a bounded writer.
- [Only this diagnostic](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/full/limits.patch) links with a 4 GiB wasm32
  ceiling, starting at 256 MiB. The long browser job has 900 s from worker
  construction, 12,591 wall calls, 192 MiB output and 400 MiB cumulative
  logical MEMFS growth. The 512 KiB preset read guard stays in force.
  The probe checks each final block before `fwrite` and compares the
  captured stream to the file. The worker transfers the complete
  buffer to the page; [verification](check.mjs) hashes it there after
  worker close to avoid a second large serialization via Playwright.
  Normalize **only** the second-line generator timestamp to `<time>`,
  as for the small exports. No tolerance for skipped or reordered
  commands, metadata changes or a missing last byte.

## What to read

`memory` records worker time since ready and Wasm linear **capacity**
when the numeric progress callback runs. Progress is a milestone, not
percent complete. Compare the initial and last capacities with the
final `heapBytes`; there is no final reading for a terminated worker.
`currentBytes` and cumulative `peakBytes` come from the cgroup **after**
worker close and any page digest. The first job in each container is
the long one, so its peak includes startup, the browser, native file
verification in the driver, caches and hashing, but no retries.
Neither measure is a count of live allocations or proof of reclamation.

On each arm, run an exact-limit pair after the long job, even if it
failed (that still fails the replay). Cancel a second long job at the
original progress threshold and test a two-knurl control at five
boundaries: wall call 18, one byte
below complete output and scratch, allocation refusal and simulated
access loss. For pressure, reserve the current heap size then request
the full heap maximum, which cannot fit alongside existing allocations.
This is **not** a host OOM test or real revocation. Require zero delivered
bytes, retained input and worker close; require no open job files or
directories on the failures that unwind. Retry after each with a fresh
worker on the same page at exactly 18 calls, 327,329 output bytes and
712,667 scratch bytes. Each pair must match the prior native pin. None
of these small controls gets the longer deadline.

## Where the smaller worker stopped

On a shared Apple Silicon host (Linux ARM64, Chromium 161.0.8219.4),
native produced 149,463,694 bytes, 700 layers. The pinned native
digest after timestamp replacement is
`8ae02a0933dbe865159c458f1a1992c4db97e123a0d5b0b5577fdbf13c059076`.
Both frozen builds still timed out at 15% (60.004 / 60.009 s) and
cancelled at 5%, with no returned bytes and successful box retries.

An earlier link of the long diagnostic with `-sMAXIMUM_MEMORY=2048MB`
(glue `262235236548b76134e93343c6d6b9a8d2d5da92d268aef6c80e2ea4033291b0`,
Wasm `e723c42de82ba61884118204d60ae15783015f89c7b068502f675d2056716e0f`)
had 600 s and a 4 GiB cgroup. Both arms **failed** at 89% with zero
bytes returned. Off / on took 369.316 / 246.587 s and ended at
2,030,239,744 / 2,029,846,528 bytes of linear capacity. Without reuse,
all 12,591 wall calls completed, 83,968,412 first-pass bytes were
charged and no postprocessing block was attempted. No refused growth,
open job files, remaining jobs or cgroup OOM event on that arm.
This was a generic engine failure, **not** a typed allocation refusal.
Do not infer its precise cause from the heap size. The trial stopped
before recovery controls; the current replay attempts those even on
unexpected failure.

## Full-size observations

Both arms completed 6,300 single and 6,291 multiple inset calls.
Both returned the native length and digest above, including comments
and estimates. Both charged 299,117,005 scratch bytes: 216,029 before
G-code, 149,437,282 first pass and 149,463,694 postprocessing.

| Nine knurls, one sample each | Reuse off | Reuse on |
| --- | ---: | ---: |
| Diagram constructions / hits | 12,591 / 0 | 6,300 / 6,291 |
| Startup (s) | 1.321 | 0.392 |
| Voronoi construction (s) | 25.278 | 8.616 |
| Arachne including Voronoi (s) | 179.826 | 91.618 |
| Entire wall loop (s) | 198.587 | 103.642 |
| Slice including export (s) | 229.389 | 124.555 |
| Page elapsed (s) | 230.720 | 124.956 |
| Driver to worker close (s) | 230.751 | 124.971 |
| Final linear bytes | 3,640,852,480 | 3,640,459,264 |
| Cgroup peak bytes | 5,001,416,704 | 5,098,115,072 |
| Cgroup current bytes after close and digest | 494,575,616 | 601,440,256 |

This was a shared, **heavily contended** Docker host. Work overlapped
other builds and replays. Even in the separate 50-layer run, off / on /
on / off took 13.98 / 18.07 / 21.71 / 36.67 s to the wall refusal. A
CPU quota is not a reservation. Use construction counts and digests,
not differences in elapsed time, to compare the arms. The difference
in total elapsed time exceeds all of the off arm's Voronoi time.

With reuse off, capacity rose from 386,662,400 bytes at 80% to
2,030,239,744 at 85%, then to 3,640,852,480 at 90%. That last
1,610,612,736-byte jump is **after** the wall loop, across the
milestone where the smaller build failed. It would not fit in a
2 GiB heap. Saving diagram constructions alone doesn't address that
peak. Investigate export allocations separately before considering
more concurrency.

All 12 interruptions and refusals delivered zero bytes; all 14
exact-limit pairs matched the native pair digest. Both pressure
tests grew to 322,174,976 bytes and unwound. No cgroup OOM event.
This covers one synthetic plate and small recovery controls, not
warning equivalence, real host revocation, preview or other runtimes.

## Why not switch on threads?

The pinned port exposes `st`, `mt` and `mt64`. Two offline build
checks distinguish a compiler capability from a usable slicer:

1. CMake refuses `ENGINE_VARIANT=mt` with the cached `prefix-st`
   initial cache. This recipe has no `prefix-mt`. The serial TBB
   shim calls the range body once even at the `parallel_for` in
   `PrintObject::make_perimeters`.
2. `wasm-ld --shared-memory` accepts a fresh `-pthread` compile of
   `probe.cpp` but rejects its actual serial object for missing atomics
   or bulk memory. The check allows unresolved imports and runs neither
   fragment. Nothing threaded is exported or added to the worker.

A new build would need a separately pinned threaded dependency closure
(the port expects oneTBB 2021.12.0), `-pthread` throughout and a
reviewed shared-memory host with isolation, worker-pool bounds and
teardown. The global saved diagram and counters would race. Scope
reuse to a task, synchronize admission **before** work and aggregate
completed layers rather than treating layer index as progress. Measure
memory per concurrent task and repeat parity and interruption checks.
No thread speed estimate, threaded runtime or memory64 claim here.
