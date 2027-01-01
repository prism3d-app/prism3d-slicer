# PrusaSlicer 2.9.8 — upstream object inspection

**Blocked for execution and qualification.** The `prusa-stock` check for
[#176](https://github.com/prism3d-app/prism3d-slicer/issues/176) compiles five
unmodified translation units for native Linux and threaded wasm32. It does
not build a complete engine, run a planner, or establish that the browser
can slice. There is no eligible adapter, stock replay or printer output for
[#24](https://github.com/prism3d-app/prism3d-slicer/issues/24).

## Stock build identities on both CPUs

From the repository root with Python 3.11+, curl and native Linux Docker
with BuildKit, run **one** command per fresh host:

```sh
sh engines/prusaslicer/verify.sh --amd64-stock-build  # Linux x86_64
sh engines/prusaslicer/verify.sh --arm64-stock-build  # Linux aarch64
```

The [launcher](verify.sh) checks the host and daemon before downloading
anything. The [build](stock/build.py) uses an empty temporary context,
four public archives, their checksums, the [Dockerfile](stock/Dockerfile)
and the [compile script](stock/compile.sh). No repository source files,
local kernel patches, adapter headers, runtime stubs, profiles or prebuilt
objects are overlaid on upstream. The only networked build step acquires
signed Debian packages. The builder, Debian and compiler targets must
match the requested architecture; emulation is not native evidence.

### Inputs and checks

- Official [2.9.8 source](https://github.com/prusa3d/PrusaSlicer/tree/9d6d12461f0ac466fa3f923a266a6ba818ef464a)
  (`9d6d12461f0ac466fa3f923a266a6ba818ef464a`), LibBGCode, heatshrink
  and NanoSVG must match [inputs.sha256](inputs.sha256) before extraction.
  The legacy Debian packaging entry remains for historical provenance;
  it is neither fetched nor applied.
- [profiles.py](profiles.py) independently verifies the archive and
  `resources/profiles/PrusaResearch.ini`. The check compares the nine
  raw inheritance chains for CORE One L, MK4S and MINI against the
  [recorded input hashes](config/measurements.json), including the explicit
  compatible MK4S child rather than its incompatible default. This audits
  catalog inputs, not resolved settings, template safety or plan parity.
- The recipe pins Debian, the trixie and security `InRelease` hashes and
  the two Emscripten 6.0.10 platform images. If the live trixie index
  rotates, recover the **same** signed index from the 20261228T000000Z
  snapshot; do not silently refresh pins. The build generates the version
  header from upstream `version.inc` and `libslic3r_version.h.in` out of
  tree, and configures dependencies for LibBGCode headers.
- Both compilers mount the same read-only input tree. They compile
  `Print.cpp`, `Fill/FillRectilinear.cpp`, `Feature/FuzzySkin/FuzzySkin.cpp`,
  `GCode/GCodeProcessor.cpp` and `PlaceholderParser.cpp` with C++17, `-O2`,
  `-pthread` and upstream TBB definitions. WASM also uses
  `-fwasm-exceptions`. No scheduling, logging, arithmetic, randomness,
  environment, time, template or output hook substitutions. `ld -r` and
  `wasm-ld -r` combine the objects **without resolving all dependencies**.
  `nm` and `emnm` must find defined text symbols for `Print::process`,
  rectilinear and monotonic fill, fuzzy skin, G-code post-processing and
  placeholder environment handling.

### Receipt

Only checksums leave the no-cache build. Failures stop the check; there
is no weaker fallback. On success stdout contains five ordered SHA-256
records:

| Name | Evidence | Compare |
| --- | --- | --- |
| `source.tgz` | Verified PrusaSlicer archive | Both CPUs against the source pin |
| `resources/profiles/PrusaResearch.ini` | Verified stock catalog | Both CPUs against the catalog pin |
| `toolchain.tsv` | Debian package inventory, not a runtime manifest | Within each CPU |
| `upstream-native.o` | Native relocatable object | Within each CPU |
| `upstream-wasm.o` | Threaded wasm32 relocatable object, not `plan-stock.wasm` | Within and across CPUs |

These are **measurements**, not new approved binary locks. Require two
independent clean builds per CPU at the same commit for repeatability.
Missing runs or mismatches block review. A matching WASM object hash does
not establish linked module identity, browser support or execution parity.
Test the selector, context and receipt logic without Docker using:

```sh
python3 -B -m unittest tools.ci.tests.prusa_stock_build_test
```

## Open blockers

The unmodified serial `Print.cpp` compile fails in Boost.Thread via
`Thread.hpp` without threading support. `-pthread` allows compiling the
objects, not linking a full runtime. The [threading dependency probe](#browser-threading-dependency-probe)
runs upstream thread initialization, but does not link `libslic3r`. Both
relocatable objects still reference `PrintObject::make_perimeters` and
`GCodeGenerator::do_export` without defining them. The separate output
probe compiles the exporter. These are distinct from the
[linked headless WASM replay](#linked-headless-wasm-replay), which tests a
threaded candidate with the upstream CGAL interval mode.

The [separate native CLI replay](#independent-native-cli-replay) remains the
independent reference. A full browser BGCODE slice, structured comparison
of resolved settings and toolpaths, and SDK validation, limits, cancellation
and recovery are still open. Historical results from the modified port do
not establish how this candidate behaves.
See [SLC-0003](../../docs/adr/0003-native-reference.md). No publication,
printer use or enablement. Retain the upstream [AGPL license](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/LICENSE)
and notices; dependency and profile rights and corresponding source still
require review before redistribution.

## Independent native CLI replay

For [#13](https://github.com/prism3d-app/prism3d-slicer/issues/13), build the
upstream command-line executable for Linux directly from the same pinned
release. No Slicer adapter, desktop UI, downstream kernel patch, or prior
output lock is used. The recipe builds against the signed Debian snapshot
and the upstream-pinned CGAL and LibBGCode inputs. Its Z3 CMake file describes
the system library, without changing PrusaSlicer source.

Run from the repository root with Node, Python 3.11+, curl and a local native
Docker/BuildKit daemon:

```sh
python3 -B -m engines.prusaslicer.reference.run
```

`PRUSA_REFERENCE_INPUTS` can point at a directory of already downloaded
`source.tgz`, `heatshrink.zip`, `bgcode.zip`, `nanosvg.zip`, and `cgal.zip`.
Each archive is verified even on the local path. The manual `Engine replay`
option `prusa-native-reference` runs this same command on native AMD64.

The disposable container has no network, no host files and bounded CPU,
memory, scratch, output and time. It runs only the repository's box fixture
and one declared stock 0.4 mm / 0.20 mm / PLA profile tuple. The CLI saves
its own resolved settings; the harness refuses unexpected settings and
external post-processing before passing them back for slicing. Run the
native exporter for both formats and decode BGCODE with the pinned upstream
converter. Report native executable, input and output digests, observed
layers and estimates. No toolpath leaves the test container. This is
independent native evidence to compare against a future browser build,
not the browser candidate, an executor package, or printer approval.

## Browser threading dependency probe

```sh
bun install --frozen-lockfile --ignore-scripts
sh engines/prusaslicer/threaded/run.sh
```

Run on native Linux Docker/BuildKit with the pinned Emscripten images. The
manual `prusa-threaded-probe` engine replay runs the same command on AMD64.
The build verifies each upstream source archive and runs the locally built
probe in network-disabled Chromium without a Prism3D checkout.

- **PrusaSlicer's upstream pin does not build for wasm32.** Unmodified
  oneTBB v2021.5.0 passes x86-specific `-mrtm` and `-mwaitpkg` during the WASM
  build; this reproduces those exact compiler refusals.
- **A newer unmodified upstream oneTBB does run.** v2023.3.0 builds with
  Emscripten 6.0.10 and native WASM exceptions. On a cross-origin-isolated
  fixture, two distinct pthreads rendezvous in oneTBB using upstream's
  documented `PROXY_TO_PTHREAD` mode. Outside that isolation, the harness
  refuses before loading WASM. The probe uses no PrusaSlicer code or serial
  fallback and emits only artifact digests and the test result.
- **Prusa's actual startup is a separate control.** Link upstream `Thread.cpp`,
  `utils.cpp` and the locale helper against the candidate oneTBB plus Prusa's
  own Boost 1.83.0. Start and join the real Boost worker, run Prusa's original
  two-worker pool startup and check its C numeric locale. Keep the original
  logging initializer linked against Boost.Log. The harness links exactly
  two advisory POSIX thread-name calls to `ENOTSUP` because Emscripten has
  no equivalent definitions. Keep the no-wrapper linker refusal as a
  negative control. Neither the scheduler nor the source files are modified.
  Build Boost.Context with the stock `ucontext` option to avoid native
  assembly in Boost.Log's dependency graph; the probe doesn't execute it.
  Boost.Log retains local logging, with syslog and IPC backends disabled.

This is an ephemeral startup and dependency check only, not the full Prusa
link or an SDK slice. Do not restore old scheduler replacements or infer a
production dependency pin, runtime policy, parity finding, or release
approval from this test.

The same harness compiles unmodified `GCode.cpp`, `GCodeProcessor.cpp` and
the upstream thumbnail writer with the pinned output dependencies. It
checks that the `GCodeGenerator::do_export` definition exists in the object, not
that the full exporter links. A separate browser probe links the actual
Prusa `GCodeProcessor` binarizer configuration into pinned LibBGCode,
round-trips a fixture from LibBGCode's own test suite, compares the movement
records, and refuses a short output buffer and corrupt binary checksum.
Outputs stay in bounded private buffers and no plate is sliced.

### CGAL rounding blocker

Upstream PrusaSlicer 2.9.8 requires CGAL for `libslic3r_cgal`. The replay
compiles the same interval-addition test with PrusaSlicer's pinned CGAL
5.6.2 and `-frounding-math` on both targets. The exact sum `1 + 2^-53`
falls halfway between adjacent doubles. The native control encloses it
as `[1, 1.0000000000000002]`. For WASM, Emscripten 6.0.10 warns that the
rounding mode is unsupported, and Chromium returns `[1, 1]`, which
excludes the sum.

A passing replay means it reproduced the known failure, not that the
default geometry path is valid. The separate candidate below tests the
upstream alternative without changing the negative control.

### PrusaSlicer triangulation candidate

CGAL provides [an upstream interval mode for WASM](https://github.com/CGAL/cgal/pull/5510)
that conservatively encloses results using round-to-nearest. The geometry
probe sets `CGAL_ALWAYS_ROUND_TO_NEAREST` only on its WASM target. Native
keeps directed rounding. Both builds require the pinned CGAL, GMP and MPFR,
link the same candidate oneTBB allocator, and compile PrusaSlicer's
unmodified `Triangulation.cpp`. GMP's WASM build uses the target-triplet
helpers from the pinned MPFR archive, with no arithmetic changes.

Both targets must first enclose the halfway sum. They then triangulate a
polygon with a hole and a near-collinear triangle whose exact determinant
is 1. The harness checks triangle counts, orientations and areas and
requires the canonicalized triangles in Chromium to match the native
probe. This is evidence for those calls only. It does not change the
independent native reference or qualify the flag for an SDK build.
Keep the default WASM failure as a control; revisit the target-only option
when it is no longer needed by the upstream CGAL configuration.

## Linked headless WASM replay

```sh
sh tools/ci/replay-engine.sh prusa-headless-wasm
```

This runs the upstream PrusaSlicer CLI in offline Chromium against the
same bundled box and MINI Input Shaper / 0.20 mm / PLA preset selection as
the native reference. The CLI resolves its own settings, then slices one
plate to ASCII G-code in a private browser filesystem. The harness accepts
no caller-supplied plates, profiles, or scripts and emits only identities,
layer count, and estimates. The hosted replay runs on AMD64.

The browser candidate uses the pinned PrusaSlicer 2.9.8 source, the tested
oneTBB candidate, and released Boost 1.87.0: the pinned Boost 1.83.0 QVM
headers do not compile under Emscripten 6.0.10. CGAL and its pinned GMP and
MPFR stay in the build; the upstream interval mode is enabled only on the
WASM CGAL target. The [compatibility patch](threaded/engine/headless-wasm.patch)
keeps desktop dependencies out of the headless link, runs Prusa's encoding
checker on the build host, and adds WASM platform detection and POSIX
config-directory support. It does not change slicing algorithms.

The C and C++ objects use the same WASM exception and `longjmp` ABI.
The link keeps OpenVDB's actual static compression dependencies and uses
the CLI's native WASM runtime flags instead of Z3's standalone JS exception
flags. Revisit these build-only adjustments when the upstream packages
describe those links directly. The native reference is unchanged.

The first AMD64 browser replay produced 15 layers and the same ordered
G-code command digest and time estimates as the native reference. The
raw settings digests include PrusaSlicer's timestamped header; they are
build receipts, not an effective-options comparison. This is one fixture,
not settings or toolpath qualification, and not a packed SDK or UI test.

### First packed SDK fixture

```sh
bun install --frozen-lockfile --ignore-scripts
sh tools/ci/replay-engine.sh prusa-packed-sdk
```

The caller installs the local SDK tarball into a temporary consumer and
requests G-code and BGCODE as two separate selections for the same
MINI box. The stock browser CLI resolves the pinned profiles; the harness
binds the generated settings (without the timestamp line) to the fixture
build identity and allows no overrides. The disposable worker rechecks the
SDK job and accepts only the original mesh and placement. Validation and a
wrong-format recipe do not start a worker. Each format cancels on the
first worker event, then retries with a fresh worker and checks that the
returned bytes match the SDK receipt.

Each format runs in a fresh browser page. Prusa is limited to two slicing
threads. The browser loads only the fixture assets from loopback inside
the network-disabled container so nested pthreads can fetch their scripts.

This smoke verifies ASCII output and recognizes the binary format by its
magic. Use the separate comparison below for independent decoding and
native evidence.
The browser and WASM heap are bounded and output size is checked before
transfer; the stock CLI still writes to MEMFS, so this does not bound
scratch or export during writes. No app or engine package is installed.

### MINI SDK versus independent native CLI

```sh
sh tools/ci/replay-engine.sh prusa-mini-comparison
```

The comparison runs the same packed SDK fixture and the separate native
reference. The native container checks the browser's selection and output
receipts, decodes both binary outputs with upstream LibBGCode (checksum
verification enabled), and compares G-code to G-code and decoded BGCODE
to decoded BGCODE. Raw browser results travel privately to that container
and are discarded. Only digests, settings keys, and the first differing
command or motion (if any) appear in the report.

Saved option names and values are compared, not the timestamped settings
headers. Exact executable commands and ordered motion records are checked
separately, with layer boundaries and positioning or extrusion mode changes.
No numeric tolerance or path reordering is applied. A mismatch produces a
report and a nonzero exit. The result covers this MINI plate only; it does
not establish warning equivalence, resource budgets, other profiles, or
qualification on both CPUs.

## Historical experiments only

The [previous recipes, flags, measurements and attribution at `7e49db8`](https://github.com/prism3d-app/prism3d-slicer/tree/7e49db848a368215da8c3c1420199f265ba12d2c/engines/prusaslicer)
document a **modified** port, including the [fill discrepancy](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/engines/prusaslicer/README.md#observed-results),
[singleton experiment](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/engines/prusaslicer/README.md#singleton-candidate-replay)
and [stock replay](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/engines/prusaslicer/README.md#stock-planner-replay).
Use that revision to investigate those results. The launcher rejects all
old modes, including the default native port. Remaining historical
fixtures, locks, analysis helpers and their unit tests do not feed this
build or qualify as current engine tests.
