# Compare one browser build against its own native references

This is the reusable [#7](https://github.com/prism3d-app/prism3d-slicer/issues/7)
test harness for [SLC-0003](../../docs/adr/0003-native-reference.md).
It runs locally. It does **not** sign a report, approve a package,
remove a cached result, authorize printer commands or provide an executor.
No app Help change: there is no user-facing selection or UI here.

## Run the controls

From the slicer root, with Python 3.11+:

```sh
python3 -B -m unittest tools.ci.tests.qualification_test tools.ci.tests.qualification_architectures_test
```

These reduced fixtures test the policy without a compiler, Docker or
printer. For real evidence use Bun 1.4.4 and the prerequisites for the
[release launcher](../../tools/ci/orca_cli/README.md#reproduce-locally)
and [resource replay](../resources/README.md#run). Use a local ARM64
Docker daemon with cgroup v2, seccomp and Landlock. The app checkout
must contain the Git history for `e3ac339c`; the CLI runner reads the
pinned commit, never the app working tree. Preload the browser image:

```sh
set -eu
bun install --frozen-lockfile --ignore-scripts
docker pull mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
mkdir -p target
export U1_REPORT=$(mktemp "$PWD/target/u1-report.XXXXXX")
rc=0
python3 -B -m qualification.comparisons.u1 /path/to/prism3d > "$U1_REPORT" || rc=$?
test "$rc" = 1
python3 -B -m unittest -v qualification.comparisons.regression
```

The comparison exits **1** for a completed, blocked report, **2** for
invalid or unavailable evidence, **0** for a matching matrix only. The
separate regression test requires the specific refusals below, not just
any nonzero exit. Keep the generated JSON and `target/orca-cli.*` local.
BuildKit can reuse native stages; release and worker invocations are fresh.
This is not a clean rebuild or a native repeatability test. The two
historical deadline cases alone take at least two minutes.

## Add a distribution

1. Write a trusted capture runner and a decoder beside [gate.py](gate.py),
   not inside a package. The runner owns admission, immutable build locks,
   job isolation, cancellation, scratch and output bounds during execution.
   Verify bytes **before** running them. Hand the gate `Capture` objects
   tied to those jobs. Paths, result labels or version strings from a
   document are not evidence. Never ask a candidate to choose its native
   oracle. Shared helpers require a separate upstream export check.
2. Define a `Case` per fixture and reference. Pin `Subject` (distribution,
   release, source commit, printer, nozzle, ordered profile chain digest,
   placed fixture digest, requested format and required features), native
   and browser `Build` (artifact, recipe digest and runtime), expected
   settings and normalized reference digests, and the output cap. Construct
   the required matrix independently of available results. Never derive a
   golden digest from the current candidate.
3. Implement `decode(bytes) -> Inspection`. Refuse malformed output. Preserve
   executable ordering and unrecognized differences. Include effective
   configuration, observed features, dimensions, deposition by role,
   travel, tools and materials, temperatures, estimates and speeds. Add
   distribution-specific checks, e.g. checksummed binary decoding or
   sliced-3MF plate identity. The [U1 decoder](orca.py) is **not** a
   generic G-code interpreter. Do not apply it to other firmware.
4. Call `compare(case, native, browser, repeat, decode)` for each reference
   and attach native diagnostics locating divergent paths. A match requires
   all three normalized exports to equal the reviewed pin, exact resolved
   settings, equal effective settings and measurements, all required
   features and observed quiet warning channels. Missing warnings are not
   an empty list. There are **no numeric tolerances**. A decoder must
   justify every normalization. `rawRepeatable` compares the two complete
   browser byte streams independently of `normalizedRepeatable`.
5. Call `assess(required, reports, resources)` on the complete in-memory
   comparison. A `Resources` record is the trusted runner's result for
   the exact browser build and set of subjects, with the digest of the
   underlying report. A failed suite, a missing row, a different variant
   or missing evidence cannot pass. Do not ingest self-reported booleans
   or serialized comparison reports as attestations. A single-run `status`
   of `match` is diagnostic only; its `qualification` is always `blocked`.

## Combine native evidence

For [#176](https://github.com/prism3d-app/prism3d-slicer/issues/176), apply
the same check to stock OrcaSlicer, PrusaSlicer, Bambu Studio, Snapmaker
Orca and ELEGOO Slicer, **one distribution and reviewed build at a time**.
Use [architectures.py](architectures.py) in the trusted test coordinator:

```python
from qualification.comparisons import architectures as arch

reviewed = arch.Candidate(checkout_sha, target, locked_wasm_sha256, locked_worker_sha256)
required = {"arm64": arm_cases, "amd64": amd_cases}
arm = arch.Report(arm_job, arm_builds, arm_comparisons, arm_resources)
amd = arch.Report(amd_job, amd_builds, amd_comparisons, amd_resources)
decision = arch.qualify(reviewed, required, (arm, amd))
```

- Set the review pins independently of the observations. Keep identical
  `Case` keys, `Subject`s, settings, normalized exports and limits. Pin
  the exact `Build`s per CPU: runtime labels and recipe digests can differ
  for host toolchains. The browser artifact is the common WASM; native
  executable pins must be disjoint. No automatic repinning.
- Record `Job` from trusted runner evidence, not a matrix label. Require
  verified native Linux execution throughout, including the browser and
  reference; if unknown or translated, `native_linux` is not true. Record
  canonical `arm64` or `amd64`, runner identity and unique job identity
  (run, attempt, job and matrix replica). Measure the actual bytes with
  `Candidate.measure(revision, target, wasm, worker)` and record the
  measured recipe digest. `builds` holds two clean builds on distinct
  runners and jobs per CPU. A build job may also run the comparison.
- Pass the complete flat `gate.compare` rows and `Resources` for that job.
  Keep distinct resource report digests including run provenance. Require
  the original time, memory, scratch and write limits, cancellation and
  recovery. Diagnostic extensions or an expected timeout are **not** passes.
  The coordinator checks `assess` on both and compares all three captures
  per case across hosts, not just the `status` fields.

Pass only the reports actually available, even an empty tuple. Anything
short of both complete reports returns `qualification: blocked` with a
reason. No existing replay supplies that pair. The
[executable example](../../tools/ci/tests/qualification_architectures_test.py)
uses reduced controls, not production evidence. This in-memory check does
not authenticate a runner, transport reports or authorize packages. Only
a combined `match` can support [the qualification handoff](../../docs/engine-architecture.md#qualification-handoff).

## U1 evidence and limits

[u1.py](u1.py) reuses the [#78 experiment](../../tools/ci/orca_cli/channel/results.md)
including the [#71 controls](../../tools/ci/orca_cli/wipe/results.md)
and [#21](../resources/README.md) without changing them. Check the
manifest for the twelve ordered preset paths plus indexes/model, toolchain,
recipe and patch digests, worker/glue locks, independent CLI ELF and
actual Chromium version. Native and browser builds use stock OrcaSlicer
2.5.5 at `3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a`. The release executable
is an additional check, not the source-built core. Only the generator
timestamp is replaced. All other output including comments and whitespace
remains significant. Matching command hashes alone is insufficient.

- The redistributable synthetic box is 10 × 8 × 3 mm at (33, 27, 0) and
  translated +30 mm in X. The 20 × 20 × 3 mm channel opens south or west.
  STL bytes, including face order, are pinned. The decoder checks actual
  XY deposition endpoints inset 0.21 mm (half the 0.42 mm perimeter)
  from the placed bounds. Z annotations run from 0.25 to 3.05 mm over
  15 layers; a bridge height annotation is not another layer. The complete
  export pin also covers actual Z commands, startup/shutdown and mesh area.
- Compare layer `G1` commands, inherited feed in mm/min, explicit XYZ,
  relative E, wipes, tool commands, heated bed and nozzle commands,
  estimates and deposition roles. The two walls, solid/sparse infill,
  bridges, **absence** of supports, one PLA slot and tool 0 apply only
  to these fixtures. No positive support or multicolor claim. The
  requested tower is normalized off for one filament. The native helper
  rejects validation warnings; the release receipt and worker warning
  count/console are different observation channels, not a proof of
  complete warning propagation.
- The historical [#1590 proof](https://github.com/prism3d-app/prism3d/issues/1590)
  must reject both placements at zero-based command 107 (`F2719` vs
  `F2720`); XYZ differs on layers 1, 2, 3, 11, 12 and 13. Its worker does
  not export settings or warning counts. Only 787 of the helper's 790
  settings match the CLI. Both stock and fine workers time out on nine
  knurls with no output, then demonstrate cancellation and recovery.
- The width-only worker (`widthControl`) agrees with its separately compiled core on all four
  fixtures and with the release on both boxes. Both channels have matching
  settings but differ from the release at XYZ command 1008 (south, layer 4)
  and 722 (west, layer 3). `first` includes feed and progress changes;
  `firstPath` instead aligns spatial moves by layer.
- The geometry worker (`comparisons`) additionally changes spacing and
  clipping arithmetic. Require all four exports to match the release
  and the source-built controls (contracted box core; `matrix/both` for
  the channels). No historical resource report applies to this build.
  The candidate therefore remains **blocked** despite eight matches.
