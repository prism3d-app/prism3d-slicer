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
- On PRs and pushes, `ENGINE_INPUTS` selects the [native checks](#native-engine-comparisons)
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

## Reproduce

From the repository root, the gate tests need Git and Python 3.11+, not
Docker. Use actionlint to check the Actions syntax and expressions:

```sh
python3 -B -m unittest tools.ci.tests.orca_gate_test tools.ci.tests.native_engines_test
bun test tools/ci/tests/native-platform.test.js tools/ci/tests/engine-replay.test.js
actionlint .github/workflows/*.yml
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

## Native engine comparisons

[Native engine comparison](../.github/workflows/native-engines.yml) builds
each affected engine once on each native CPU. Shared adapter and workflow
changes select both engines. Changes to the SDK, stock Orca or its harness
select `orca-sdk`; Prusa changes select `prusa-stock`. Markdown is excluded
from native selection. Other engines still need their own native controls.

For reproducibility use **Engine replay** at one reviewed SHA. Each of
these dispatches runs **two fresh jobs per CPU** instead of one:

```sh
gh workflow run engine-replay.yml --ref main -f experiment=orca-sdk-native
gh workflow run engine-replay.yml --ref main -f experiment=orca-sdk-full-native
gh workflow run engine-replay.yml --ref main -f experiment=orca-sdk-sections-native
gh workflow run engine-replay.yml --ref main -f experiment=orca-sdk-envelope-native
gh workflow run engine-replay.yml --ref main -f experiment=orca-reference-native
gh workflow run engine-replay.yml --ref main -f experiment=prusa-stock-native
```

- `orca-sdk-native` runs the short packed SDK replay in offline Chromium after verifying
  the same four artifact locks. Compare client, browser, settings, recipes,
  normalized G-code, estimates and warnings. Read scratch, memory and the
  wide-plate times per runner; times and timestamped file hashes are not
  reproducibility keys. No native CLI comparison or capacity qualification.
- `orca-sdk-full-native` adds the [full standalone SDK comparison](../engines/orca-adapter/README.md#full-standalone-sdk-comparison).
  Each job runs the large plate, watchdog and retry, and builds and runs
  both native pair/nine drivers. Compare the SDK results across all four
  hosts, and the original and portable driver results within each CPU.
  The original AMD64 mismatch must remain visible. This does not replace
  the short PR checks or the separate release comparison.
- `orca-sdk-sections-native` runs the [paired SDK comparison](../engines/orca-adapter/sections/README.md#paired-standalone-sdk-comparison).
  Each host tests both the segmented control and the checked section
  worker. Compare time and peak memory within the same runner; only the
  verified output, recipe, build and work identities enter the receipts.
- `orca-sdk-envelope-native` tests the [700-layer workload budget](../engines/orca-adapter/README.md#standalone-workload-budget)
  with the locked section worker. Require two complete downloads per
  host, two independent one-byte refusals and an exact-budget recovery.
  This is not the historical standard-budget watchdog comparison.
- `orca-reference-native` builds the [pair/nine reference](../engines/orca-adapter/README.md#native-pairnine-identity-only)
  without launching it. Compare executable digests within each CPU pair
  and common source inputs across pairs. ARM64 must reproduce its reviewed
  lock; AMD64 must differ and is only a proposal. Check the logged patch,
  source, catalog and compiler identities before reviewing any new pin.
  This manual check does not replace the SDK replay on affected changes.
- Prusa builds only. Compare the four locked planner WASM identities across
  CPUs and the five native identities within each CPU. `prusa-stock-plan`
  separately executes the locked comparisons on both.

The [comparator](../tools/ci/native_engines.py) rejects a missing job,
repeated runner name, changed portable result or inconsistent host build.
Only digest summaries cross jobs. No emulation, uploaded artifacts, app
checkout or cache restoration. A green diagnostic is not a passing
[qualification](../qualification/comparisons/README.md).

## On-demand engine replays

Use [Engine replay](../.github/workflows/engine-replay.yml) for one
diagnostic at a time. Choose a reviewed repository branch in **Run workflow**
or use the CLI, for example:

```sh
gh workflow run engine-replay.yml --ref main -f experiment=orca-capacity
```

Check the run's commit SHA, not just the branch name. Except for the
[paired diagnostics](#native-engine-comparisons), `prusa-stock-plan`,
`orca-portable-build` and `orca-portable-replay`, each dispatch gets
a fresh native `ubuntu-24.04-arm` runner (`ubuntu-24.04` for `*-release`,
`orca-reference-amd64`, `orca-motion-amd64`, `orca-fma-build` and `orca-fma-replay`)
with cgroup v2 and a four-hour outer timeout. The [selector](../tools/ci/replay-engine.sh) invokes the
same offline fixture runners as a local replay, without changing their
individual timeouts or memory budgets. The release-only jobs run the
manufacturer's AMD64 CLI directly, with no emulation or source build.
Separate ARM64 source comparisons still use translation for their AMD64
vendor controls. Do not use those timings as native measurements or
substitute a CLI result for a browser or source comparison.

| `experiment` | Evidence |
| --- | --- |
| `orca-sdk` | [Short SDK checks](../engines/orca-adapter/README.md), no independent release comparison |
| `orca-reference-amd64` | Run the [locked AMD64 pair/nine driver](../engines/orca-adapter/verify-reference.sh) offline. No browser, application checkout or release CLI. Check settings verification separately for each plate. |
| `orca-reference-arm64` | Run the [matching ARM64 control](../engines/orca-adapter/README.md#locked-native-pairnine-comparison) at the same revision. Compare ordered per-layer command, XY and extrusion hashes even if the AMD64 export gate fails. |
| `orca-motion-amd64` | [Measure both whole plates](../engines/orca-adapter/README.md#whole-plate-motion-diagnostic-on-native-amd64) using locked SDK and native exports on one AMD64 host. Raw files stay local. Read the `motion` rows even when the unchanged full export gate fails. |
| `orca-capacity` | Same SDK build, extended exports, deadline and retry, native and release comparisons |
| `orca-compact-build` | Build the [compact SDK candidate](../engines/orca-adapter/README.md#opt-in-compact-history-candidate) without executing it; print proposed digests |
| `orca-contraction-build` | Build and inspect the [eight ARM64 contraction combinations](../engines/orca-adapter/README.md#arm64-contraction-matrix-build-only) from the locked native driver. Repeat on a fresh host. No slicing or executable export. |
| `orca-contraction-replay` | [Run the locked combinations](../engines/orca-adapter/README.md#arm64-contraction-replay) on both plates offline. Compare the 16 summaries; full output drift still exits nonzero. |
| `orca-fma-build` | [Build the reverse AMD64 experiment](../engines/orca-adapter/README.md#amd64-reverse-experiment-build-only) twice on fresh hosts. Five driver hashes and two object records per variant; no slicing or executable export. |
| `orca-fma-replay` | [Replay all five locked AMD64 drivers](../engines/orca-adapter/README.md#amd64-reverse-replay) with CPU guards. Compare the ten rows with the ARM64 predictions and the original controls separately. |
| `orca-portable-build` | [Build the explicit width and spacing candidate](../engines/orca-adapter/README.md#portable-width-and-spacing-build-only) on both native CPUs. Repeat on fresh hosts. Inspect digests and instructions only; no engine launch. |
| `orca-portable-replay` | [Replay the locked portable candidate](../engines/orca-adapter/README.md#portable-width-and-spacing-replay) on both native CPUs. Check both complete exports against the original controls, not each other. |
| `orca-compact-capacity` | Require the reviewed compact lock, then replay the full comparison and resource suite on that worker |
| `orca-extent-build` | Verify the compact SDK control and print four proposed [export storage](../engines/orca-adapter/README.md#compact-export-storage-replay) digests only; compare two fresh jobs at one SHA before review |
| `orca-extent-capacity` | Require the separate extent worker lock and full SDK capacity checks; compare the phase, peak and output results with a fresh `orca-compact-capacity` job at the same SHA |
| `orca-sections-build` | Verify the compact and extent SDK controls, then propose four [exact Arachne section](../engines/orca-adapter/sections/README.md) digests without running the candidate. Compare the last four records from two fresh jobs at one SHA. |
| `orca-sections-capacity` | Require the [section lock and full SDK replay](../engines/orca-adapter/sections/README.md#capacity-comparison); compare checked reuse, process time, downloads and peak with a fresh `orca-extent-capacity` at the same SHA |
| `orca-history` | [Compact history diagnostic](../qualification/resources/history/README.md), **not** the SDK worker |
| `orca-paths-build` | Build the [Arachne junction-view diagnostic](../qualification/resources/paths/README.md) from the checked compact history worker; print two proposed digests without executing the candidate |
| `orca-paths` | Verify both locked workers, then [compare path times](../qualification/resources/paths/README.md#browser-experiment) on complete native-checked nine-knurl jobs with refusal and recovery controls |
| `orca-tower` | [Independent CLI controls](../tools/ci/orca_cli/tower/results.md) |
| `bambu` | [Bambu Studio](../engines/bambu-studio/README.md) `--compare` |
| `bambu-core` | Three [headless source launches](../engines/bambu-studio/core/README.md#source-repeatability) on native ARM64, then propose an observer digest without executing it |
| `bambu-observer` | Require the separate [observer lock](../engines/bambu-studio/core/README.md#controlled-source-comparison) after the source series and compare writer, zero and box-center X seeds; no AppImage or QEMU |
| `bambu-release` | Same original-profile Bambu CLI controls on native amd64, no source build or QEMU |
| `snapmaker-release` | [Snapmaker Orca U1](../engines/snapmaker-orca/README.md#manufacturer-only) release CLI twice on native AMD64; both receipts must match `native.json` |
| `elegoo-release` | [ELEGOO Slicer](../engines/elegoo-slicer/README.md) release CLI on native AMD64; require the separate `ECC.json` and `ECC2.json` receipts |
| `prusa` | [PrusaSlicer](../engines/prusaslicer/README.md) `--wasm` |
| `prusa-optimized-build` | Apply the pinned SDK's [post-link optimizer](../engines/prusaslicer/README.md#optimized-planner-build-only) to the verified Prusa planner and print a proposed digest only |
| `prusa-optimized` | Require the [reviewed optimized planner](../engines/prusaslicer/README.md#optimized-planner-replay) and replay the same native and browser checks, including the five expected refusals and seven-pass watchdog |
| `prusa-compiler-build` | Compile the [Prusa planner C++ units](../engines/prusaslicer/README.md#compiler-optimization-build-only) at `-O2` with the original `-O0` link and propose a digest without running it |
| `prusa-compiler` | Require the [compiler-specific lock](../engines/prusaslicer/README.md#compiler-optimized-planner-replay) and run the same Prusa native and browser checks |
| `prusa-surface-build` | Verify the native and compiler baselines, then propose two [classified surface observer](../engines/prusaslicer/README.md#classified-surface-observer-build-only) checksums without executing the observers |
| `prusa-surface` | Run the [locked surface comparison](../engines/prusaslicer/README.md#classified-surface-replay), including the full compiler suite and exact trailing plan checks |
| `prusa-pattern-build` | Verify the surface pair, then propose [pattern output and planner choice observers](../engines/prusaslicer/README.md#pattern-outputs-and-planner-choices-build-only) without executing them |
| `prusa-pattern` | Verify the [locked pattern pair](../engines/prusaslicer/README.md#pattern-replay) and compare ordered outputs independently of trial choices after the surface and plan checks |
| `prusa-singleton-build` | Verify the uninstrumented compiler planner, then propose a [singleton index candidate](../engines/prusaslicer/README.md#singleton-index-candidate-build-only) digest without running it |
| `prusa-singleton` | Run the locked compiler and observer controls, then require [repeatable singleton candidate plans](../engines/prusaslicer/README.md#singleton-candidate-replay) identical to native on all four meshes |
| `prusa-config-build` | Verify the native control and propose a [stock configuration observer](../engines/prusaslicer/README.md#native-effective-configuration-build-only) checksum without executing it |
| `prusa-config` | Run the [locked native observer](../engines/prusaslicer/README.md#native-configuration-replay) twice offline; require identical typed records for six selections and only `binary_gcode` to differ between formats |
| `prusa-snapshot` | Repeat the native configuration checks and verify [single-selection stock snapshots](../engines/prusaslicer/README.md#stock-snapshot-diagnostic) against the six settings measurements and nine inheritance chains |
| `prusa-config-wasm-build` | Verify the compiler control, then propose a [configuration-only WASM](../engines/prusaslicer/README.md#configuration-wasm-build-only) checksum without instantiating it |
| `prusa-config-wasm` | Repeat the native snapshot checks and [compare all six applied WASM configurations](../engines/prusaslicer/README.md#configuration-wasm-replay) with native in offline Chromium |
| `prusa-stock-plan-build` | Verify the native, configuration and singleton controls, then propose [profile-aware planner](../engines/prusaslicer/README.md#stock-planners-build-only) checksums without executing either candidate |
| `prusa-stock-plan` | Run the [locked stock planner](../engines/prusaslicer/README.md#stock-planner-replay) on native AMD64 and ARM64 after configuration checks; require ten exact 15-layer plans matching both the host reference and #173, and two MINI-specific bed refusals |
| `prusa-export-link` | Verify the [export link baseline and add upstream motion units](../engines/prusaslicer/README.md#export-dependencies-link-only) to the strict WASM link; text inventory only, no exporter execution |
| `snapmaker` | [Snapmaker Orca](../engines/snapmaker-orca/README.md) `--wasm` |
| `snapmaker-walls-build` | [Snapmaker classic walls](../engines/snapmaker-orca/walls/README.md): only build the observer ELF and WASM, compare proposed digests across two fresh runs before review |
| `snapmaker-walls` | Require both [reviewed digests](../engines/snapmaker-orca/walls/walls.sha256), run the release and mesh controls, compare pre-seam Chromium wall paths to native `Print` |
| `snapmaker-fill-build` | Require the wall locks and build the [fill boundary diagnostic](../engines/snapmaker-orca/fill/README.md) without executing it; report proposed ELF and WASM digests |
| `snapmaker-fill` | Check both artifact pairs and compare the fill and no-overlap boundaries with native `Print`, retaining wall, mesh and release checks |
| `snapmaker-scan-build` | Check the previous locks and build the [solid pattern diagnostic](../engines/snapmaker-orca/scan/README.md), reporting both proposed identities without execution |
| `snapmaker-scan` | Compare first- and last-layer solid infill paths on native-classified surfaces; include the existing mesh, wall, boundary and release controls |
| `snapmaker-draw-build` | Build the [Snapmaker monotonic direction probes](../engines/snapmaker-orca/draw/README.md) on top of the locked scan pair; print proposed hashes and sizes only |
| `snapmaker-draw` | Trace the native and browser singleton-region decision and run the draw intervention; retain the failing ordered scan gate |
| `snapmaker-singleton-build` | Build the [uninstrumented singleton candidate](../engines/snapmaker-orca/singleton/README.md) against the previous locks; report only a proposed WASM identity, no replay |
| `snapmaker-singleton` | Reproduce the [original four-surface control](../engines/snapmaker-orca/singleton/README.md#locked-replay) and require the uninstrumented candidate to match native `Print` exactly on all four |
| `elegoo` | [ELEGOO Slicer](../engines/elegoo-slicer/README.md) `--paths` |
| `elegoo-print-build` | [Carbon source-only partial links](../engines/elegoo-slicer/print/README.md), verify the raw geometry handoff, five locked controls and synthetic backup guards; no AppImage or candidate execution |

For `elegoo-print-build`, a separate verifier in the same offline ARM64
container checks the 48 geometry objects before building the eight entity
objects. Require the second check of all 56 ordered raw inputs before the
direct extrusion link. Do not substitute the partially linked geometry
object: garbage collection has already discarded definitions. Compare
the 16 `Input:` and 56 `Raw` rows, their four locked digests and the five
object/inventory pairs on two fresh runners at one SHA. Keep the guard
and ABI checks. Record elapsed time, CPU, cumulative cgroup peak and
current tmpfs use separately. This is neither an executable lock nor a
reference slice. `elegoo` remains the separate release comparison.

For `prusa-optimized-build` compare the `plan-optimized.wasm` SHA-256
from two fresh runners at the same commit. This dispatch neither updates
a lock nor runs the new module. `prusa` continues to use only the
original pin. `prusa-optimized` requires the separate reviewed pin and
does not retry with the original planner on any failure.

`prusa-compiler-build` is separate from both. Compare the final
`plan-compiler.wasm` SHA-256 lines from two fresh jobs at the same
commit before considering a diagnostic lock. `prusa-compiler` uses that
reviewed lock, not the generated proposal or the post-link pin.

For `prusa-surface-build`, compare both `surface-reference` and
`plan-surface.wasm` across two fresh runs at the same SHA before review.
`prusa-surface` requires both reviewed identities; it does not update
the lock or substitute observer output for either control.

For `prusa-pattern-build`, compare `pattern-reference` and
`plan-pattern.wasm` from two fresh runs at the same SHA. The surface
checksums are prerequisites, not proposals for these new observers.
`prusa-pattern` requires both locks and checks each complete surface
stream as a suffix, not just the trailing plan.

For `prusa-singleton-build`, compare the final `plan-singleton.wasm`
checksum from two fresh runs at one SHA. The compiler control remains
separately pinned; this option cannot run the candidate or update a lock.
`prusa-singleton` requires the reviewed candidate lock in addition to
the complete `prusa-pattern` checks. The five expected compiler refusals
are not acceptable differences for the candidate.

For `prusa-config-build`, compare the final `config-reference` executable
SHA-256 from two fresh ARM64 builds of the same commit. It is not an
effective configuration hash, a catalog pin or authorization to run it.
`prusa-config` uses the separate reviewed executable lock. Keep the private
records off the logs and out of artifacts. Compare each reported settings
digest only with the same stock selection, format and record version.
`prusa-snapshot` additionally reports the size and digest of each complete
diagnostic snapshot. These include provenance and are not the settings
digests. Require the [36 locked template fingerprints](../engines/prusaslicer/README.md#stock-snapshot-diagnostic)
before emitting the inventory or transferring settings to a browser
comparison. No template text, evaluation or uploaded snapshots.

For `prusa-config-wasm-build`, compare the `config.wasm` SHA-256 from two
fresh ARM64 builds at one SHA. It is a proposed module identity only.
The reviewed native observer and planner locks cannot authorize this module.
`prusa-config-wasm` requires separate reviewed module and envelope locks.
Keep the private transfer out of logs and artifacts. Require exact settings,
format refusal, output limits, same-instance recovery and worker closure.

For `prusa-stock-plan-build`, compare both `stock-reference` and
`plan-stock.wasm` from two fresh ARM64 builds of one commit. These are
proposed executable identities, not plan measurements or replay locks.
`prusa-stock-plan` requires both reviewed locks, all `prusa-config-wasm`
checks and exactly two `-3` results at the MINI edge. A generic refusal,
timeout or missing plan is not evidence of a bed-boundary check.

`prusa-export-link` verifies the complete #174 and #177 controls before
adding 13 upstream seam and geometry units. The fifth strict link must
resolve exactly the three `Seams::Placer` signatures and introduce none.
Compare all 13 object hashes and the three inventories on two fresh ARM64
runners at the same SHA. [Run A](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52869698666/job/163671762442)
and [run B](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52869711643/job/163671802618)
at `218e1166` matched all 330 lines and left 12 unresolved symbols.
An expected link failure is not a working exporter or permission to
evaluate templates.

For a Bambu release command mismatch, compare `bambu-release` with `bambu`
at the same revision. The native amd64 job runs the vendor CLI without
translation, not the ARM64 source core or factory-fed comparison. Both
check the original command pins. A pass on one cannot excuse a mismatch
on the other or establish why it happened.

Compare the four `orca-compact-build` digests from two fresh runner jobs
at the same revision. Review the inputs and identities before proposing a
lock in a PR. Neither run modifies the repository. Without a reviewed lock
`orca-compact-capacity` must fail, not run the segmented worker instead.

For `orca-paths-build` compare both `browser.mjs` and `browser.wasm` digests
on two fresh runners at the same SHA. Review the inputs and digests before
proposing a separate `paths.sha256`. This dispatch cannot run `--paths`,
update a lock or produce any timing or native comparison evidence.

Only the capacity runs and `orca-tower` fetch the pinned historical Prism3D
launcher. Keep its commit in sync with `tools/ci/orca_cli/run.sh`. The SDK
summary uses `jq`; full reports, models and exports stay on the runner.
There are no artifact uploads or deployment steps. A green run means the
selected diagnostic reproduced, **not** that an engine passed qualification.
The manual workflow neither replaces nor satisfies a required PR check.

Run `bun test tools/ci/tests/engine-replay.test.js` with `jq` installed to
exercise dispatch, report filtering and failure propagation without Docker.
Check the workflow with `actionlint .github/workflows/engine-replay.yml` and
the launcher with `shellcheck tools/ci/replay-engine.sh`.
