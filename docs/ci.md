# Slicer CI

## Where the time went

Five successful PR jobs before the split (GitHub Actions step and job
timestamps, seconds; queue time was another 4–20 seconds):

| `CI passed` job ID | `verify-orca.sh` | Whole job |
| --- | ---: | ---: |
| 162894421476 | 831 | 872 |
| 162892967055 | 514 | 552 |
| 162892826198 | 882 | 931 |
| 162890458279 | 829 | 876 |
| 162890320561 | 519 | 616 |

The frozen proof dominated even the shortest job. Sharding unit tests would
leave that build on every PR. These are historical samples, not a controlled
benchmark: not all five jobs included adapter conformance.

## What runs

The [workflow](../.github/workflows/ci.yml) starts SDK/unit/browser checks,
Slic3r conformance, Semgrep and proof selection independently. Attribution
runs on PRs. The frozen Orca proof and native engine checks wait for selection.

- Both `sdk` and `adapter` require native Linux AMD64 (`ubuntu-24.04`)
  and ARM64 (`ubuntu-24.04-arm`). Each job checks the expected runner
  and Docker daemon [architecture](../tools/ci/native-platform.sh).
  The two matrices finish independently on failure. `CI passed` requires
  success from both matrices, not just a successful cell.
- Each adapter job builds and runs the native C++ controls, then checks
  the same three [WASM pins](../families/slic3r/tests/artifacts.json)
  in native offline Chromium. The Emscripten 6.0.10 index in the
  [fixture Dockerfile](../families/slic3r/tests/Dockerfile) resolves to
  `ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd`
  on ARM64 and `d4d9b9a07e28f8795ebca83b4b3bf98febb65f956e1364ac32483eea3d99bd8f`
  on AMD64. This checks the SDK and synthetic ports, not a manufacturer
  build or a release qualification. The historical frozen Orca proof
  remains ARM64-only.
- Every push to `main` gets the full proof. New PR runs supersede older runs
  of the same PR, not other pushes.
- On PRs, [the selector](../tools/ci/orca_gate.py) compares the unique merge
  base of the event's base and head commits to that exact head. Git checks
  the whole range locally, without a changed-file API or workflow path
  filter. Renames count as deletion and addition. Shallow history, invalid
  or unavailable commits, ambiguous ancestry or Git errors select the proof.
- `PROOF_PATHS` covers the `engines/orca` Docker context, checkout attributes,
  verifier, proof input tests, selection and gate code, and workflow definitions.
  Update it and its tests if the build starts reading other paths. SDK-only,
  adapter-only and unrelated engine PRs still run the common checks.
- On PRs and pushes, `ENGINE_INPUTS` selects the [native checks](#native-engine-checks)
  independently of the frozen proof. Pushes compare the previous and new
  tips. Missing history selects both engines. `CI passed` accepts a skipped
  native job only for an explicit empty selection.
- `CI passed` always checks the complete job results. Only an explicit PR
  skip from a successful selector can excuse the proof. Only pushes skip
  attribution. Missing results, cancellations, failures and other skips fail
  the gate. `semgrep/ci` and `Check PR and commit attribution` remain separate
  required PR checks.

Parallel jobs repeat checkout and Bun setup, and the selector fetches history.
Full runs can use three ARM64 and two AMD64 runners for the SDK,
conformance and frozen proof alone. Runner
availability, setup and the final gate affect elapsed time. The proof keeps
its shared Docker stages on one runner; no build outputs are uploaded or
cached across runs. Compare hosted runs with and without the proof separately,
using run creation through gate completion for latency and the sum of job
durations for runner time. Don't sum parallel jobs to estimate latency.

## Which layer owns a scenario?

| Scenario | Owning check |
| --- | --- |
| Types, protocol and recipe validation, source/pin policy and gate logic | Existing static and unit checks; no engine build. |
| Real SDK deadline on a stalled worker (not an engine's `timeout` diagnostic), abort, malformed worker replies, late or partial output, recovery | SDK unit controls and the standalone synthetic packed-client integration. Use a real browser worker for termination and teardown. |
| Shared adapter lifecycle, placement/coordinate conversion, warnings, bounded writer and cleanup | Slic3r C++ and synthetic WASM conformance, including the faulty port and limit/refusal paths. |
| Pinned upstream Orca reaches real export through the public SDK, refuses a write at the output cap and recovers | Affected PR `orca-sdk` smoke, on both native CPUs. |
| Additional real presets, placements and materials, fine and wide workloads, old output controls | Manual `orca-sdk-diagnostics-native`; mismatches fail the replay. |
| Toolpath fidelity and representative resource limits for an exact supported combination | Independent native and browser evidence under [#7](../qualification/comparisons/README.md) and [SLC-0003](adr/0003-native-reference.md), not any operational check. |

Keep general failure permutations in the cheapest layer that exercises the
boundary. Prune duplicates from the real-worker PR path, not from the manual
diagnostics or required qualification matrix. Keep the real write-boundary
case because a synthetic writer cannot show that Orca's exporter obeys it.

## Reproduce

From the repository root, the gate tests need Git and Python 3.11+, not
Docker. Use actionlint to check the Actions syntax and expressions:

```sh
python3 -B -m unittest tools.ci.tests.orca_gate_test tools.ci.tests.native_engines_test
bun test tools/ci/tests/native-platform.test.js tools/ci/tests/engine-replay.test.js
actionlint .github/workflows/*.yml
shellcheck tools/ci/replay-engine.sh tools/ci/native-replay.sh
```

For the full suite use the [local checks](../README.md#what-works-here),
including the frozen Bun 1.4.4 install. SDK browser tests require Node and
Playwright Chromium; the Python suite also compiles C++17 fixtures. Run
ShellCheck on the scripts listed in the workflow. The Docker jobs need
BuildKit/buildx and access to pinned upstream inputs. `verify-slic3r.sh`
uses the frozen Bun install and its own pinned Playwright container.
It detects the local architecture; pass `arm64` or `amd64` to require
a specific native host. `verify-orca.sh` needs ARM64 and `shasum`, not Bun or Chromium;
it checks the offline Node slice and both browser builds, not qualification.

## Native engine checks

[Native engine comparison](../.github/workflows/native-engines.yml) builds
each affected engine once on each native CPU. Shared adapter and workflow
changes select both engines. Changes to the SDK, stock Orca or its harness
select `orca-sdk`; Prusa changes select `prusa-stock`. Markdown is excluded
from native selection. Other engines still need their own native controls.

At `b61c76f`, [run 53030703163](https://github.com/prism3d-app/prism3d-slicer/actions/runs/53030703163)
reached the full Orca browser matrix on both CPUs and failed on all four
recorded release comparisons and all four historical output controls.
The split keeps those mismatches visible in a failing manual replay without
using old exports as the oracle for the required integration smoke. It does
not change expected outputs, resolve the mismatches or clear the
[stock U1 no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14).
The frozen ARM64 proof and its selection rules stay unchanged.

Each affected PR `orca-sdk` job uses the pinned
upstream Orca worker in offline Chromium through a standalone consumer of
the packed public SDK. The [adapter smoke](../engines/orca-adapter/README.md#sdk-smoke-and-diagnostics)
uses one small plate with Orca's stock single-material Generic Marlin catalog entry:
success, a real output refusal at one byte short, and a fresh-worker success
at the exact output budget. Check the complete artifact, resolved settings,
warnings, bounds and cleanup. Compare the successful runs' normalized
exports and compare both CPUs; no U1 or historical output is a smoke oracle.
The same job installs the SDK and local Orca tarballs offline into a fresh
project. That caller submits a prepared plate with two mesh handles and a
layer-height override, and refuses both a missing handle and a changed
worker before launch. The single-box retries remain the repeatability control.

Keep downstream patches within the [isolated build scope of #19](https://github.com/prism3d-app/prism3d-slicer/issues/19):
only make changes necessary for WASM compatibility, without modifying
slicing behavior. Kernel behavior changes belong upstream. See the
[Orca adapter](../engines/orca-adapter/README.md) for build and replay
details. The [retired diagnostics at `7e49db8`](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/docs/ci.md)
are historical evidence, not current checks.

`python3 -B -m unittest tools.ci.tests.orca_upstream_test` checks the
patch inventory, staged recipes, [build support pins](../tools/ci/kernel-inputs.sha256)
and rejected inputs. Inspect the full diff **before** proposing changed
pins. A hash change requires review, not an automatic regeneration step.
These checks cannot determine whether a new shim changes behavior; that
requires [source review](adr/0004-upstream-kernels.md).

For manual checks use [Engine replay](../.github/workflows/engine-replay.yml)
at one reviewed SHA. The native options run **two fresh jobs per CPU** on
native AMD64 and ARM64:

- `orca-sdk-native` repeats the PR smoke, not the full matrix. Compare
  recipes, normalized G-code, settings, estimates and warnings across jobs
  and CPUs. Missing pins or failed checks block the replay.
- `orca-sdk-diagnostics-native` runs the existing 33-worker matrix and
  its recorded release and historical comparisons. Any mismatch fails the
  replay. A pass would still be diagnostic, not qualification.
- `orca-sdk-build-native` builds the browser artifacts without running them.
  Compare proposed digests across all four jobs before reviewing any pins.
  This does not write a lock or replace the real `orca-sdk` PR checks.
- `orca-reference-native` builds the native reference without launching it.
  Compare executable digests within each CPU pair and source inputs across
  pairs. A matching build is not a toolpath comparison.
- `prusa-stock-native` compiles [five unmodified PrusaSlicer units](../engines/prusaslicer/README.md)
  to relocatable objects, **not** a runnable planner. Compare WASM identities
  across CPUs and native identities within each CPU pair.

The [comparator](../tools/ci/native_engines.py) rejects a missing job,
repeated runner name, changed portable result or inconsistent host build.
Only digest summaries cross jobs. No emulation, uploaded artifacts, app
checkout or cache restoration. Neither smoke, diagnostics nor build
agreement is a passing [qualification](../qualification/comparisons/README.md).

## On-demand engine replays

Choose one experiment in **Run workflow** on a reviewed branch or use
the CLI, for example:

```sh
gh workflow run engine-replay.yml --ref main -f experiment=orca-sdk-build-native
```

Once the split is implemented, run the smoke or full diagnostics locally on
native Linux AMD64 (use `arm64` on native Linux ARM64):

```sh
sh tools/ci/native-replay.sh orca-sdk amd64
sh tools/ci/native-replay.sh orca-sdk-diagnostics amd64
```

Check the run's commit SHA, not just the branch name. Besides the
[native checks](#native-engine-checks), Engine replay also accepts
`orca-generic-comparison`: one AMD64 runner compares the real packed-SDK
smoke with the [matching official native CLI](../qualification/comparisons/native-orca/README.md).
This scoped test is manual and does not qualify any printer.
`bambu-h3c-native-comparison` similarly compares the fixed packed-SDK H3C
fixture with the [pinned Bambu CLI](../engines/bambu-studio/README.md#h3c-native-comparison).
The currently reviewed candidate reports a mismatch and exits nonzero.
The other single-host options are these
[vendor release controls](../tools/ci/replay-engine.sh):

| `experiment` | CLI |
| --- | --- |
| `bambu-release` | [Bambu Studio](../engines/bambu-studio/README.md) |
| `snapmaker-release` | [Snapmaker Orca](../engines/snapmaker-orca/README.md) |
| `elegoo-release` | [ELEGOO Slicer](../engines/elegoo-slicer/README.md) |

Each runs the pinned vendor CLI on native AMD64 (`ubuntu-24.04`) with
cgroup v2 and a four-hour outer timeout, without translation or a source
probe. Raw captures stay on the runner. No manual replay replaces a
required PR check, qualifies an engine or authorizes merge, publication or
enablement.
