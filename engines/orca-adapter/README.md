# Stock OrcaSlicer 2.5.5 through the plate SDK

**No-go for enabling, distributing or printing.** This is a source-built
serial wasm32 candidate for [#22](https://github.com/prism3d-app/prism3d-slicer/issues/22),
not an approved package. It has a new entry point, worker and artifact
identity. Neither the [frozen smoke bridge](../orca/browser.cpp) nor the
[#78 diagnostic worker](../../tools/ci/orca_cli/channel/results.md) is
called to slice a plate. The application and its native executor are not
required. Snapmaker here is a **printer vendor in stock Orca**, not the
Snapmaker Orca distribution.

## Reproduce

From the root with Bun 1.4.4, Python 3.11+, native Linux ARM64 or AMD64,
matching Docker with BuildKit, cgroup v2 and `shasum`:

```sh
bun install --frozen-lockfile --ignore-scripts
bun test engines/orca-adapter
python3 -B -m unittest tools.ci.tests.orca_plate_test tools.ci.tests.orca_sections_test
docker pull mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
```

Choose **one** short replay for the native host:

```sh
sh engines/orca-adapter/verify.sh          # Linux ARM64
sh engines/orca-adapter/verify.sh --amd64  # Linux AMD64, no other arguments
```

For [#176](https://github.com/prism3d-app/prism3d-slicer/issues/176),
use fresh runners at the same revision, twice per architecture. Do not
share a checkout or build cache between runs. The runner, kernel, Docker
daemon and Playwright process must agree on `platform`. Do not use QEMU.
On AMD64 the [staging step](amd64.py) verifies the frozen Dockerfile and
changes only its `deps` stage in a temporary copy. It checks BuildKit's
own platform and uses the AMD64 leaf of `emscripten/emsdk:6.0.10` (index
`sha256:e077d54e2b8970575ebc4f185ac1de0b95c05f2b266134d4ba27449af7aebf65`).
The [ARM64 proof](../../docs/orca-wasm-smoke.md) and native references
remain ARM64 evidence. The AMD64 `buildSha256` binds that baseline and
the separate compiler and staging inputs; compare the four **artifact**
hashes across hosts, not the recipe hashes.

Both runs require the same [segmented lock](artifacts.sha256). Inspect
stderr for the observed hashes even if verification fails. Missing or
different bytes stop the run before Chromium; investigate the first
divergence, never repin from the logs or substitute a previous build.
`--amd64` cannot request a variant, `--capacity` or an APP comparison.
Use the [full standalone comparison](#full-standalone-sdk-comparison)
for the large plate on either host.

This is the headless **API** replay (`orca-sdk` in Engine replay). No
Prism3D checkout, editor, HTTP service or printer is needed. The
[consumer build](../../tools/ci/build-sdk-consumer.sh) packs this SDK,
bundles the trusted catalog projection separately and compiles the
[caller](consumer.ts) in a temporary directory with only that projection
and the packed public exports. The four pinned engine artifacts are
unchanged. The browser uses the packed client, not the in-tree bundle
produced alongside the worker. `clientSha256` identifies that client
separately from the engine build.

For each of the seven short cases, the workflow's `downloads` summary
reports the printer, format, initial and retry byte counts and SHA-256s,
normalized command digest, estimates and warning codes. `resources.first`
and `resources.repeat` keep separate scratch bytes and WASM capacity for
the conformance and exact-output-limit attempts, respectively. Both
`firstProgressMs` and `downloadMs` start before catalog lookup and
validation on the caller's monotonic clock. They end at the first SDK
progress event and the verified download, respectively, before debugger
transfer or worker cleanup. The page may already cache the module bytes.
These are not cold compile times, printer time estimates or a new deadline.
The container peak covers the whole suite, not one job.

The native comparison logs one JSON line per job with `settingsSha256`,
normalized commands digest, warning codes, estimates, byte counts and
both resource observations. Compare `pair` with the native two-tool
reference and `original` with the nine-knurl settings control. Do not
substitute another profile just because it uses the same tool count.
Neither timings nor scratch measurements enter the shared result digest.
Raw G-code, setting values and full receipts stay on the runner.
The short replay verifies checked
downloads and regression fixtures, **not** independent release parity.

For the additional release comparison on **ARM64 only**, run the following
instead of the short replay. It also needs the [existing ARM64 CLI launcher prerequisites](../../tools/ci/orca_cli/README.md#reproduce-locally),
including a local Prism3D Git checkout containing `e3ac339c`. This checks
both references via the [#7 gate](../../qualification/comparisons/README.md),
not a second invocation of the SDK as the native oracle.

```sh
mkdir -p target
sh engines/orca-adapter/verify.sh --capacity /path/to/prism3d > target/orca-plate-report.json
```

`--capacity` adds a separate Linux ARM64 reference build, the two-tool
comparison and the long nine-knurl browser run. It works without the app
path; the path adds the four existing release and native comparisons.
The default replay runs only the short jobs and skips the large native
build. Allow several minutes and use warm build caches. Do not run this
as a general file loader or on a machine short of memory.

Exit zero means the **blocked** evidence reproduced. Inspect `noGo`,
`refusals`, `jobs`, `capacity` and (with the app checkout) `u1.comparisons` and
`u1.blocked`. Unknown drift or a missing capture fails the command.
Only generated geometry enters the browser and native tests. Keep the
JSON and the launcher's `target/orca-cli.*` local. No live hardware,
printer credentials, uploaded assets or third-party engine services.

## Full standalone SDK comparison

Dispatch `orca-sdk-full-native` for two fresh builds on each CPU, or
run one host locally with the prerequisites above:

```sh
sh engines/orca-adapter/verify.sh --sdk-full amd64  # or arm64 on ARM64
```

No app checkout, external release, translation or printer is involved.
Each host checks the same segmented worker and packed caller. In addition
to the short cases, run the 700-layer download twice with the real 60 s
watchdog interruption in between. The retry gets exactly the first run's
output and scratch byte counts. Both downloads use the expanded deadline;
neither counts as success under the [standard limits](#capacity-and-recovery).
Expect 36 closed workers, including cancellations and failed jobs.

For `--sdk-full` and `--sdk-sections`, both hosts [stage](amd64.py)
the pinned compiler and check BuildKit's platform for every SDK variant.
`buildSha256` includes that host's image leaf and staging script. Within
one job BuildKit can reuse the SDK stages through `smoke` when building
the native references. Native compilation remains separate and both
`plate-check` runs bypass the cache. Never share caches between jobs.
The short ARM64 replay and historical `--capacity` comparisons still use
the unmodified ARM64 Dockerfile as their base.

The [comparison](sdk_full.py) checks the original and
[portable](#portable-width-and-spacing-replay) native drivers in separate
temporary directories. Neither export is mounted in Chromium. Verify
the placed meshes, settings, processor warning, byte length and entire
timestamp-normalized digest against fixed controls on both downloads.
`capacity.native` records `matchesSdk` separately for each driver and
plate. The portable driver must match both plates on both hosts, as
observed in [#213](https://github.com/prism3d-app/prism3d-slicer/issues/20#issuecomment-8253154669).
The original ARM64 driver must also match. The original AMD64 driver
must reproduce **both known mismatches** as negative controls, never as
alternate SDK digests. Unexpected drift fails the run. The independent
`verify-reference.sh --amd64` comparison still exits nonzero.

Read the first/retry phase timings, heap, scratch and container peak per
runner. Only deterministic results enter the [cross-host comparison](../../docs/ci.md#native-engine-comparisons).
Success reproduces a **blocked** result, not stock release parity, a
production memory budget or permission to enable the engine.

The [four-host baseline](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52963160974)
at `9386a8e` reproduced all eight full downloads. The 700-layer fixture
took 164.89–198.92 s on AMD64 and 206.67–210.83 s on ARM64 with expanded
limits. The observed `process` phase accounted for 142.36–186.26 s across
these runs. All four standard attempts timed out at 40% progress.
Use the [paired comparison](sections/README.md#paired-standalone-sdk-comparison)
to measure a different worker on the same host, not against historical times.

## Standalone workload budget

The [#217 replay](https://github.com/prism3d-app/prism3d-slicer/issues/21#issuecomment-8259712867)
failed its four-host gate. Under the combined 60 s and 8 MiB limits,
two optimized runs reached the scratch limit before the timer and two
timed out first. With time isolated, all four refused the same 294,530-byte
growth at 8,167,761 charged bytes. A scratch refusal isn't a timeout.
Keep `--sdk-sections` for that comparison.

The separate `orca-sdk-envelope-native` trial asks whether the reviewed
section worker can **finish** this fixture reliably and still stop a
write one byte over either cap. For one host, use the prerequisites above:

```sh
sh engines/orca-adapter/verify.sh --sdk-envelope amd64  # or arm64 on ARM64
```

The limits are test hypotheses, not new SDK defaults. The eight optimized
downloads in #217 took 55.22–83.47 s and used 149,460,362 output bytes and
299,156,067 logical scratch bytes. Round up the byte requirements to
144 MiB and 288 MiB, test a two-minute deadline and cap the whole
offline Chromium container at 3 GiB with two CPUs and no extra swap.
Keep the compact worker's 2,047 MiB WASM ceiling.

1. Download the complete 700-layer file through the packed SDK. Require
   both the SDK deadline and the caller's time through Blob verification
   to fit 120 s. Only the latter includes preparation and download together.
2. Run with **output** one byte short of the observed length and exact
   scratch, then with exact output and **scratch** one byte short. Both
   must reject the same final block after the full first pass and identical
   section work, with no returned file. A timer or earlier refusal fails.
3. Retry with both exact byte limits in a fresh worker. Require the same
   recipe, estimates, warning, placed mesh, settings and entire normalized
   export. Run the existing short and wide tests and check all 37 workers
   closed. Compare both native drivers as in the full standalone replay.

Read `capacity.envelope`, `capacity.downloadMs` and `peakBytes`. The
four-host receipt includes the budget and refused block size, not the
timings. No `nine` entry belongs in `capacity.standard.failures` here.
This trial cannot supply watchdog, stock release or qualification evidence;
even success is `blocked`. Nothing falls back to the expanded 900 s
deadline for the large plate.

## Native pair/nine identity only

To measure the **executable**, not its output, run one command on each
matching native Linux host with Python 3.11+ and Docker BuildKit/buildx.
Repeat on two clean runners per architecture at the same revision.
No APP checkout, Bun install, browser, fixture or translation is needed.

```sh
sh engines/orca-adapter/build.sh --arm64-reference-build
sh engines/orca-adapter/build.sh --amd64-reference-build
```

Each successful build prints one `SHA256  native-build/reference` line to
stdout. ARM64 must match the [existing pair/nine lock](capacity.py).
AMD64 reports a **proposal**, never a replacement ARM64 pin. Compare the
two results **within** each architecture. Inspect stderr for the upstream
revision, SDK image leaf, target, staged recipe, patch and source hashes,
Ninja build plan and catalog. Investigate differences rather than using a
log as a lock. Unlike the common wasm32 module, native ELF files for the
two processors must differ.

The [build-only recipe](reference_build.py) takes the compilation steps
from verified copies of the frozen core, wipe and [plate](reference.Dockerfile)
recipes. It preserves the separate native prefix, release flags, three
contraction sites, fillet change and the two-tool and nine-knurl driver.
The AMD64 copy selects the matching emsdk leaf, Clang target
`x86_64-linux-gnu` and CMake processor guard. Both check the BuildKit host
and ELF machine. No reference, including the earlier control drivers,
is invoked. Only checksums leave the build. An executable identity is
not native slice evidence, a capacity result or permission to execute
an unreviewed binary.

## Locked native pair/nine comparison

From the root on the matching native Linux host with Python 3.11+, Node
and Docker BuildKit/buildx:

```sh
sh engines/orca-adapter/verify-reference.sh --amd64
sh engines/orca-adapter/verify-reference.sh --arm64
```

This command runs only the two-tool boxes and the full 700-layer nine
knurls. No app checkout, release CLI, browser or external model. It does
not enable `verify.sh --amd64 --capacity` or alter ARM64 evidence.

The [reviewed AMD64 records](reference-amd64.sha256) and [staged build
recipe digest](reference_check.py) come from [first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52870001606/job/163672779497)
and [repeat](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52870001606/job/163672780042)
at `0199debb1e9b9d4f7db20ac4d9c2da22c1d0b541`. All 14 hashes repeated.
The [ARM64 first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52870001606/job/163672780107)
and [repeat](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52870001606/job/163672780189)
matched the [ARM64 records](reference-arm64.sha256) and prior executable. Only the Dockerfile,
CMake processor guard and ELF differed across architectures.

The [reference stage](reference-check.Dockerfile) uses the
[uncached pair/nine checks](plate-run.Dockerfile) to verify all
build records, including the executable and catalog, and the generated
nine-knurl mesh **before** invoking either case. Run as UID 10001 with
no network, 256 MiB temporary storage, a 160 MiB file limit, 60 s for
`pair` and 480 s for `nine` (5 s kill grace). Raw files stay local in
a temporary directory. The report checks both placed box meshes, the
nine-knurl mesh, output sizes, complete timestamp-normalized exports and
exactly one `1000C001` processor warning per case. A mismatch exits
nonzero. Diagnostics include hashes and selected numeric samples from
known synthetic layers, never raw commands or settings.

The [AMD64 run](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52875089802/job/163689810486)
at `9391ed78` differed from both full-output controls: 448,938 vs
448,971 bytes for `pair` and 149,463,679 vs 149,460,362 for `nine`.
The normalized hashes differed too. Do not adopt the new hashes.

Compare `native stream` rows across CPUs by plate and layer, starting
with startup (0). The [streaming trace](stream_trace.py) hashes ordered
commands without comments, then separately the XY words and E words
of G0–G3 moves, including retractions. This localizes changes without
logging commands or profiles. It does not resolve modal coordinates,
infer deposition, or replace the full normalized comparison. The latter
still fails on any drift even when the projections match.

At `eb9e4fe8`, the [ARM64 control](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52881061063/job/163709625763)
matched both exports. The [AMD64 replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52881075075/job/163709669885)
reproduced both mismatches. `pair` retained all 13,760 commands by count
and matched XY and extrusion on every layer, but command hashes differed
on layers 2–15. `nine` differed on all 700 printed layers; XY and E
first differed at layer 4 and matched again at layer 697. The first
count difference was 10,519 vs 10,518 commands on layer 29. A count
difference alone cannot identify an insertion or deletion.

For those first differences, compare `native detail` batches on the
same revision. Check contiguous one-based `first` ordinals and total
row counts against each `native stream` summary before comparing.
Each row gives the current role (or wipe marker), opcode and 16-hex
SHA-256 prefixes for the command, XY, extrusion and explicit feed
words. Unknown labels become `other`; absent fields are null. Prefixes
are diagnostic hints only. Compare fields by ordinal until the first
change; do not interpret all subsequent changes as independent if a
command was added or removed. Only `pair` layer 2 and `nine` layers
1, 4 and 29 are traced, with at most 64 rows per batch. No raw commands,
comment text or settings values leave the runner.

At `6b8c712c`, the [ARM64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52886706772/job/163728598859)
and [AMD64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52886720226/job/163728648064)
traces located four explicit feed changes on `pair` layer 2. On `nine`
layer 1 the progress updates moved, but the ordered M73 and non-M73
streams each matched separately. On layer 4 the first changed extrusion
and XY words were in sparse infill at commands 562 and 589. On layer 29
the ARM64 path contained an extra sparse infill point at command 10,480.

`native sample` reports selected decimal words at 19 one-based command
ordinals across these three motion layers, including progress commands
when counting. Only a complete layer command hash from the two runs
above permits numeric logging. Compare F, E and explicit X/Y values as
decimals; don't assume an omitted axis is zero. Around the extra point,
compare ARM64 10,481 with AMD64 10,480 before interpreting the extrusion
change. These samples neither bound the worst difference over the plate
nor establish a print tolerance. Both full export checks still apply.

At `2f273c9d` compare [ARM64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52891383334/job/163743959576)
with [AMD64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52891383219/job/163743956364).
All six sampled feeds were 0.001 mm/min higher on AMD64. On `nine`
layer 4, E was 0.00001 mm lower at 562 and 571, and Y was 0.001 mm
higher at 589, 617 and 618 with identical X. On layer 29 compare the
two ARM64 moves after 10,479 with the one AMD64 move to the same XY.
The intermediate point lies 0.012225 mm from the straight segment;
the E words sum to 0.03758 vs 0.03757 mm. The [paired analysis](https://github.com/prism3d-app/prism3d-slicer/issues/20#issuecomment-8243393863)
does not establish a cause or equivalence.

Both locked executables already include the [box trace](../../tools/ci/orca_cli/wipe/trace.patch).
Capture only `pair` stderr in the temporary replay directory. After
checking inputs, [classify](pair_trace.py) at most 256 KiB against the
[independent predictions](../../tools/ci/orca_cli/wipe/contraction.md).
`pair trace` reports exact tuple counts, not raw stderr:

- `width`: scaled width, spacing, height and resulting width.
- `wallFlow`: width, area and effective flow. `wall` also requires the
  writer feed predicted for the indicated **candidate** cap (12 or
  18 mm³/s). `wipe` compares speed alone.
- `other` counts unmatched tuples; `unclassified` counts unrelated lines.

`fused` and `separate` identify numerical predictions, not instructions.
Rows have no tool, layer or command IDs. Do not assign a row to a final
feed by value alone, or use this external-wall trace to explain infill.

## Whole-plate motion diagnostic on native AMD64

Run `sh engines/orca-adapter/verify.sh --motion-amd64` after the usual
install and Playwright pull, or dispatch `orca-motion-amd64`. No app
checkout, emulation, shared build cache between hosts or uploaded
G-code is needed. This is **not** `--capacity` or a timing measurement.
The standard short runs and the two native-only replays remain separate.

On one AMD64 host, build the locked segmented worker and the independent
AMD64 driver. Slice `pair` and `nine` once each through the packed SDK
in offline Chromium. Only the Node harness reads the two native exports.
Copy the verified large browser download in 1 MiB chunks before header
normalization. Check the copied bytes against the SDK result and the
native bytes against the host files. Require the SDK downloads to match
the reviewed normalized controls also reproduced by **native ARM64**.
This is an SDK/native comparison on AMD64, not execution of an ARM binary.

The [comparison](motion.mjs) projects each printed layer onto the ordered
G1 endpoints with X or Y, including travel and wipes. The [first replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52901613295)
stopped on a single-axis move before reporting any measurements. Track
position separately for each export. Startup G0/G1 moves can establish
position but do not contribute to the measured layers. Carry coordinates
across layer markers, respecting G90/G91. An omitted axis stays fixed;
G92 E0 does not reset XY. Homing invalidates the affected coordinates
until they are explicitly positioned again.

Compare the two polylines at equal fractions of their total XY lengths.
Between consecutive vertex fractions from either side, the displacement
vector varies linearly, so the maximum distance occurs at a breakpoint.
This includes extra intermediate vertices without shifting all subsequent
command indices. A stationary path stays at its only location. Reject
missing layers, unknown coordinates, XY resets, arcs and unsupported G1 words.

Each `motion` row reports the largest such separation (`maxDistanceMm`,
one-based `maxDistanceLayer`), largest absolute layer length difference,
and largest absolute change in a layer's signed sum of E words (mm).
`maxFeedChange` compares explicit F words by ordinal (mm/min) only where
counts agree; `unequalFeedCounts` counts excluded layers. Report differences
in the ordered M73 payloads and other commands (including Z) separately.
The projection excludes startup, inter-layer connections, timing and
implicit firmware motion. It is neither a deposited-material comparison
nor a print-quality bound. **No tolerance**: measurements are diagnostic
only. The same full export checks still fail on either mismatch.

The [first complete measurement](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52909238036/job/163802415451)
at `34550806` found zero XY separation on `pair` (12,307 endpoints per
export). On `nine`, 5,239,518 SDK vs 5,239,496 native endpoints gave
**55.9743 mm at equal path progress on layer 696**. This is not the
distance between printed features. For example, visiting the same two
strokes in opposite order can produce a large value. One layer had
unequal feed counts and one had a different non-feed, non-progress
command projection. Check the separate Z, tool, temperature, fan,
acceleration and unclassified counts; changes in interleaving may affect
the combined projection even if the separate sequences match.

The [coverage diagnostic](coverage.mjs) also compares the **sets** of
positive-E, nonzero XY segments between consecutive endpoints within
each layer. Use the fixed U1 relative extrusion convention; reject M82.
Exclude travel, negative E, stationary priming and the connection from
the previous layer. Search in both directions for the largest distance
from any point on one set to the nearest segment in the other (symmetric
Hausdorff distance). This ignores traversal order and repeated visits.

- `maxCoverageLowerMm` is the largest sampled distance; `maxCoverageLayer`
  identifies that sample. `maxCoverageUpperMm` bounds the scan, including
  the interiors of segments. Refine until the interval is at most 0.0005 mm
  wide per layer. This resolution is **not** an acceptance threshold.
- `orderedPeakCoverageUpperMm` reports the upper bound on the layer with
  the largest equal-progress separation, which may not be the layer
  with the largest coverage gap.
- `maxDepositLengthChangeMm` and `maxDepositEChange` report the largest
  absolute layer differences in summed segment lengths and positive E.
  They do not describe local material distribution, bead width, Z or
  physical print error. Keep the full-output comparison authoritative.

The [first coverage run](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52916272255/job/163825443507)
at `50a1e1b7` found zero separation for the 10,517 segments per side on
`pair`. On `nine`, the largest centerline gap was between 0.368122 and
0.368146 mm (5,139,562 SDK segments vs 5,139,537 native). The sample
establishing the lower bound was on layer 696. The same layer had
unequal feed counts and a difference outside the original command
categories. The 55.9743 mm ordered peak is **not** a feature offset,
but the discrepancy cannot be attributed to order alone.

`coverageWitness` reports which side supplied the farthest sample,
its last recognized `;TYPE:` label and one nearest segment's label on
the other side. Ties need not have unique roles. Unknown labels become
`other`; a zero lower bound has no witness. Independently compare only
`Outer wall` segments so nearby infill cannot mask perimeter differences.
Check `outerWallLayers` alongside the outer-wall bounds; this projection
does not include roles such as `Overhang wall`. A wall present on just
one side fails the comparison.

The additional command groups distinguish Klipper velocity limits,
pressure advance, object boundaries, G92 and jerk settings. A change to
the set of distinct `other` payloads increments `changedVocabularyLayers`;
repetition or reordering alone does not. The ordered comparison still
detects those differences. No command text is included in the report.

At `af17a194`, the [feature comparison](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52925053442/job/163854066403)
reproduced the coverage bounds above. The farthest sample on `nine`
layer 696 was on a native AMD64 `Internal Bridge` segment. A nearest
SDK segment was an `Inner wall`. The `Outer wall` centerline sets
matched on all 700 `nine` and 15 `pair` layers. This does not measure
bead width or prove bridge support or print quality. The remaining
`other` sequence difference on 696 was in `SET_VELOCITY_LIMIT`; the
distinct payload set was unchanged, not necessarily the order or
number of uses. Both complete native exports still failed.

`settings` is a digest, not a settings file. The [capacity comparison](capacity.py)
binds `nine` to the original single-slot job, which the [U1 matrix](../../qualification/comparisons/u1.py)
checks against the [resolved settings pin](../../tools/ci/orca_cli/compare.py).
The earlier [two-slot probe](../../tools/ci/orca_cli/candidate/results.md#two-slots-settings-only)
used Generic PLA twice, not Generic PLA plus High Speed. The latter
pair's lock comes from the independent [packed SDK measurement](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52876661949/job/163695768984)
at `fb4b7e03`. Both native runs must match the settings and mesh pins
before emitting layer fingerprints. Even a successful run reports
`blocked`, not release parity or qualification.

## ARM64 contraction matrix (build only)

At `f63eb223`, [ARM64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52896869193/job/163762020004)
and [AMD64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52896869721/job/163762021196)
each reproduced all 2,284 records from the prior measurements. The
two-box traces matched the fused and separate predictions respectively
for 112 of 120 width rows, 28 of 30 wall-flow rows, 14 complete wall
feeds and 14 wipe speeds at the 12 mm³/s candidate cap. The predictions
round to 9741.909 and 9741.910 mm/min, consistent with the observed
0.001 mm/min change. They do not explain the sparse-infill path.

Run `sh engines/orca-adapter/contraction-build.sh` on native Linux ARM64
or dispatch `orca-contraction-build` twice on fresh runners at the same
commit. No app, browser, fixture, translated execution or printer is
involved. Start from the [reviewed build](reference-arm64.sha256);
verify the recipe, all build records and the executable before changing
anything. Keep the compiler target and sources fixed. ARM64 can switch
contraction without adding CPU features to the AMD64 baseline.

The [matrix](contraction.py) changes just one `-ffp-contract` setting
between links. Read each three-bit name from left to right:

| Bit | Translation unit | Hypothesis |
| --- | --- | --- |
| First | `VariableWidth.cpp` | Extrusion width and resulting feed |
| Second | `Flow.cpp` | Spacing and area calculations |
| Third | `clipper.engine.cpp` | Clipping intersections |

`1` permits contraction; `0` disables it. `111` is the unmodified driver.
For every object require exactly two stable identities, with more fused
instructions in the `on` disassembly. These are static instruction counts
for the whole object, not runtime counts at one expression. Require eight
distinct executable digests. Only `matrix.sha256` and `objects.json`
leave the build. Compare both files and recipe hashes across runs before
reviewing any proposed identities. No new driver is run or accepted here.

## ARM64 contraction replay

The [eight executable pins](contraction.sha256), recipe and object report
come from [first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52902634779/job/163780830633)
and [repeat](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52902641637/job/163780852869)
at `994895d82871734aa2cc747068d75f96193adfa1`. Different ARM64 hosts
reproduced all 24 object records. Each object contained zero fused
instructions with contraction off and respectively 5, 9 and 23 with it
on (width, flow, clipping). These are not execution counts.

This is a separate opt-in diagnostic. Run
`sh engines/orca-adapter/contraction-replay.sh` on native Linux ARM64
with the same prerequisites as the locked reference replay, or dispatch
`orca-contraction-replay`. The uncached execution stage verifies the
entire ordered manifest, every executable, the object report and the
generated nine-knurl mesh **before the first launch**. Use the same
isolation, file limits and per-plate deadlines as the reference. Keep
the temporary directory local; allow space for eight large exports.

`111` must reproduce both original normalized exports and byte counts.
For each combination, check settings, placed meshes, the warning and
layer counts. Compare `contraction` rows by mode and plate. `changed`
counts layers differing from `111`; `first` gives the first difference
or null. Startup is layer 0. Compare command counts, ordered commands,
explicit XY and E projections separately. An unchanged projection is not
a full match. The runner reports every valid comparison before failing
on any full export mismatch; an invalid control stops the comparison.
Compare each normalized digest with the independent AMD64 evidence, not
just its file length. Do not substitute intervention outputs as references.

### Which switches reproduce the native differences?

On these two fixtures, **disabling contraction in `VariableWidth.cpp`
and `Flow.cpp` on ARM64 reproduced both complete AMD64 exports**. The
[16-case replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52905745323/job/163791015897)
at `3bd7c7cd` finished all cases, then failed the unchanged full export
check on ten. Compare the [original ARM64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52896869193/job/163762020004)
and [AMD64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52896869721/job/163762021196)
byte counts and timestamp-normalized SHA-256s. Each row below covers
**both** clipping settings; toggling clipping alone never changed either
export in this experiment.

| Width | Flow | Pair export | Nine export | Nine layers with changed XY / E vs `111` |
| --- | --- | --- | --- | ---: |
| On | On | ARM64 | ARM64 | 0 / 0 |
| On | Off | ARM64 | Neither (149,475,785 bytes) | 693 / 693 |
| Off | On | AMD64 | Neither (149,448,256 bytes) | 0 / 0 |
| Off | Off | AMD64 | AMD64 | 693 / 693 |

On `pair`, width alone changed commands on 14 layers, starting at 2;
XY, E and command counts never changed. On `nine`, disabling flow alone
was sufficient to change XY and E from layer 4 and command counts on 12
layers starting at 29. Disabling width alone changed commands on 699
layers without changing either the XY or E projection. These observations
isolate translation units, **not** a specific expression, a worst-case
print discrepancy or an architecture policy. In particular, clipping
did affect the separate [west channel](../../tools/ci/orca_cli/channel/results.md).

To recheck the recorded pattern without rebuilding, use the unmodified
job log, or capture stderr from a fresh `contraction-replay.sh` run:

```sh
mkdir -p target
gh api repos/prism3d-app/prism3d-slicer/actions/jobs/163791015897/logs > target/contraction.log
python3 -B -m engines.orca-adapter.contraction_results target/contraction.log
```

The [offline regression](contraction_results.py) requires all 16 ordered
records, driver identities, full digests, sizes, first and total differing
layers, and the exact failure list. It counts how often toggling one
switch changed the normalized export while holding the other two fixed
(four comparisons per switch per plate). Success means the **blocked**
pattern reproduced. A log alone cannot attest to runner provenance;
this checker never runs in the export gate.

## Portable width and spacing (build only)

The [hardware experiment](#amd64-reverse-experiment-build-only) requires
AVX and FMA on AMD64. The [portable candidate](portable_build.py) instead
requests one binary32 rounding with `std::fmaf` at the three width
conversions and one spacing calculation. `unscale<float>` still rounds
before the width correction. Disable implicit contraction in
`VariableWidth.cpp` and `Flow.cpp` only. Leave the Clipper2 control,
CPU target, independent driver inputs, browser worker and original
acceptance checks alone. This candidate is not a replacement oracle.

Run `sh engines/orca-adapter/portable-build.sh` from the root on each
native Linux host, or dispatch `orca-portable-build` twice at the
same revision. The [build](portable.Dockerfile) checks the unmodified
architecture-specific reference first. Only the candidate source,
build plan, object, code-generation report and executable **digests**
and static code-generation counts leave the build. No slicing occurs.

- Compare the two edited source digests across CPUs. Compare the full
  eight-record manifest and recipe within each pair of fresh runners.
- On baseline AMD64 both edited objects must import `fmaf` and contain
  no hardware FMA instructions. The math library may choose a hardware
  implementation at runtime; this check does not prove execution on a
  CPU without FMA. On ARM64 inspect fused instructions in both objects.
- Review identities before execution. Matching arithmetic on these two
  fixtures would not itself establish release parity or qualification.

## Portable width and spacing replay

The [ARM64 manifest](portable-arm64.sha256) and build recipe matched on
[first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52948376258/job/163931606099)
and [repeat](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52948384895/job/163931635434)
at `d232ddf1fd91ceb7bba96acf8e11b44aba2060b2`. The two objects contained
three fused instructions in `VariableWidth.cpp` and four in `Flow.cpp`.
The [AMD64 manifest](portable-amd64.sha256) and recipe also matched on
[first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52948376258/job/163931605680)
and [repeat](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52948384895/job/163931635077)
at that revision. Both objects imported `fmaf` without direct FMA
instructions. Both edited source files matched across architectures.

Run `sh engines/orca-adapter/portable-replay.sh` on each native Linux
host or dispatch `orca-portable-replay` for both. The [replay](portable_replay.py)
checks the original reference build before the edit, then checks the
candidate manifest and all eight files before either launch. It uses
the [same bounded, offline execution](plate-run.Dockerfile) and full
export checks as the original pair/nine comparison. No AVX or FMA
host guard, CPU emulation or fallback to the original driver.

Expect the original settings, meshes, warning and timestamp-normalized
exports (448,971 and 149,460,362 bytes) on **each** architecture.
Agreement between the two candidates alone is insufficient. Even a
successful `portable` receipt stays `blocked`: this is a modified
native driver, not an independent stock release or a browser build.

## AMD64 reverse experiment (build only)

Can the opposite compiler intervention reproduce the ARM64 results
on AMD64? Run `sh engines/orca-adapter/fma-build.sh` on native AMD64
or dispatch `orca-fma-build` on two fresh hosts at one revision.
This is a diagnostic, **not** a change to the baseline CPU requirement,
native oracle, SDK worker or output locks.

The [build](fma.Dockerfile) verifies the original recipe and all AMD64
reference identities before modifying a disposable copy. The
[experiment](fma_build.py) checks the source digests and adds only
function-level compiler target attributes. No global `-mfma`, changes
to the arithmetic expressions, browser arithmetic patches or changes
to Clipper2. Compare these five drivers:

| Mode | Two thick-polyline functions in `VariableWidth.cpp` | `Flow::rounded_rectangle_extrusion_spacing` |
| --- | --- | --- |
| `base` | Original | Original |
| `width` | FMA | Original |
| `both` | FMA | FMA |
| `flow` | Original | FMA |
| `avx` | AVX | AVX |

The AVX control checks whether a different instruction set or inlining
alone changes results without fused arithmetic. Require distinct link
hashes and stable object hashes for each setting. Count scalar single-
precision fused instructions in the two objects, not runtime executions.
Only `fma.sha256` and `fma.json` leave the build. Compare both files
and the staged recipe and script digests across hosts before reviewing
any proposed locks. No variant runs during this experiment. Any future
execution needs a separate CPU capability check and verified identities.

## AMD64 reverse replay

The [five executable pins](fma.sha256), build recipe and object report
come from [first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52932565960/job/163878727433)
and [repeat](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52932573733/job/163878752575)
at `b456df19fdaaf776706fa5c12d4d4244f78d0faf`. The two AMD64 hosts
reproduced all ten object records. The specialized width and spacing
objects had three and one scalar single-precision fused instructions
respectively. Neither the original nor the AVX-only objects had any.
These are static counts, not evidence that the instructions ran.

Run `sh engines/orca-adapter/fma-replay.sh` or dispatch `orca-fma-replay`
on native Linux AMD64. This opt-in experiment requires Linux to advertise
both AVX and FMA on **every** processor inside the uncached execution
stage. No emulation, fallback, caller-selected subset or added CPU
requirement for the ordinary AMD64 reference. Check the complete manifest,
all five executables, object report and generated mesh before launching
even the baseline. Run as the unprivileged reference user, offline, with
the same 60 s / 480 s deadlines and 160 MiB file limit.

Read the ten `fma` records from the [comparison](fma_replay.py). The
unmodified `base` must reproduce both earlier AMD64 failures. `vsBase`
compares the layer projections to that **AMD64** run, not the ARM64
`111` run. `matchesPrediction` tests the following hypothesis from the
independent ARM64 matrix, with clipping off:

| AMD64 probe | Predicted ARM64 mode | Expected original output matches |
| --- | --- | --- |
| `base`, `avx` | `000` | Neither |
| `width` | `100` | Pair only |
| `flow` | `010` | Neither |
| `both` | `110` | Both |

Only `matchesControl` compares length and normalized digest to the
original reviewed exports. A complete run that confirms every prediction
will **still exit nonzero** with seven full-export mismatches. Check each
row rather than treating failure alone as evidence. Even a match does
not replace an independent native reference or qualify the worker.

### Observed reverse results

The [native AMD64 run](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52936395570/job/163891526406)
at `3c7d3d065ce2cd9eac35ae4e6717ef3e5478121d` reproduced **all ten**
predicted byte counts and timestamp-normalized SHA-256s. Only `both`
matched both original exports (448,971 and 149,460,362 bytes). `width`
also matched the pair, but on `nine` it changed 699 command layers
without changing the XY or E projections relative to AMD64 `base`.
`flow` alone changed XY and E on 693 `nine` layers starting at 4, but
did not restore either complete export. The AVX-only driver reproduced
both baseline discrepancies. The strict comparison failed on seven rows.

This establishes sufficiency for these two fixtures on an FMA-capable
AMD64 host. The unmodified AMD64 driver still disagrees. In particular,
this does not justify requiring FMA on client machines, replacing the
reference with `both`, or accepting a tolerance.

To check the full negative result against the [ARM64 matrix](#arm64-contraction-replay):

```sh
mkdir -p target
gh api repos/prism3d-app/prism3d-slicer/actions/jobs/163891526406/logs > target/fma.log
python3 -B -m engines.orca-adapter.fma_results target/fma.log
```

The [offline check](fma_results.py) requires ten ordered records, their
driver and output identities, all first/count projections and the exact
failure list. Its `blocked` result is regression evidence only. The log
cannot establish the host or prove that the execution guards ran.

## Opt-in compact history candidate

The observations below are for **#97**, not this candidate. Keep the
[segmented lock](artifacts.sha256) and default commands unchanged. The
[#95 diagnostic](../../qualification/resources/history/README.md) used
a different worker, initialization and export digest. Its measurements
do not establish a memory bound or a speedup for this SDK worker.

1. On the same native ARM64 build host after the frozen Bun install, run
   `sh engines/orca-adapter/build.sh --compact`. This builds into
   `target/orca-compact` and prints **proposed** SHA-256 records for
   `catalog.json`, `plate.mjs`, `plate.wasm` and `test.worker.js` to
   stdout. It does not execute the worker, install a lock or upload
   anything. Compare independent builds at the same source revision.
2. The [compact lock](compact.sha256) records four matching digests from
   [build one](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52672862174/job/163008080059)
   and [build two](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52672862174/job/163052777248)
   on separate ARM64 runners at `ccc7678fc79f4e36d76982ded2e74d139c7c4f13`.
   The catalog matches #97; the glue, WASM and bundled worker differ.
   Never pipe a build straight into a lock. A missing or incomplete lock, the old
   WASM identity or a different catalog stops verification before build.
   The replay rebuilds and checks all four files before running Chromium,
   then rechecks them and the captured worker, catalog and WASM identities.
3. With the same Playwright image and capacity prerequisites, run
   `sh engines/orca-adapter/verify.sh --compact --capacity > target/orca-compact-report.json`.
   Append the optional APP path before redirection for the additional
   release and native matrix. There is no short compact replay: both
   downloads, the real 60 s interruption, exact-budget recovery, wide
   one-byte refusals and the independent native pair and nine-knurl
   comparison are mandatory. Compare `variant`, `artifacts`, `buildSha256`,
   `capacity.nine.runs` and `peakBytes` with a fresh segmented replay.
   Even exact agreement leaves the result **blocked**.

The [candidate stage](compact.Dockerfile) checks the #97 link, then
[applies](compact.py) the pinned [history patch](../../qualification/resources/history/history.patch)
at its exact source positions. Restore the three omitted diagnostic lines
only to check the #95 processor preimage and postimage. Before rebuilding
all consumers, replace them with a 72-byte `MoveVertex` assertion and a
2,047 MiB linked-heap check. The headless worker retains ordered moves,
both durations and planner calculations, not the per-move preview fields.
Do not use this layout for preview; remove it if those fields are needed.
No diagnostic `postMessage`, fixed writer, timing CRC or native changes.
The lower ceiling applies only to WASM, not the browser or container.
All other limits, warnings and normalized G-code pins stay the same.

## Compact export storage replay

The [matched compact run](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52748607415)
ended its first export at 2,874,642,432 cgroup bytes and sampled
3,173,416,960 during transfer, before Blob creation. The first pass
(149,433,950 bytes) and postprocess file (149,460,362) account for
298,894,312 of 299,156,067 charged scratch bytes. These are logical
writes, **not** attribution of the peak. The pinned
[Emscripten MEMFS](https://github.com/emscripten-core/emscripten/blob/d6c521a7f05449857c76bd99e396895583cf2083/src/lib/libmemfs.js)
expands large files by 12.5%, copying the used prefix into a new array
each time. Neither rename nor unlink explicitly releases backing storage.

The [extent port](extent.ts) switches those two files to private resizable
buffers at 1 MiB. Each can reserve up to the host scratch ceiling in
virtual address space; only the charged end is requested on growth.
The same guard charges cumulative growth before writes (including holes
and `msync`) and truncation, with no refund. After successful native
cleanup, reject still-open stores and resize the retired buffers to zero
before the shared worker copies and hashes the actual WASM result.
`releasedBytes` counts resized bytes, not pages returned to the OS.
No changes to the bounded output writer, SDK, ABI or native controls.

`sh engines/orca-adapter/extent-build.sh` remains build-only. With the
compact build prerequisites it checks all four compact pins before
staging the new worker under `target/orca-extent`. The separate
[extent lock](extent.sha256) records matching digests from
[build A](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52766537041/job/163320255781)
and [build B](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52766538421/job/163320262551)
at `d200c829208e2650c743694641b3a141a61aa5ed`. Only `test.worker.js`
differs. Check the worker pin, not just the identical WASM.

For the comparison, run `orca-compact-capacity` and `orca-extent-capacity`
on fresh ARM64 runners at the **same commit**, or use the full capacity
prerequisites above. The extent replay requires the APP checkout:

```sh
sh engines/orca-adapter/verify.sh --compact --capacity /path/to/prism3d > target/orca-compact-report.json
sh engines/orca-adapter/verify.sh --extent --capacity /path/to/prism3d > target/orca-extent-report.json
```

Require both runs to reproduce the blocked native/release matrix,
warnings, one-byte refusals, 60 s watchdog, exact retry and worker
closure. For wide and nine, `releasedBytes` on both successful extent
downloads must equal the first pass plus final bytes, still charged
against scratch. Compare `capacity.nine.normalized`, byte counts and
`capacity.native` before comparing `peakBytes`, `elapsedMs` and each
phase's sampled high and end readings. Run-to-run variation and a lower
transfer high alone do not establish a speedup or a lower whole-job
peak. No change to the **no-go**.

The [exact section experiment](sections/README.md) starts from this
checked extent worker. `sh engines/orca-adapter/build.sh --sections` is
build-only. It proposes separate identities for a bounded Arachne cache
and private counters. The [locked comparison](sections/README.md#capacity-comparison)
requires `--sections --capacity APP`. Other replays never use the cache.

## Boundary

1. [Build](build.sh) from the pinned [#19 inputs](../../docs/orca-wasm-smoke.md),
   layering the reviewed [geometry changes](../../tools/ci/orca_cli/channel/results.md)
   on that core. [The new link](plate.cmake) excludes `browser.cpp`,
   `smoke.cpp` and embind. The [catalog generator](catalog.py) stages
   28 files from the verified source archive and records ordered
   root-to-leaf input hashes. Its projection checks the selected rows;
   only upstream `PresetBundle::resolve_preset_config` supplies the
   actual inherited settings. The canonical U1 ancestors and model must
   still match [the original pins](../orca/u1.sha256); adding other leaves
   changes the two projected indexes, not the prior profiles.
2. The host selects a complete [target row](targets.json), not a cross
   product of names. [select](selection.ts) projects only the bed and
   numeric process `layer_height` (0.10–0.20 mm) to the SDK. Other keys
   are unsupported. The bed has one allowed value per row. Recipes bind
   catalog, build, native selections, ordered slots, placement, settings,
   overrides and input bytes. `validate` checks the protocol and profile
   selection, **not** upstream printability. No profile path or native
   template comes from a document.
3. [The offline consumer](consumer.ts) calls public `createClient`,
   runs `describe`, `validate` and `slice` with separate request IDs,
   then measures the downloaded Blob with Web Crypto. `matchesResult`
   checks those bytes and the original validated recipe before the caller
   reads any G-code or runs the large-file inspection.
   The [test host](test.worker.ts) supplies a trusted, locally compiled
   module factory to the [shared worker](../../families/slic3r/worker.ts).
   [Artifact locks](artifacts.sha256) are checked before execution.
   A private test-only channel collects the native settings export and
   measurements; it is not an extension to protocol 1. This Emscripten
   host is **not** approved for `serial-v1`, package delivery or app use.
4. [The port](port.ts) accepts at most 16 objects, one solid part each,
   and 4,096 triangles total, counting repeated meshes once per instance.
   Shared mesh handles remain immutable. The SDK keeps the part ID and
   uses the object ID as Orca's STL label. The [binding](binding.hpp)
   applies the default millimetre transform, reverses winding
   on reflections and refuses floating, outside or partial plates instead
   of silently changing placement. It uses Orca's STL repair path, not
   a general project importer. No modifiers, paint, local overrides,
   variable heights, manual rearrangement, physical spool selection or
   arbitrary tool permutations. A request outside this subset fails;
   there is no fallback.
5. [session.patch](session.patch) splits the pinned Muon CLI bridge into
   invocation-owned setup, `Print::process` and `Print::export_gcode`.
   The session retains the model, print, status sink and job directory
   through export. Keep upstream printer, process, plate and conflict
   checks. Apply the [mixed-slot initialization](../../tools/ci/orca_cli/candidate/results.md)
   before defaults. Single-slot uses Orca's automatic T0 path; for the
   pair assign slot 0 to T0 and slot 1 to T1 (`filament_map=1,2`) and
   set each object's one-based extruder. This does not prove safety on
   other tool areas. Forward validation, slicing **and** processor
   warnings; never infer a clean result from a quiet CLI.
6. The [post-processing hook](../../qualification/resources/probe/postprocess.patch)
   checks final blocks through the shared bounded writer **before**
   `fwrite`. Abort the whole result on a refused write, an exception,
   or a failed cleanup check. Guard [MEMFS growth](../../qualification/resources/probe/worker.mjs)
   separately. Remove the local patches when upstream exposes equivalent
   lifecycle, diagnostics and stream boundaries. The default SDK kills
   the disposable worker on cancellation or deadline, not by sending a
   message that waits behind synchronous WASM. Destructors are not relied
   on after hard termination.

The [shared adapter decision](../../docs/adr/0002-distribution-adapters.md)
is unchanged. Preserve the [source and notice inventory](../../docs/orca-license-review.md)
for OrcaSlicer, Muon3D, PrusaSlicer, Slic3r and dependencies. This adds
modified bridge sources, the generated projection and vendor profiles
to the work still requiring corresponding source, notice, relinking,
template rights and license review. No distribution clearance inferred.

## Observed output, not supported printers

Offline Linux ARM64 Chromium 161.0.8219.4. For each case below compare the
complete output twice, replacing **only** the generator timestamp. Raw
hashes varied. Run the shared C++ conformance suite on the same worker
module for each selection and geometry, including zero, half, one-byte
short and exact output limits, revocation, cancellation, cleanup and retry.

| Plate, 0.4 mm nozzle | Layers | G-code bytes | Seconds | Grams |
| --- | ---: | ---: | ---: | ---: |
| U1 box and +30 mm X, each | 15 | 84,070 | 90 | 0.27 |
| U1 channel south | 15 | 140,038 | 143 | 0.86 |
| U1 channel rotated west | 15 | 140,084 | 143 | 0.86 |
| U1 two boxes, Generic PLA and Generic PLA High Speed | 15 | 448,971 | 388 | 1.68 |
| U1 box, layer override 0.10 mm | 28 | 118,106 | 148 | 0.27 |
| A250 box, Snapmaker PLA, High Temp Plate | 14 | 55,304 | 186 | 0.24 |

The four standard U1 cases match the independent Linux release and
same-source native controls for all 790 resolved keys, 740 effective
lines and entire normalized G-code. The [earlier six-layer failure](../../tools/ci/compare_orca_u1_trace/direction.md)
remains a negative control: it required changes to region choice,
crosshatch ordering, project initialization, extrusion width and
intersection rounding, not tolerances. Neither the A250 nor the fine
override has an independent native result here. The pair exercised two
PLA presets, a prime tower and 15 changes, not dissimilar polymers.

**All eight gate rows are blocked.** `GCodeProcessor::update_slice_warnings`
reports `1000C001` on U1: the highest bed temperature (55 °C) reaches
the filament's `temperature_vitrification` (45 °C). The older bridge
forwarded these warnings only for Bambu printers. The CLI receipt and
native validation channels don't report it; the adapter preserves it
with its slot parameters rather than silently passing the comparison.
No warning appeared for A250.

For the seven short cases, [check the SDK event](diagnostics.py) on
both downloads, including the exact message and ordered slot suffixes.
For U1 only, `jobs.<case>.bedTrigger` uses the [same trigger check as
the tower controls](../../tools/ci/orca_cli/tower/results.md#why-1000c001-is-absent-from-the-cli-receipt)
on the **SDK export** and resolved settings: require actual deposition
for every slot, not just a tool selection. Expect `[0]` on single-slot
U1 cases and `[0] [1]` on the pair. A250 has no U1 trigger analysis
(`null`), not a claim about its bed temperature. The bulk jobs check
the warning code separately without loading the full export into Python.

**Preserve the diagnostic; do not infer operating instructions.** The
[processor](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/GCodeProcessor.cpp#L8459-L8489)
checks used filaments and temperature, not whether an enclosure, door or
glass is present. [Plater](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/slic3r/GUI/Plater.cpp#L8573-L8577)
has text for the code, but the pinned [send confirmation loop](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/slic3r/GUI/SelectMachine.cpp#L2870-L2898)
handles timelapse and nozzle hardness, not this bed warning. The generic
[bridge wording](https://github.com/Muon-3D/muon3d-slicer-engine/blob/207d6dd47db10fa61afd51e854b8ffd54043943b/engine/bridge/slice_job.cpp#L108-L113)
is raw test evidence, not validated U1 advice or an observed CLI message.

## Capacity and recovery

The [previous 2,048-triangle worker](https://github.com/prism3d-app/prism3d-slicer/pull/88)
refused nine knurls at both heights before loading WASM. In this rebuild
the host admits up to 147,456 bytes of unique triangle data, and the
adapter separately checks the same budget across all expanded instances
**before** copying to WASM. Check each placed Z against `700 × layer_height`
before native setup. This conservative height envelope isn't a prediction
of actual layer count, support work, or available memory. Both the
0.10 mm job and a Z-scaled version of the 0.20 mm job refuse without
scratch growth. Repeated handles cannot bypass the geometry ceiling.

The same worker uses [segmented moves and incremental printable-area
bounds](../../qualification/resources/export/README.md) without the
diagnostic `postMessage` calls or the fixed test bridge. In a build-local
copy of the [bounded writer](../../families/slic3r/bounded_output.hpp),
[reserve](reserve.patch) on the first admitted block from the measured
first-pass file size plus 10% (at most 1 MiB extra), capped at the host
limit. A missing hint falls back to ordinary growth. This isn't an output
estimate or a quota exemption. Keep the final write check and require the
completed file length to agree. Only the SDK owns the transferable copy.

| Diagnostic limit | Short controls | Expanded downloads |
| --- | ---: | ---: |
| Initial / maximum WASM | 256 / 2,560 MiB | same binary |
| SDK output | 512 KiB | 160 MiB |
| Cumulative MEMFS | 8 MiB | 320 MiB |
| SDK deadline | 60 s | 900 s |

Only the trusted replay host selects limits. The short suite includes
the five-layer, 4,032-triangle **wide** plate with expanded budgets.
Download its 1,345,064 bytes through the SDK. Repeat with the unmodified
short budget, then the output and scratch limits each one byte short,
then require an exact-budget retry. For the short budget require a full
first pass, bounded partial postprocessing in private scratch, no refused
scratch growth and **no returned file**. This distinguishes a writer
refusal from a geometry, timeout or scratch failure.
Separately exercise stale, partially outside and unsupported jobs, and
cancel both single- and two-tool slices during processing. Check the
original input after each request, wait for worker closure and report
the container peak (including Chromium and Playwright).

For the **700-layer** plate, verify the downloaded Blob's length and raw
digest in the page. Use the [existing streaming-size comparison](../../qualification/resources/full/check.mjs)
to normalize only the timestamp before reporting the digest, not a
149 MB string over the debugger. Exercise the real 60 s watchdog between
the two extended runs, then require the exact output and scratch budgets
to succeed. Heap capacity is measured separately for each run: a smaller
reservation on the second run can change that number without changing
any byte of the normalized result.

For each completed 700-layer job, `capacity.nine.runs[].memory` samples
the whole test cgroup every 50 ms and at phase boundaries. `startup`
includes host preparation and module load. The page reports SDK progress
30 (`process`), 85 (`export`) and 100 (`transfer`, including worker and
host output checks). `download` starts before Blob creation and `inspect`
after the page has rehashed the download. `endMs` is cumulative within
the run. Markers are observed asynchronously, not engine timings.

Compare each phase's highest sampled `high.current` with `endCurrent`
and the kernel's `endPeak` (cumulative across **all** jobs). All sizes
are bytes. `high.anon`, `high.file` and `high.shmem` are nearby readings,
not an atomic partition: shared memory is included in file pages. Short
spikes can escape sampling. These numbers include Node and Chromium;
they are neither WASM capacity nor a per-process allocation trace.

`capacity.standard` records the normal diagnostic limits and actual
failures on this build and browser. It must not count an expanded success
as a normal-budget success:

| U1 nine-knurl mesh | Required short-budget outcome |
| --- | --- |
| 1 mm tall, 0.20 mm layers (`wide`) | Output limit during postprocessing |
| 140 mm tall, 0.10 mm (`nine-fine`) | Height limit before scratch growth |
| 140 mm tall, doubled in Z at 0.20 mm (`nine-scaled`) | Same early height refusal |
| 140 mm tall, 0.20 mm (`nine`) | 60 s timeout; measured with `--capacity` or `--sdk-full` |

All four use 4,032 triangles. Geometry admission alone cannot establish
a supported workload. Missing cases are unmeasured, not passes. No
product workload, other browser or execution target inherits these results.

The [native driver](reference.patch) reads the original profile chains,
loads two separate STLs for the pair and one for the knurls, and calls
`Print` directly. Its vector storage and G-code writer are unmodified.
Check the placed mesh hashes, native resolved settings, processor warning
codes and entire normalized exports. This is a source-core comparison,
**not** an official release replay of the pair or the knurls. Do not use
the #90 digest as the reference: #90 used the frozen profile initialization
and arithmetic, not this candidate's #78 controls.

The pair is a second test of [the #93 tower correction](../../tools/ci/orca_cli/tower/results.md),
not the support-material fixture. The original #88 worker and the native
driver disagreed on nine first-layer brim coordinates by 0.001 mm.
The binary64 half-angle computation changes seven native lines; the
[Arm polynomial](../../tools/ci/orca_cli/tower/arm_trig.hpp) changes
the other two in WASM. Both corrected browser downloads match all 15,783
lines of the 448,971-byte native export after timestamp normalization.
Retain the MIT notice and the exact comparison;
the old SDK normalized digest `beeb61d457dc431124aa26a17d74aaad9bfb3c10e597c025ca17c70c3b61e1b8`
is not a passing alternative.

The full native control produces 149,460,362 bytes at 0.20 mm. The
[capacity check](capacity.py) requires its reviewed normalized digest,
not just agreement between runs. Read `capacity.nine.runs` for per-run
elapsed times, raw digests, WASM capacity and logical scratch bytes,
`capacity.deadline` for the normal-budget interruption and
`capacity.oneByteShort` for the two wide-plate final block refusals.
The two native controls and the SDK separately report `1000C001`;
the CLI warning channels still cannot establish processor parity.

Neither the expanded deadline nor the 5 GiB test container is a production
budget. The extended report attaches the failed resource evidence to the
same candidate in the gate. Without it, the gate reports missing evidence.
Do not substitute another worker's results. Keep
[#1602](https://github.com/prism3d-app/prism3d/issues/1602) blocked.
