# U1 write-boundary diagnostic

> **Historical experiment.** The commands below are retired. `7e49db8` was
> the last revision with this experiment. These results are not evidence
> for current builds.

[Issue #21](https://github.com/prism3d-app/prism3d-slicer/issues/21), partial.
This tests the [Slic3r helper](../../../families/slic3r/bounded_output.hpp)
inside a real export. It is **not** the [frozen replay](../README.md), a
production binding, a supported combination or a proposed resource budget.
The [no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14) stands.

From the repository root, with the [replay prerequisites](../README.md#run):

```sh
bun test qualification/resources
sh qualification/resources/run.sh --probe
```

The script appends [a separate target](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/probe/Dockerfile) to a temporary copy of
the [recipe](../../../engines/orca/Dockerfile). It starts from the verified
stock worker (OrcaSlicer 2.5.5, serial wasm32, U1, 0.20 mm), applies one
digest-checked [patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/probe/postprocess.patch) after `u1.patch` without offsets,
links [probe.cpp](probe.cpp) and checks the [new pair](diagnostic.sha256).
Remove the patch when the adapter can supply a bounded writer directly.
See the [input and license inventory](../../../docs/orca-wasm-smoke.md).
There is no change to an existing engine, host import or package contract.

## What the counters mean

- The [worker](worker.mjs) installs a guard on this pinned Emscripten
  MEMFS **after** embedded assets load, before invoking the engine.
  `scratchBytes` charges cumulative positive growth of regular files:
  copied presets and mesh, initial `.gcode.tmp`, then `.postprocess`.
  It checks writes (including holes), `msync` and resize before growth,
  returns `ENOSPC` on refusal and never refunds shrink or removal.
  Filename suffixes label the two passes; they do not select what is
  charged. This is not peak live space, backing array capacity, stdio
  buffering or all JS/Wasm memory.
- The initial export is scratch. Orca's `GCodeFileWriter::flush` must also
  pass each **final** block through `export_bounded` before `fwrite`.
  `acceptedBytes` counts the private writer, `postBytes` the actual file.
  A scratch refusal can leave those counters different. A successful
  stream must equal the entire renamed file byte for byte. This check
  keeps the original post-export read and its 512 KiB ceiling as a second
  copy, not as enforcement. Not tested with additional rewrite passes.
- After the first accepted block, the access case injects loss of the
  test grant on the next writer check. The pressure case reserves one
  initial heap's worth via Wasm `malloc`, requires growth, then requires
  another equal request to fail while the first is live. Reservations
  are freed. This tests allocation refusal, not resident RAM exhaustion,
  a killed renderer, host permission delivery or all allocation sites.
- Every job checks for an empty `/tmp/orca-engine` and no open streams
  there before handoff. Each refusal must deliver zero bytes. Playwright
  must observe worker closure before retrying the retained mesh in a new
  worker in the same offline page. Worker closure does not prove GC.
  [Checks](check.mjs) derive exact test edges from a box control, not
  from the sample below. The short knurl exercises a larger export.

## Sample run

Apple Silicon, native Linux arm64 Docker, Playwright 1.66.1, offline
Chromium 161.0.8219.4. Same [pinned fixtures](../fixtures.mjs) and
[timing definitions](../README.md#observations) as the original replay.
Bytes are decimal counts. Times are rounded page elapsed milliseconds.

| Job | Initial file | Post file | Scratch charged | Delivered | Elapsed | Next box |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Box control | 83,148 | 84,063 | 182,240 | 84,063 | 449 | — |
| Output limit 84,062 | 83,148 | 65,565 | 163,742 | 0 | 378 | 403 |
| Scratch limit 98,176 | 82,747 | 0 | 97,776 | 0 | 398 | 388 |
| Scratch limit 182,239 | 83,148 | 65,565 | 163,742 | 0 | 407 | 400 |
| Access lost | 83,148 | 65,565 | 163,742 | 0 | 415 | 400 |
| Allocation refused | 83,148 | 65,565 | 163,742 | 0 | 419 | 397 |
| Short knurl | 183,033 | 184,132 | 403,994 | 184,132 | 522 | — |

The output guard refused the last 18,498-byte block **before** `fwrite`.
The two scratch cases refused 401 and 18,498 bytes respectively at MEMFS;
in the second case the private writer had accepted all 84,063 bytes but
the failed file write still prevented delivery. All five retries at the
exact box limits returned 15 layers, 84,063 bytes and `PRINT_END`. The
short knurl returned five layers. No job directories or open job streams
remained on return.

Startup took 234–294 ms. Linear heap capacity grew from 268,435,456 to
322,174,976 bytes on the pressure trial and started again at 268,435,456
on retry. Whole-container peak was 2,132,967,424 bytes including Chromium,
driver and caches. These are not engine-only memory measurements.
See the [scale matrix](scale.md) for heavy jobs and other browsers on
this diagnostic. Other variants and distributions, real host withdrawal
and approved per-build budgets remain open.
