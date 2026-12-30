# What happens after the first 50 layers?

This [#21](https://github.com/prism3d-app/prism3d-slicer/issues/21)
diagnostic keeps [exact diagram reuse](../reuse/README.md) fixed and
changes the observation window. The [stock no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14)
stands. This is a serial wasm32 experiment, not a browser budget.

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
the [additional targets](Dockerfile) use `-j1`. Inputs and the driver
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
- The [native fixture change](native.patch) selects the same STL and
  checks the larger file after export. It doesn't modify native
  libslic3r. Verify the ELF before running, the mesh and resolved
  settings against the previous controls, and the entire export, not
  just a layer count or command subset. Native's file-size check is
  **not** a bounded writer.
- [Only this diagnostic](limits.patch) links with a 4 GiB wasm32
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
failed (that still fails the replay). Cancel a second long job at the original progress threshold
and test a two-knurl control at five boundaries: wall call 18, one byte
below complete output and scratch, allocation refusal and simulated
access loss. For pressure, reserve the current heap size then request
the full heap maximum, which cannot fit alongside existing allocations.
This is **not** a host OOM test or real revocation. Require zero delivered
bytes, retained input and worker close; require no open job files or
directories on the failures that unwind. Retry after each with a fresh
worker on the same page at exactly 18 calls, 327,329 output bytes and
712,667 scratch bytes. Each pair must match the prior native pin. None
of these small controls gets the longer deadline.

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
