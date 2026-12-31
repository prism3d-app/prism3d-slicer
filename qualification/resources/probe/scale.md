# Larger U1 jobs in three offline browsers

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

Partial evidence for [#21](https://github.com/prism3d-app/prism3d-slicer/issues/21).
Two short knurls returned G-code. Nine short knurls exceeded the scratch
or output limit; nine tall ones ran out of time. **None of these results
qualifies a build.** The [stock no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14)
and both [frozen deadline tests](../README.md) stand.

## Reproduce

```sh
bun test qualification/resources
sh qualification/resources/run.sh --scale
```

Use the [replay prerequisites](../README.md#run) and a cgroup v2 host
that enforces Docker resource limits. This reuses the [#56 diagnostic](observations.md)
and its [artifact digests](diagnostic.sha256): stock OrcaSlicer 2.5.5,
U1, 0.4 mm nozzle, Generic PLA, 0.20 mm, serial wasm32. No extra build
variant. Driver acquisition and builds can use network. The pinned
Playwright 1.66.1 Linux ARM64 image runs one browser at a time in fresh
network-disabled containers. Each gets two CPUs of quota, 4 GiB of
memory, no additional swap allowance and a 512-task limit. These are
**test containment**, not recommended hardware.

Read JSON lines **and** the exit status. Expect `ready`, 15 jobs and
`closed` per browser. Jobs are logged before validation; any mismatch
fails that browser and the overall command. The other browsers still run.

- Unsupported hosts, offline/isolation mode mismatches, absent Worker
  or Wasm support and launch failures are setup problems, not engine
  refusals. A driver `setup-failed` or `replay-failed` record, missing
  telemetry, cgroup OOM event, container failure or six-minute outer
  timeout is not a passing measurement. No fallback browser or upload.
- `deadline` requires progress inside the real slice and the 60 s page
  timer, not a startup failure or crash. Cancellation terminates on
  progress ≥4%. Both check for zero delivery and retained input. Neither
  can report final heap, scratch, slice time or in-worker file cleanup.
- On normal worker replies (including write refusals), check the
  [file and memory counters](observations.md#what-the-counters-mean),
  empty job root and no open job files. The one-byte `--probe` tests
  remain exact. Here **a whole block** must have crossed the fixed cap
  had it been accepted. Scratch is cumulative positive MEMFS growth,
  not peak RAM. Output is bounded separately before `fwrite`.

As a negative control, starting `replay.mjs diagnostic firefox --scale`
directly in the same image with a 2 GiB cgroup produced `setup-failed`
and exit 1 before browser launch, not a Firefox engine measurement.

## What the limits caught

[Pinned synthetic fixtures](../fixtures.mjs) vary only shell count and
height, not settings. All shells are part of one mesh. The wide and
original nine have identical XY coordinates and 4,032 triangles each.
The tall single has just 448 triangles. Input byte count alone doesn't
predict the limiting resource.

Start with the pair (896 triangles). Allow 524,288 output bytes and
4,194,304 scratch bytes except where noted. The [sequence](scale.mjs)
interleaves each failure below with a fresh-worker pair slice **at its
measured control limits** in the same offline tab. This is a retry of
the same input after the two injected faults, a recovery control after
the larger failures. Playwright must see each worker close before the
next invocation.

| Mesh / test | First pass bytes | Scratch charged | Final bytes staged | Delivered | Observation |
| --- | ---: | ---: | ---: | ---: | --- |
| Two × 1 mm | 326,110 | 712,669 | 327,330 | 327,330 | Five layers, `PRINT_END` |
| Pair, allocation pressure | 326,110 | 450,899 | 65,560 | 0 | Second reservation refused |
| Pair, access lost | 326,110 | 450,899 | 65,560 | 0 | Next writer check stopped export |
| Nine × 1 mm, 1 MiB scratch | 680,619 | 896,648 | 0 | 0 | `ENOSPC` before 226,097 more bytes |
| Nine × 1 mm | 1,343,256 | 2,018,130 | 458,845 | 0 | Output refused next 65,544 bytes |
| One × 20 mm | 2,330,948 | 2,826,633 | 458,856 | 0 | Output refused next 65,538 bytes |
| Nine × 140 mm | — | — | — | 0 | Cancel at 5%, separately deadline at 15% |

On pressure, a 268,435,456-byte reservation increased linear capacity
from 268,435,456 to 322,174,976 bytes. The next equal allocation failed
while the first was live. Recovery started at 268,435,456. This is not
physical memory exhaustion or evidence of recovery after renderer death.
Access loss is injected, not actual host revocation.

## Browser observations

Apple Silicon, OrbStack, Linux arm64, non-isolated headless tabs. Numbers
below follow the [replay timings](../README.md#observations), rounded to
ms. Startup spans all 15 worker launches. Pair elapsed spans the control
and all seven recoveries. Wide is the 4 MiB scratch case; tall is the
single 20 mm knurl. Peak is decimal MB for the **whole container** through
tab close, including the driver, browser, caches and earlier jobs. It
cannot be attributed to an individual slice or used to diagnose leaks.

| Browser / run | Startup | Pair elapsed | Wide slice / elapsed | Tall slice / elapsed | Deadline elapsed | Peak MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Chromium 161.0.8219.4 / A | 364–678 | 1,283–1,603 | 1,971 / 2,413 | 3,460 / 3,916 | 60,001 | 2,148 |
| Chromium / B | 823–4,209 | 2,079–7,142 | 7,026 / 9,480 | 12,108 / 15,132 | 60,026 | 1,801 |
| Firefox 162.0.1 / A | 312–482 | 719–967 | 1,600 / 2,002 | 2,809 / 3,191 | 60,007 | 1,199 |
| Firefox / B | 299–1,219 | 746–2,005 | 1,521 / 1,841 | 3,009 / 3,308 | 60,004 | 1,149 |
| WebKit 27.2 / A | 90–482 | 872–2,207 | 1,783 / 1,938 | 3,187 / 3,367 | 60,001 | 1,493 |
| WebKit / B | 140–748 | 1,286–2,985 | 3,408 / 3,619 | 8,383 / 8,747 | 60,004 | 1,356 |

A and B used the same diagnostic, limits, browsers and job order. B
added the cgroup `memory.events` OOM check; all readings were zero.
Comparing the JSON lines across runs, outcomes, progress, scratch, block
sizes, heap capacities and delivered counts repeated. All 42 interrupted
or refused jobs returned zero bytes; all 42 recovery pairs completed.
This compares counts, not G-code identity.

CPU quota is not a reservation; host load varied and other checks
overlapped the repeat. In particular the tall Chromium trial took nearly
four times as long. Don't rank browsers or promise latency from these
observations.

Firefox's [historical problem](../README.md#observations) concerned
3D rendering. These jobs do not exercise a viewport, editor or preview.
Linux WebKit is not Safari. No inference for a different build, native
parity, threaded execution, memory64, other distributions or the app.
