# Stock U1 resource replay

This [#21](https://github.com/prism3d-app/prism3d-slicer/issues/21) check
passes when it **reproduces a failure** of the [frozen proof][build] and
can run another job. It does not qualify a build, set a product budget or
exercise a printer. The [no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14)
stands.

Two additional modes use a separately pinned 0.20 mm diagnostic, **not**
the frozen Wasm. Run [the box probe](probe/observations.md) for one-byte
edges in Chromium or the [scale matrix](probe/scale.md) for larger jobs,
fixed ceilings and recovery in Chromium, Firefox and WebKit.
The [wall-phase diagnostic](phases/README.md) (`--phases`) adds a third
mode with its own artifact lock. It measures work behind the 15% milestone
and tests a refusal before export, without replacing the deadline test.
The separate [Voronoi reuse experiment](reuse/README.md) (`--reuse`)
compares diagram builds and complete native exports with reuse off and on.
For the entire 700-layer workload, use the [long diagnostic](full/README.md)
(`--full`). Its larger ceilings apply only to a separate worker, not to
the stock proof or the 50-layer experiment.
The [export memory experiment](export/README.md) (`--export`) traces
the largest move-vector growth and tests a segmented worker against the
same native file, including one-byte refusals on the full plate.
The [move history diagnostic](history/README.md) (`--history`) keeps
every vertex and checks per-move timing against the segmented layout
while limiting the smaller worker to 2,047 MiB of linear memory.
The [Arachne path experiment](paths/README.md) tests borrowing rather
than copying junctions. `--paths-build` only prints proposed digests;
`--paths` requires a separate reviewed lock.

## Run

From the repository root, use Bun 1.4.4 for the fast fixture and evidence
checks. For the actual replay use native ARM64 Docker with BuildKit and
cgroup v2 (`memory.current`, `memory.peak`), `curl`, `tar` and `shasum`.
Replay containers have a two-CPU quota and 4 GiB (5 GiB for `--full`,
`--export`, `--history` and `--paths`) with no extra swap.
The appended diagnostic builds use Buildx with `--resource` support.
Their temporary recipe compiles `libslic3r` with two simultaneous jobs
instead of eight to fit the 4 GiB build step. Require the exact original
command once, then check the same stock worker hashes before applying
any diagnostic patches. The standalone frozen build is unchanged.

```sh
bun test qualification/resources
sh qualification/resources/run.sh
```

[run.sh](run.sh) downloads and verifies `playwright-core` 1.66.1, builds
both exports and checks each glue/Wasm pair against its own
[stock](../../engines/orca/browser.sha256) or
[fine](../../engines/orca/browser-fine.sha256) lock. Build inputs and image
pulls may need network. Each replay uses a fresh `--network none` container
with the pinned Playwright image and a read-only temporary input mount.
Playwright fulfills a loopback document without a server, then takes the
context offline before any job. No app checkout, local browser, uploaded
models or stored G-code. Only the temporary directory and run containers
are removed.

Read stdout as JSON lines and check the **exit status**. The two runs
take at least two minutes together when the failures reproduce. A worker
error, early return or missing progress is not a timeout. The six-minute
outer guard per container (18 minutes for `--full`, 48 for `--export`,
`--history` and `--paths`) is for a hung test, not an engine observation.

## What runs

The [fixtures](fixtures.mjs) reproduce the binary STL digests of the
[app's knurls][knurls] and [box][box]. Only triangle positions go to the
worker. As in the [original measurements][limits], nine 140 mm knurls
are disconnected shells of one mesh (4,032 triangles, 201,684 STL bytes),
not nine instances. [Worker code](worker.mjs) and fixture generators are
adapted from Maxwell Burdick's Prism3D proof (AGPL-3.0-or-later).
The serial wasm32 builds differ by the [fine experiment](../../engines/orca/fine.patch):
0.10 instead of 0.20 mm after the initial 0.25 mm layer, not a new preset.

For each build, in one non-isolated Chromium tab:

1. Slice the nine knurls to the [app's 60 s deadline][page]. Terminate
   the worker from the page. Require numeric progress inside `_slice`,
   no returned bytes, and the original Float32 positions still intact.
2. Slice the 10 × 8 × 3 mm box in a new worker.
3. Retry the retained nine-knurl mesh. Cancel by terminating at the first
   reported progress ≥4%, rather than waiting for a synchronous call to
   process another message. Apply the same no-output and retention checks.
4. Repeat the box, then slice one 1 mm knurl. Check returned size, the
   reported layer count for that fixture and build, and `PRINT_END`.

Playwright must observe each worker close and no remaining workers before
the next job. The page never receives another job's output as a result.
This test does not measure editor import, rendering, preview or download.

## Observations

One run on Apple Silicon, OrbStack, Linux arm64 Chromium 161.0.8219.4,
using cached exports from `83476b1`. This is not the app trial's emulated
amd64 browser. Host load varied. Times rounded to ms, decimal MB.

| Build | Job | Startup | Slice | Elapsed | Closed | Layers / bytes | Current / peak MB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stock | Deadline at 15% | 832 | — | 60,002 | 62,009 | — / 0 | 781 / 1,873 |
| Stock | Next box | 435 | 183 | 619 | 627 | 15 / 84,063 | 750 / 1,873 |
| Stock | Cancel at 5% | 340 | — | 410 | 2,414 | — / 0 | 736 / 1,995 |
| Stock | Next box | 321 | 186 | 508 | 510 | 15 / 84,063 | 842 / 1,995 |
| Stock | Short knurl | 323 | 348 | 672 | 681 | 5 / 184,132 | 1,005 / 1,995 |
| Fine | Deadline at 15% | 402 | — | 60,011 | 62,028 | — / 0 | 668 / 1,524 |
| Fine | Next box | 1,125 | 428 | 1,557 | 1,598 | 28 / 118,118 | 652 / 1,642 |
| Fine | Cancel at 5% | 1,466 | — | 1,674 | 3,722 | — / 0 | 444 / 1,883 |
| Fine | Next box | 986 | 553 | 1,540 | 1,571 | 28 / 118,118 | 674 / 1,883 |
| Fine | Short knurl | 3,293 | 1,708 | 5,010 | 5,145 | 9 / 282,008 | 696 / 1,886 |

- Page `startupMs` starts at worker construction and ends at receipt of
  the ready message. Inside the worker, `loadMs` covers base64 decoding,
  instantiation and mesh copy; `sliceMs` covers `_slice` including export.
  Page `elapsedMs` ends at `terminate()`, including output checks if any.
  Driver `closedMs` runs from evaluation dispatch to Playwright's worker
  close event. The roughly two-second difference on interruption includes
  driver overhead; it is not a measured deallocation time.
- `initialHeapBytes` and all available return readings (`heapBytes`) were
  256 MiB of **linear capacity**, not live allocations. No final capacity
  or slice duration is available after termination. Cgroup readings after
  worker close include Chromium, driver and caches. Peak accumulates from
  container startup, not per job. After tab close, current memory read
  804 MB stock and 569 MB fine. This does not diagnose OOM or leaks.
- Zero bytes means no result delivered. The frozen module does not expose
  private MEMFS scratch usage. Its 512 KiB check is **after** export;
  the [bounded writer](../../families/slic3r/README.md) is not wired in.
  Only the diagnostic tests real export and scratch limits, injected
  access loss and allocation pressure. The historical Firefox
  limitation concerned 3D preview, not slicing. No toolpath parity claim.

[build]: ../../docs/orca-wasm-smoke.md#retaining-the-exports
[limits]: https://github.com/prism3d-app/prism3d/blob/86a735df99523d63b7b694e06cc032b9363cbff0/docs/development/orca-browser-limits.md
[page]: https://github.com/prism3d-app/prism3d/blob/86a735df99523d63b7b694e06cc032b9363cbff0/e2e/apps/slicer/orca/page.ts
[knurls]: https://github.com/prism3d-app/prism3d/blob/86a735df99523d63b7b694e06cc032b9363cbff0/e2e/apps/slicer/orca/knurls.ts
[box]: https://github.com/prism3d-app/prism3d/blob/86a735df99523d63b7b694e06cc032b9363cbff0/e2e/slicer-orca-model.ts
