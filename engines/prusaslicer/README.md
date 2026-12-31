# PrusaSlicer 2.9.8 — native adapter and serial wasm32 experiments

This is a test port for [#24](https://github.com/prism3d-app/prism3d-slicer/issues/24),
not a qualified package, a desktop launcher, a server executor or an independent
reference. Linux ARM64 runs the print pipeline and exporter. The
[browser experiment](#serial-wasm32) runs `Print::process` on synthetic
plates, plus separate mesh, infill and output codec controls. **No-go:
the [singleton candidate](#singleton-candidate-replay) matches four
synthetic plans, not stock-profile jobs. The browser cannot generate
printer instructions.** Do not offer these
results to a printer. Keep both shells disabled pending [#7](https://github.com/prism3d-app/prism3d-slicer/issues/7)
and [#13](https://github.com/prism3d-app/prism3d-slicer/issues/13).
See [SLC-0001](../../docs/adr/0001-headless-plate-contract.md),
[SLC-0002](../../docs/adr/0002-distribution-adapters.md) and
[SLC-0003](../../docs/adr/0003-native-reference.md).

## Reproduce

From the repository root with Python 3.11+, curl and native Linux ARM64
Docker with BuildKit:

```sh
python3 -B -m unittest tools.ci.tests.prusa_selection_test
sh engines/prusaslicer/verify.sh
```

The fast tests use a synthetic INI and check selection refusals and
serial scheduling without an engine. The second command builds and runs
**real** PrusaSlicer.
Acquisition fetches public source archives and signed Debian packages.
Never run an upstream installer. Source builds run offline with at most
two compiler jobs. The test image contains the linked harness, runtime
libraries, a toolchain inventory and one profile INI. It runs unprivileged
without network, host mounts, capabilities or writable root, with one CPU,
1 GiB RAM, 32 MiB disposable `/tmp`, 32 PIDs and a 360 s harness timeout.
Check [candidate pins](candidate.sha256) before execution; `build.sha256`
also covers the staged libraries and profile. Reject drift, don't regenerate
the pins without a new build review.
In native-only mode just hashes, estimates and test diagnostics leave the container. The
temporary tag is removed, not the shared BuildKit cache.

## Native effective configuration (build only)

```sh
sh engines/prusaslicer/verify.sh --config-build
```

`prusa-config-build` checks the [native candidate](candidate.sha256)
and its runtime manifest, then links a separate `config-reference`
against the same `libslic3r`. Only `proposed.sha256` leaves the build.
Compare its executable digest across two fresh ARM64 runners on the
same repository commit before proposing a separate lock. No execution
mode, configuration output, lock update or WASM build in this command.

Keep the identities separate: the [upstream revision and source archives](#inputs-and-review)
identify PrusaSlicer and its inputs; the repository commit identifies the
adapter and patches. `prusa-check`, `build.sha256` and `toolchain.tsv`
identify the native control and build environment. The official INI
has its own digest. Neither the raw inheritance-chain hashes nor the
observer executable digest identify the effective configurations.

The [observer](config/observer.cpp) takes no user inputs. It requires the
incompatible MK4S default to fail both selection and native configuration.
For each [stock row](selection.hpp), in order, it calls the existing
[`configure()`](binding.hpp) for G-code then BGCODE. This checks exact
system selections, no substitutions, compatibility, one extruder,
`full_config_secure()`, normalization, identity, no postprocessors and
validation. Check the resolved `binary_gcode` flag against each request.
Stock template strings are data only: no slicing, template expansion,
external scripts or export.

For the locked replay, the private [record](config/record.hpp)
is bounded to 1 MiB **total** before writing `/tmp/stock.configs`. It
starts with the string `prusa-config-v1` and row count. Each row records
the model, printer, print and filament strings, binary flag and key count.
Each sorted key carries the pinned native `ConfigOptionType`, nullable
flag, and either one scalar or a count and ordered vector elements.
Each value starts with a nil flag; nil has no payload. Words are little-endian
32-bit counts, tags, flags or integer/enum bits. Strings have a byte count
and unmodified bytes. Reals and point coordinates are exact little-endian
binary64; float-or-percent values append their percentage flag. Empty
vectors, empty strings, nil and zero remain distinct. This is a comparison
format, not a browser input.

## Native configuration replay

```sh
sh engines/prusaslicer/verify.sh --config
```

The [observer lock](config/config-reference.sha256) matches both ARM64 builds
at `9904e50280400508eeaf2497d04c67e6e574738a`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52825064231/job/163520233418),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52825084516/job/163520298951)):
20,232,336 bytes each. `prusa-config` rebuilds the same observer but never
trusts the generated proposal. Each of two fresh offline native containers
[checks](config/run.sh) the pinned control, toolchain, runtime manifest,
libraries, catalog and observer **before** running it. Use the native limits
above, a separate 60 s observer timeout per run and a fresh tmpfs. Both
processes must pass the MK4S refusal. Neither runs `prusa-check` or exports
printer instructions.

The [comparison](config/replay.py) requires byte equality of both entire
streams, then checks all six typed records in order, including embedded
preset IDs, single 0.4 mm nozzle, empty postprocessors and requested format.
`bytes` and `settingsSha256` cover one row from its key count through its
last value, excluding the request header. These are diagnostic identities,
not approved recipe pins. Compare every option's original encoded bytes
between formats; report the count and first 16 changed key names per model.
Any change beyond `binary_gcode`, including added or missing keys, fails.

The launcher disables Docker logging for these containers and redirects
the binary streams to a private temporary directory removed on exit.
Observer diagnostics are suppressed because they can contain preset data.
Do not publish the records, print template contents or infer export parity.

## Stock snapshot diagnostic

```sh
sh engines/prusaslicer/verify.sh --snapshot
```

The [#164 ARM64 replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52828630441/job/163532373445)
at `a98e91373fb18dcbe1d14a1b25c62d717c7610d6` produced identical streams
and refused the incompatible MK4S default in both containers. Each row
had 374 typed keys. Only `binary_gcode` changed within each pair.

| Model | G-code settings bytes | BGCODE settings bytes |
| --- | ---: | ---: |
| COREONEL | 22,998 | 22,998 |
| MK4S | 21,972 | 21,972 |
| MINIIS | 19,882 | 19,882 |

`prusa-snapshot` repeats all `prusa-config` checks using the same locked
native executable. The [build-side diagnostic](config/snapshot.py)
verifies the distribution, source archive and input lock, native control,
runtime, toolchain, observer and catalog against the [reference measurements](config/measurements.json).
It recomputes all nine ordered inheritance-chain digests from the verified
catalog, checks the exact preset names and requires the measured length
and SHA-256 of each of the six settings payloads. Never regenerate the
reference from the candidate run.

The six payloads alone total 129,704 bytes. The private comparison stream
is **not** a browser input. Instead, generate and select one in-memory
snapshot at a time, capped at 32 KiB including metadata. Each starts with
`prusa-stock-v1` and a NUL, a little-endian 32-bit metadata length and
compact sorted-key JSON, then the exact typed settings from the key count
through the last value. No observer header or other selections. The
selector reconstructs the expected metadata from the exact stock request
and independent pins, including the 400 µm nozzle and explicit empty
overrides. It checks the payload digest, structure and embedded identity,
then compares the selected bytes with native.

`snapshotSha256` covers the entire diagnostic snapshot, not just its
settings. `prusa-snapshot` also checks each complete envelope against
the [#165 pins](config/snapshots.json) before inventorying its effective
manufacturer templates. It publishes the inventory only after all six
selections pass. Expect 36 `stock template` lines, six per model/format:

- `start_gcode`, `end_gcode`, `before_layer_gcode` and `layer_gcode`
  are non-null strings (`slot=scalar`).
- `start_filament_gcode` and `end_filament_gcode` are string vectors
  with exactly one non-null element (`slot=0`) for these stock requests.

Each line identifies the selection, key and slot and reports `bytes` and
`sha256` of the exact typed string bytes, including zero-length strings.
No framing words, decoding, newline normalization or INI text enter the
hash. At `c89ae44b`, independent ARM64 [run A](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52877477835/job/163697765434)
and [run B](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52877492782/job/163697815363)
matched all 36 rows, with 14 distinct nonempty values. Each model's
six fields were identical across G-code and BGCODE. The [inventory
lock](config/snapshot.py) covers all 36 ASCII lines in order, including
one LF after each. Do not regenerate it from a candidate.

The snapshot and browser comparison paths check this independent lock
and all six envelope pins before reporting the inventory or writing any
private frames. The latter stages at most six 32 KiB envelopes alongside
the existing native settings and never emits template rows. The worker
still receives one selected envelope. No template evaluation, new
permission, snapshot files or printer instructions.

The [#165 ARM64 replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52832531498/job/163545603804)
at `25111e12c17af4da0a8cd30aae7829dbfda7778b` verified all nine source
chains and six settings payloads, including both MK4S refusals. The
complete G-code/BGCODE envelopes measured 24,590/24,591 bytes for
COREONEL, 23,552/23,553 for MK4S and 21,472/21,473 for MINIIS.

## Configuration WASM (build only)

```sh
sh engines/prusaslicer/verify.sh --config-wasm-build
```

`prusa-config-wasm-build` verifies the [compiler control](wasm/plan-compiler.sha256)
before reusing its pinned Emscripten 6.0.10 objects. Remove the planner
entry and link the [configuration entry](config/module.cpp) against an
archive of dependencies using the same [offline link flags](wasm/link-plan.sh).
Require zero imports and the control's export names and kinds. The build
inspects module metadata without instantiation and exports only a proposed
`config.wasm` checksum. Compare two fresh ARM64 builds at the same commit
before considering a separate reviewed lock.

For the locked replay, the worker must **independently verify** the
module, the requested snapshot's complete provenance and digest, and its
settings length and digest before copying the typed payload alone. Never
derive the expected pins or selection from the input. The module is not
a verifier of untrusted snapshots or an arbitrary configuration loader.
Use one selection per disposable offline worker, with the existing five
second deadline, 120 s harness guard, 16 MiB fixed memory and 1 MiB stack.

The private `exercise(selection, size, limit)` takes a zero-based index
in stock order (G-code then BGCODE per printer). Both input and output
are limited to 32 KiB. The [reader](config/reader.hpp) requires 374
strictly ordered keys, Prusa-defined types and nullability, explicit nil
flags, finite numbers and complete framing. It fills a fresh
`DynamicPrintConfig`, not a string map. Clear the input before checking
FFF, exact preset IDs, one 0.4 mm nozzle, output mode and no postprocessors.
Run Prusa's `normalize_fdm()` and `validate()`, then enumerate the resulting
configuration with the [same typed writers](config/options.hpp) as native.
Compare **all returned bytes** with native in the subsequent replay.
Refusals (`-1`) and output limit failures (`-2`) expose no result.
No planning, template evaluation, printer instructions or shared ABI change.

## Configuration WASM replay

```sh
sh engines/prusaslicer/verify.sh --config-wasm
```

The [module lock](config/config.sha256) matches both builds at
`a468ce7443c22d06a3014c4c342f6b471a1a8213`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52836693754/job/163559706561),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52836711500/job/163559765533)):
1,363,224 bytes. The [six complete envelope pins](config/snapshots.json)
come from the #165 replay, not the current generator or the module build.

`prusa-config-wasm` requires the two native runs and all `prusa-snapshot`
checks. Only after they pass does the launcher send the private framed
transfer to the isolated browser container on stdin. Each pair contains a
snapshot and the corresponding original native settings. The Node harness
retains the latter for comparison; only the envelope enters the worker.
No host mounts, raw logs or CI artifacts. The temporary directory, including
the transfer, is removed on exit.

The [offline harness](config/browser.mjs) serves only the test page,
worker, verifier, two reference files and locked module. Three negative
workers must reject snapshot damage, a format swap and a bad module pin.
Each of six new workers [reconstructs the expected metadata](config/verify.mjs)
from the requested ordinal and the #164 measurements, not from the supplied
envelope. Check its exact bytes, the #165 envelope digest, typed payload
length and digest, module digest and zero imports before use.

In each verified instance, apply the payload once, require refusal with
the opposite format ordinal, then require zero and one-byte-short limits
to fail without stale output. Retry at the exact native length. Require
both successful results to agree and compare every byte against the
separate native control. Check fixed memory and termination of all nine
workers. This is a configuration check, not a profile-aware plan or export.

The [#169 ARM64 replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52841357228/job/163575589214)
at `42499c324cbdd743bbfa7c99758a082e90154e68` matched all 374 typed
settings byte for byte in all six selections. Both MK4S refusals, all
envelope and payload checks, output limits and same-instance recovery
passed. All nine workers closed.

The [#24 decision](https://github.com/prism3d-app/prism3d-slicer/issues/24#issuecomment-8232332364)
is to resolve and validate these three stock selections with pinned native
PrusaSlicer at build time. The browser will select, verify and apply
immutable typed settings, not parse the INI or resolve inheritance. Compare
the complete applied configuration to the native observer in both output
modes. The native replay does not create or approve browser snapshots.

Follow [recipe identity](../../docs/recipe-identity.md): bind each snapshot
to the distribution and upstream revision, the verified build and source
inputs, catalog version and digest, exact preset IDs and each complete
ordered inheritance-chain digest. Retain the target, nozzle, output mode,
effective settings bytes and digest, and explicit empty overrides. Reject
unknown, mixed, incompatible, substituted or mismatched selections without
fallback. Regenerate and verify new selections rather than rewriting old
recipes. This does not change the protocol or authorize template execution.

## Stock planners (build only)

```sh
sh engines/prusaslicer/verify.sh --stock-plan-build
```

`prusa-stock-plan-build` proposes `stock-reference` and `plan-stock.wasm`.
It checks the native control, runtime and configuration observer, plus
the compiler, singleton and configuration WASM locks. Require zero imports
and the same export names and kinds. Neither candidate is executed.
Compare both final SHA-256 lines from two fresh ARM64 builds at one commit
before proposing a separate pair of locks.

The [fixture](stock/fixture.hpp) is one 10 × 8 × 3 mm box at Y=27, Z=0.
Codes 0–5 select the six stock rows in configuration replay order at X=33.
Codes 6–11 repeat those selections at X=175. X=175–185 crosses the MINI
bed's 180 mm edge but fits the 250 mm MK4S and 300 mm CORE One L beds.
Use actual configured bed bounds; no profile-specific coordinate fixups.

- [Native](stock/reference.cpp) calls `configure()` on each supported
  system selection, translates the indexed solid and checks `fits()`.
  Require exactly the two MINI edge refusals. Process each accepted
  `Print` and write its bounded `/tmp/stock-<code>.plan` privately.
- [WASM](stock/wasm.hpp) links the unchanged singleton planner objects
  with a separate entry. As in `prusa-config-wasm`, the caller
  must independently verify module, requested envelope and payload before
  copying the typed settings. The entry rechecks the normalized readback
  byte for byte, generates the local box and applies the family placement.
  `Print::apply` receives the selected configuration, not the synthetic
  planner defaults. Only a bed-boundary refusal returns `-3`; ordinary
  refusal (`-1`) and output overflow (`-2`) cannot stand in for it.

## Stock build identities on both CPUs

For [#176](https://github.com/prism3d-app/prism3d-slicer/issues/176), run
**one** command per fresh native Linux runner with Docker and BuildKit:

```sh
sh engines/prusaslicer/verify.sh --amd64-stock-build  # Linux x86_64 only
sh engines/prusaslicer/verify.sh --arm64-stock-build  # Linux aarch64 only
```

Each command checks the host and Docker daemon before fetching inputs.
The build checks the builder, Debian architecture and native compiler
target. The Emscripten 6.0.10 [platform manifests](wasm/Dockerfile) come
from index `sha256:e077d54e2b8970575ebc4f185ac1de0b95c05f2b266134d4ba27449af7aebf65`.
Both target wasm32 with the stock `-O2` compile and `-O0` link.

The [build-only targets](stock/Dockerfile) run sequentially without
layer reuse. Only checksum files leave BuildKit. On success, stdout
contains nine `sha256sum` records in order:

1. `prusa-check`, `build.sha256` (runtime manifest), `toolchain.tsv`,
   `config-reference`, `stock-reference`. Each host must match its own
   native locks. The AMD64 controls are [separate](stock/amd64).
2. `plan-compiler.wasm`, `config.wasm`, `plan-singleton.wasm`,
   `plan-stock.wasm`. Both CPUs must match all four existing locks.
   A prerequisite mismatch blocks downstream links. Inspect measured
   hashes on stderr; never substitute a CPU-specific WASM lock.

Require two independent clean runs **per CPU at the same commit**.
Compare all nine lines within each pair, then the four WASM records
across pairs. Missing or translated runs and mismatches block review.
These commands neither update pins nor run a candidate, evaluate a
template or export printer files. This is not evidence of plan parity
or qualification.

Test the selectors without Docker using
`python3 -B -m unittest tools.ci.tests.prusa_stock_build_test`.

## Stock planner replay

```sh
sh engines/prusaslicer/verify.sh --stock-plan
```

This command uses the local native Linux AMD64 or ARM64 platform. The
`prusa-stock-plan` dispatch runs both independently without emulation.
The AMD64 locks reproduce all five native identities from two independent
[first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52868577206/job/163667960021)
and [repeat](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52868577206/job/163667959886)
builds at `686d48bdb4a5299325094d5f9144f13c7aaceaf3`, also seen in
[PR CI](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52865487840/job/163657620891).
Each native resolver must reproduce the six settings originally measured
on ARM64 in #164. The snapshot header identifies that original producer,
not the current comparison host. Both CPUs use the same envelope and
WASM pins; only the native binary, toolchain and runtime locks vary.

After byte comparison with the host's own native plans, the browser
harness checks the ten output digests against the [#173 control](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52852722042/job/163614149445).
Hash the lowercase SHA-256 values for codes 0–9 in order, each followed
by LF. A shared regression in native and WASM must not pass even if their
results still agree. No template evaluation or printer-file export.

The [native](stock/stock-reference.sha256) and [WASM](stock/plan-stock.sha256)
locks match the two ARM64 builds at `36036424e5158b2e55b73c21280efb251dcf3af8`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52846287683/job/163592371943),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52846304824/job/163592417493)):
46,822,320 and 5,969,618 bytes respectively. Neither generated proposal
can substitute for a lock.

`prusa-stock-plan` retains both independent configuration observations
and all snapshot checks. A third isolated native container [rechecks the
runtime and planner](stock/run.sh) and has 60 s to produce exactly plans
0–9. Only complete success permits the private transfer to Chromium.
The browser repeats the nine configuration workers first. One negative
worker rejects the configuration module pin for the planner, then twelve
fresh workers each verify the selected envelope and planner before use.
Require all 22 workers to close. The synthetic `prusa-singleton` suite
remains separate; this command never invokes printer-file export.

The [comparison](stock/compare.mjs) validates the native 15-layer records
and placement, then requires byte equality of all ten plans (Z, perimeter
and fill volumes and ordered paths). Each successful worker also checks
opposite-format refusal, zero and one-byte-short output limits, then
recovers at the exact length in the same instance. Only `-3` with no
output passes for codes 10 and 11. Drift reports the first changed byte
and affected layer/collection where decodable; no tolerance or new pins.
Keep the 32 KiB input, 128 KiB plan, 16 MiB fixed memory, five-second
worker and 120-second browser limits. No templates, export or qualification.

The [#173 offline ARM64 run](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52852722042/job/163614149445)
at `a165cc4950d288b77b1be17aa58c53b4618a89be` passed the six configuration
controls, both MINI edge refusals and ten byte-exact 15-layer records.
Each accepted COREONEL and MK4S plan was 6,956 bytes; MINIIS at X=33
was 7,428 bytes. All 22 workers closed. These measurements cover the
recorded perimeter and fill paths, not a printer file.

## Export dependencies (link only)

```sh
sh engines/prusaslicer/verify.sh --export-link
```

`prusa-export-link` checks the reviewed stock planner and its prerequisites,
then [measures](wasm/export_link.py) the missing symbols when the linker
must retain Prusa's `Print::export_gcode`. This is a static dependency
check, **not** a new module build proposal or permission to run an exporter.
It uses the existing standalone, filesystem-free link command and resource
flags. No new stubs, permissive undefined-symbol flags or host callbacks.

1. Keep the planner objects. Require the actual `Print.o` definition as
   an extra link root and confirm `GCodeGenerator::do_export` is missing.
2. Restore the already compiled `GCode.o` that the planning link omitted.
   The generator must resolve and expose reader, writer and bounded-output
   dependencies.
3. Add the pinned `GCode/GCodeWriter.cpp` and `GCodeReader.cpp` objects.
   Require both sets of method references to resolve, **not** the native
   `prism3d_output` hook. Report newly introduced references separately.
4. Require the exact #174 control report before compiling 15 additional
   unmodified upstream units with the same `em++ @flags` and precompiled
   header. Append their objects to the complete third link, including the
   same `Print::export_gcode` root. Do not rebuild a smaller substitute.
5. Require the exact #177 motion report before compiling the upstream
   seam placement units. Use the same flags and append their objects to
   the full fourth link, retaining its root and all prior dependencies.
6. Require the exact #185 seam report, then append only upstream
   `GCode/FindReplace.cpp` using the same compilation and strict link flags.

Two ARM64 runs at `ed78a0630b7aaff55b7ed061dc93d3449496aa86`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52859176832/job/163636036671),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52859190811/job/163636082547))
matched across all 214 original report lines, including four object hashes
and five inventory hashes. The root lacked four symbols. Restoring the
generator exposed 104; the reader and writer resolved 37 and introduced
none, leaving 67. The hash of the original report checks the whole baseline,
not just these counts.

The fourth link adds arc fitting, smooth paths and scarf seams; extrusion
order, print extents and object labels; jump-point search, travel,
perimeter avoidance and retraction; wiping and wipe-tower integration;
spiral vase, cooling and pressure equalization. They cover 50 distinct
baseline method labels before overloads. Require at least 50 exact symbol
resolutions and a net reduction. Match the removed names against actual
external definitions in the added objects using `llvm-nm`; never count a
discarded reference as resolved. Keep the bounded output hook unresolved.

Both #177 ARM64 jobs at `d51532ae3dcf3f123f891f6804e10d2092ff57d0`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52862596858/job/163647653323),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52862611062/job/163647703250))
reproduced the same 298-line report. The motion units resolved 52 of 67
symbols and introduced none. The remaining 15 included three
`Slic3r::Seams::Placer` methods: `get_params`, `init` and `place_seam`.

The fifth link adds nine seam units (placer, choice, perimeters, shells,
geometry, aligned, rear, random and painting) plus model visibility,
triangle sampling, short-edge collapse and normal generation. `SeamScarf`
is already in the motion group. Require all three exact signatures to be
defined by the new objects and removed from the unresolved set, with no
other changes. A count of 12 alone cannot pass. This is not a test of
seam position, runtime memory or printer output. Storage, clock and
template policy remain separate.

Both #185 ARM64 jobs at `218e11669838a2488eba4cf764ba5b7390433bc8`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52869698666/job/163671762442),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52869711643/job/163671802618))
matched all 330 report lines. The fifth link resolved the three placer
methods and introduced nothing, leaving 12 unresolved symbols.

The sixth link uses the Boost headers already in the pinned cross build.
Require the added object to define the exact `GCodeFindReplace` constructor
and `process_layer` signatures referenced by the verified fifth link.
The remaining ten symbols must be unchanged; a new library dependency or
an unrelated removal fails the check. This is a static link only. It does
not supply substitution rules, evaluate regular expressions or authorize
G-code rewriting, templates or exporter execution.

Every probe must fail with unresolved symbols and leave no module.
Other linker failures and unexpected success require review. Compare
the `FindReplace.o` hash and the resolved, introduced and remaining
find/replace inventories across two fresh ARM64 jobs at one commit.
Each inventory hashes the sorted unique mangled
names, one per line including a final newline. Display labels omit
arguments and collapse overloads; they are not the hash input. Only a
text report of at most 128 KiB leaves the build. A missing-symbol list
does not reveal every runtime requirement of already linked functions.

### Before any browser export

The shortest upstream path is to keep the processed `Print` and enter
[`Print::export_gcode`](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Print.cpp#L1007-L1031),
not synthesize moves from the comparison records. This still needs:

- **Input identity.** Keep source, build, catalog, nine inheritance-chain
  hashes, six complete envelopes, 374-key payloads and empty overrides
  independently verified. Bound one envelope and its typed settings to
  32 KiB. The fixed box, two placements and format are separate checks.
  Review the [stock snapshot inventory](#stock-snapshot-diagnostic) of
  effective start/end, filament start/end, before-layer and layer strings,
  including empty fields. Do not log their text, trust just a profile name,
  or use the raw INI representation as an effective template pin.
- **Policy decision.** [The generator](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/GCode.cpp#L958-L1140)
  consults `SLIC3R_PREPARED_BY_INFO`, generates timestamps and seeds the
  template RNG from a clock. Decide separately whether the reviewed stock
  expressions may run at all, with what deterministic time, RNG, name,
  expansion and work limits. No user expressions, external postprocessors,
  environment access or host paths. Existing planner initialization is not
  authorization to expand templates.
- **Bounded output.** [Upstream writes temporary ASCII](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/GCode.cpp#L608-L702),
  processes it for metadata and time estimates, then [rewrites it](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/GCode/GCodeProcessor.cpp#L3848-L3860)
  and rereads binary output. Replace path operations with private bounded
  in-memory storage and seekable reread. Enforce scratch and final limits
  during writes, fail on flush/close errors, discard partial results and
  test cancellation and exact recovery under the unchanged worker limits.
  Native output sizes and codec round trips do not establish that this fits.

## Serial wasm32

From the repository root, with the same prerequisites and Bun 1.4.4:

```sh
bun install --frozen-lockfile --ignore-scripts
sh engines/prusaslicer/verify.sh --wasm
```

This includes the complete native run above. The [additional stages](wasm/Dockerfile)
reuse its source and generated headers. Only the test fixtures generated by the
verified native executables cross into the separate Chromium container, via a
temporary local tar stream, never a host mount. No user inputs, external URLs
at execution time, published artifacts or package scripts. The harness supplies
the worker and module by exact offline routes. It runs with one CPU, 1 GiB RAM,
128 PIDs, a read-only root, 512 MiB temporary storage and a 120 s timeout.

The frozen #19 ARM64 Emscripten 6.0.10 toolchain targets wasm32 with native
WASM exceptions, 16 MiB fixed linear memory including a 1 MiB stack, and
no filesystem. The cross build uses Prusa's `deps/+ZLIB` 1.3.1 source
and hash, the existing LibBGCode and heatshrink pins and Debian headers
from the signed native toolchain. Check the [comparator](wasm/reference.sha256),
[small probe](wasm/module.sha256) and [planner](wasm/plan.sha256) pins before
use. The [worker](wasm/worker.mjs) loads only one module per invocation. It
also checks SHA-256 and requires **zero imports** before instantiation.
Standard-stream callbacks pulled in by musl would otherwise request
`fd_write`, `fd_seek` and `fd_close`; locale selection also pulls in
`getenv`. [Link-time traps](wasm/deny.cpp) replace those calls rather
than granting descriptors or environment access. A trap, malformed
reply or 5 s deadline fails the test; discard the worker after every call.
This is a private harness, not the protocol worker, a signature check,
an approved import policy or a measured production budget.

### What crosses the browser boundary

- **Geometry.** The [native comparator](wasm/reference.cpp) calls upstream
  `slice_mesh_ex` on indexed meshes with placement supplied to Prusa. It
  emits the original local triangles too. In Chromium the [binding](wasm/mesh.hpp)
  takes only those triangles (at most 1,024), uses the default shared
  lifecycle and placement, merges vertices and checks for degenerate faces,
  open edges and nonpositive volume. It runs the actual Prusa triangle-plane
  intersections, loop chaining, Clipper closing and polygon construction.
  Both paths use regular slicing, 0.049 mm closing radius, zero simplification,
  no XY compensation and 15 planes at 0.1, 0.3, …, 2.9 mm. These settings
  are fixed for the experiment, not a WASM preset resolver. The
  [serial headers](wasm/serial.hpp) and build substitute standard allocation
  and locking and disable Boost.Log.
- **Infill.** In a separate invocation the [path binding](wasm/infill.hpp)
  re-slices the triangles, treats every region as `stInternal` and calls
  upstream `FillRectilinear::fill_surface` at 50% density, 0.3 mm spacing,
  zero overlap, initial angle zero, alternating by layer. Use each surface's
  own center, not a profile-derived object bounding box. No perimeters,
  top/bottom classification or extrusion amounts. The worker gets no native
  contours or paths. Its bounded output is 15 path counts, each followed
  by that layer's polylines (point count, then XY pairs, little-endian
  32-bit words in Prusa's internal units). Compare every byte against a
  separate native loop and writer. Check path counts, placement and
  alternating first segments separately. Refuse the whole job if even
  one region produces no paths, including a second 0.1 mm wide island.
- **Plate planning.** The [planner](wasm/plan.hpp) receives only the
  local triangles, not sections, paths or G-code. Use one closed solid
  mesh (possibly with multiple islands), one model instance, one region,
  Z from 0 to 3 mm and the default 200 × 200 mm bed. Start with upstream
  `DynamicPrintConfig::full_print_config()` (0.4 mm nozzle, Arachne,
  20% stars, monotonic top and bottom), setting first and subsequent layer
  heights to 0.2 mm. No printer catalog or user settings. Normalize and
  validate, then run `Print::apply`, `validate` and `process`. Require
  all nine object steps, support alerts, tool ordering and skirt/brim
  complete. Compare 15 layers of actual planned perimeters and fills
  against the native comparator, which places the indexed mesh via its
  instance offset and sets the heights using typed options. These are
  **pre-export** paths, not the eventual nozzle moves.
- **Output.** For each target, decode the native exporter's BGCODE with
  checksums. Separately encode its native ASCII using upstream LibBGCode
  `from_ascii_to_binary` with Prusa's actual `GCodeProcessor::get_binarizer_config()`,
  then decode the **browser-produced** bytes. Compare all three results
  byte for byte against the corresponding native codec calls on the same
  inputs, without stripping timestamps. Converted ASCII retains
  `binary_gcode = 0`; it must not substitute for a direct binary export.
  Check the executable lines (trim comments and whitespace), preset IDs,
  normal-mode estimate and grams against the original text as well.
  This is cross-target codec agreement, not an independent decoder.
- **Limits.** [Memory streams](wasm/codec.hpp) use Emscripten musl's
  `fmemopen` and unbuffered `fopencookie`, not the Linux output mirror.
  Apply the shared bounded writer during writes, including finalization;
  allow position queries, not backpatches. Cap input, output and LibBGCode
  block data at 128 KiB each. The [suite](wasm/browser.mjs) checks zero,
  one byte short and exact limits, bad digest, invalid geometry, wrong
  format, checksum corruption, truncation and recovery. It runs the common
  conformance suite in WASM for each contour, infill and plan control. No
  arbitrary file support.

### Serial scheduling

The `process` stage links the unchanged upstream `Print::process` body
from `schedule`, including both object passes, support checks, wipe tower,
skirt/brim and collision checks. Compile the planner at `-O0`, reusing
the small probe's `-O2` geometry objects. Both use the same serial headers:

- Replace `Thread.hpp` only in the cross build. There is no Boost.Thread
  pool to name or observe. [Initialize](wasm/scheduler.hpp) the worker's
  C locale and check the decimal separator both at process entry and
  before ordered filters. Use the bundled libigl and AGG headers, the
  sequential arrangement interface and Boost.Asio's thread-disabled mode
  for the transitive thumbnail includes.
- Run unpartitioned ranges once, partition explicit `simple_partitioner`
  ranges into grain-sized chunks and run task group submissions immediately.
  [Ordered filters](wasm/pipeline.hpp) run one token through all stages
  before fetching the next. Only `flow_control::stop()` suppresses the
  source's terminal value; empty flush tokens are ordinary work. The
  [unit test](wasm/serial_test.cpp) covers uneven ranges, grouped work,
  delayed output, exceptions and retry. The browser uses the same
  partitioner for regions and the same filters for layers, not the G-code
  filters themselves. Run Lightning's [rectangular search](wasm/grid.hpp)
  as one nonempty range. These are not general TBB or thread emulations.
- The small probe alone defers `FillBase.cpp`'s global cache warmup.
  The planner links every fill pattern and runs the original initializer.
  Remove the serial headers when upstream supports serial execution.

### Planner dependencies and refusals

- Build bundled admesh, GLU tessellation and the filament mixer. Fix the
  misplaced `template` keyword on Boost.QVM's runtime index overload.
  Use Debian's CGAL headers with `CGAL_DISABLE_GMP` and
  `CGAL_ALWAYS_ROUND_TO_NEAREST` (outward interval bounds via `nextafter`,
  no FPU mode switches). Keep the Voronoi planarity predicates. Build
  reentrant Qhull and its C++ wrapper from [8.0.2](https://github.com/qhull/qhull/tree/v8.0.2),
  pinned in the [recipe](wasm/Dockerfile) to match the Debian headers.
  Include Qhull's `COPYING.txt`, GLU and CGAL terms in any licensing review.
- [Offline bindings](wasm/offline.cpp) return the C unavailable indicators
  for CPU and wall time (Qhull diagnostics and run ID, not geometry).
  Trap WASI clock, input, exit and descriptor duplication rather than
  adding imports. Initialize placeholder time to the UTC epoch and omit
  environment variables. Use standard C++ paths for filename operations,
  not a virtual filesystem. Extract the upstream thumbnail validator,
  translation callback, UTF-8 and duration helpers from pinned units;
  no image compression or desktop utilities.
- `complete_objects` is forbidden. The call to the Z3-backed sequential
  checker throws if reached; it never claims there is no collision. The
  ordinary conflict checker runs. Fuzzy skin's random source also throws.
  Keep these features unsupported until the solver, geometry resources
  and randomness policy are available. `GCode.cpp` and `ArrangeHelper.cpp`
  remain compile checks only. `GCodeProcessor` supplies wipe tower tags.

### Observed results

Chromium 161.0.8219.4, 447,572-byte small probe. The three complete layer
streams matched native exactly, including point order and hole winding:

| Mesh | Triangles | Bytes | Layer stream SHA-256 |
| --- | ---: | ---: | --- |
| 10 × 8 × 3 mm box | 12 | 660 | `ce9094fd3034a961146e058eaf14200cb90609c28f1244fd9cf88e7ac7fffb32` |
| Triangular prism | 8 | 660 | `35d90402e7dfb809fba214fb2f35e1f64633a561c1b879907e03746190c14bf9` |
| Box with enclosed 4 × 4 × 2 mm cavity | 24 | 1,020 | `51e1a5aa265a5be5ad4c9c88523d127c3ad7f2b0232fbfa250a5fe538a8ae8de` |

An additional check against **ideal** rectangles allows one integer unit
(0.000001 mm) per rounded bound: the native closed contours themselves
vary between 33,000,000 and 33,000,001 for the box's left edge. It checks
the prism's shrinking width and holes on planes 0.7 through 2.5 mm only.
No tolerance applies to the native/browser comparison.

All 60 infill layers matched native, including the cavity plus a separate
box shifted 14 mm along X (`islands`):

| Mesh | Paths | Bytes | Path stream SHA-256 |
| --- | ---: | ---: | --- |
| Box | 15 | 3,688 | `956c83784b7851f745af6af19b85c7ebfef0e09e85418c1bdef8d653a5ce8b2a` |
| Triangular prism | 15 | 2,664 | `8f7b3b09e0091e1183ded8a171a47a8391c26c94552bc328e732f6a4450dcf15` |
| Cavity | 25 | 5,008 | `0b36db62db778cdaf888ef21135e29783e144f86980e47f39c2a423b7c536437` |
| Two islands | 40 | 8,636 | `604d3dfce3f7559740bc107ab0bd8632607ec73c6367f9bde99ef51e0138c45d` |

| Target | Direct binary → decoded bytes | Text → converted binary → decoded bytes | Commands in each |
| --- | ---: | ---: | ---: |
| COREONEL | 13,214 → 48,605 | 49,850 → 13,284 → 48,864 | 1,360 |
| MK4S | 12,995 → 46,995 | 48,143 → 13,065 → 47,254 | 1,321 |
| MINIIS | 12,065 → 46,026 | 46,797 → 12,145 → 46,285 | 1,399 |

These are observations, not size pins. The conversion test does not
compare the two different kinds of binary file for byte equality.

The 14,257,317-byte planner emits 15 records of little-endian 32-bit
words: print Z in µm, then perimeter and fill collections. Each collection
has total volume rounded to nL, a path count, and each path's point count
and XY pairs in Prusa units after the instance shift. This does not record
variable widths, speeds, warnings, support paths or skirt geometry.

| Mesh | Native / WASM bytes | Differing fill layers (1-based) |
| --- | ---: | --- |
| Box | 9,924 / 9,924 | none |
| Triangular prism | 5,320 / 5,336 | 1 (50 vs 52 points) |
| Cavity | 11,420 / 11,420 | 3, 14 |
| Two islands | 20,500 / 20,500 | 14, 15 |

All 60 perimeter collections, path counts and rounded collection volumes
matched. **No-go:** five fill coordinate streams differ. The
[regression test](wasm/browser.mjs) checks exact digests on both sides
and the affected layers, including same-size differences. It must report
the three blocked cases, not just reproduce the box. No tolerance or
equivalence claim. A change on either side requires investigation.

### Trace the first differing fill step

`sh engines/prusaslicer/verify.sh --wasm` also runs the
[plan trace](wasm/plan-trace.mjs) on those same native and browser bytes.
Keep the box as the exact control. Expect five `first fill difference`
records: `roof` 1, `hollow` 3 and 14, `islands` 14 and 15. The harness
checks the original whole-stream hashes, layer set, walls, path counts
and rounded volumes before reporting each trace. It then requires the
conformance suite and exact retry for every mesh. The [first ARM64
replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52701518922)
timed out in the cavity conformance worker before it could report the
cavity or islands traces. The [second replay](https://github.com/prism3d-app/prism3d-slicer/issues/24#issuecomment-8214744024)
reported all five before timing out on islands. All five differences
started at point 1 of the affected path, with no shared suffix. Both
probes reproduced every browser layer after undoing translation.

- `raw` locates the first observable choice in the ordered fill: where
  to start, which XY to visit next, or whether to end the path. Layer,
  path and point are 1-based; `from` is the last shared point or `null`
  at the start. Each side reports its path length in points, the next
  XY or `null` at end, and the displacement from `from` when both exist.
  Units are 0.000001 mm. `commonSuffix` counts identical trailing points
  in that path without reusing the common prefix. Extra points need not
  imply that the rest of the path moved.
- `gridUm` asks a separate question: if these exact polylines were
  straight moves, would the first different step survive on a 0.001 mm
  XY grid? [Prusa's formatter](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/GCode/GCodeWriter.hpp#L184-L210)
  uses three decimal places and [the linear extrusion loop](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/GCode.cpp#L3603-L3646)
  skips repeated quantized destinations. Project the already placed
  **integer** XY to µm, half away from zero, dropping only consecutive
  duplicates within each path. Report the first difference across the
  entire projected fill, possibly later or `null`. This does **not**
  reproduce floating point origin and extruder offsets, path preparation,
  arcs, extrusion or output. `null` cannot clear a raw discrepancy.
- Two additional browser runs per mesh probe sensitivity. `translate-xy`
  adds 1 mm on both axes before planning and subtracts exactly 1,000,000
  units on each axis only when reading that probe. `cycle-vertices`
  changes every triangle ABC to BCA, preserving face order and winding
  but varying vertex encounter order for [vertex merging](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/TriangleMesh.cpp#L722-L765).
  `vsNative` and `vsBrowser` list **all** differing layers, comparing
  complete records to each original, not just the five fills. Neither
  probe replaces the baseline or recreates the native instance/indexing
  path. No sensitivity result is assumed.

### Which end of the first sweep?

The [default top and bottom patterns](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/PrintConfig.cpp#L1107-L1134)
are monotonic. [Solid surfaces can also select monotonic infill](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/Fill.cpp#L164-L183).
In that branch Prusa [builds regions and starts a fresh `mt19937_64`](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/FillRectilinear.cpp#L2857-L2877).
For each ant it [samples an eligible region index, then uses the next
generator word for orientation](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/FillRectilinear.cpp#L2424-L2442).
This chooses [low or high on the region's left sweep](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/FillRectilinear.cpp#L1602-L1626)
**before** rotation back into plate coordinates. A [strictly shorter
path](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/FillRectilinear.cpp#L2552-L2576)
replaces the best one; a tie does not.

- The build runs a [two-case control](wasm/first-choice.cpp) under
  native Clang and Emscripten/Node. Only its text reaches the harness.
  `isolated monotonic first choice` reports the zero-based queue index,
  whether sampling advanced the generator, the orientation word and end.
  With one eligible region, index 0 is certain but the number of draws
  is not. In a separate x86-64 check, libstdc++ 12 advanced and chose
  `left.low`; libc++ 14 did not advance and chose `left.high`. With two
  choices both advanced but picked different indices. These are not
  results for the pinned toolchains or measurements of the planner's
  actual queue, path costs or winning ant.
- For a changed start, `firstMoves.between` is browser minus native XY.
  Each `step` is point 2 minus point 1. `collinear` checks for an exact
  zero cross product with `between`; `towardOtherStart` checks for a
  positive projection toward the other start. Both use integer products,
  not a tolerance. The [reported starts](https://github.com/prism3d-app/prism3d-slicer/issues/24#issuecomment-8214744024)
  differ along Y on both layer 14s and diagonally on roof 1 and hollow 3;
  islands 15 has delta (-739538, -739537). Rounding after rotation can
  affect collinearity. Starting at opposite ends can also change the next
  connection, not simply reverse a polyline. Neither test excuses drift.

### Timing repeated planning

One `plan_conformance` invocation makes seven full planning passes in
one instance: the control, cancellation at 85 and 100%, three output
limits and the exact retry. Earlier refusals and stops remain in the
[same suite](../../families/slic3r/conformance.hpp). The [worker](wasm/worker.mjs)
posts phase boundaries to the [page](wasm/run-worker.mjs). `ms` contains
completed worker intervals: fetch through body read, digest through pin
check, compile through import inspection, instantiation and execution
(initialization, input copy, the entire exercise and output copy).
`elapsedMs` and `sinceMessageMs` are page times since the timer started
and since receipt of the last boundary, not per-pass CPU times.

The page includes the last known phase and completed intervals in the
timeout error even if WASM never returns. Progress cannot reset the
five-second timer. A timeout still terminates the worker and fails the
run; the 120-second outer guard also stays in place. Measure the slow
phase before proposing a build or harness optimization.

Run `bun test engines/prusaslicer/wasm` without Docker for synthetic
trace, timing, timeout and cleanup tests.

### Optimized planner (build only)

The [ARM64 trace](https://github.com/prism3d-app/prism3d-slicer/issues/24#issuecomment-8221674685)
measured 4,563 ms in execution for the cavity. Islands timed out after
4,490 ms since entry into execution, not during loading. Test a single
post-link optimization rather than changing how often planning runs.

```sh
sh engines/prusaslicer/verify.sh --optimized-build
```

The [dedicated target](wasm/Dockerfile) rebuilds the original `plan.wasm`
and checks [its SHA-256](wasm/plan.sha256) **before** applying the same
EMSDK image's Binaryen `wasm-opt -O2` offline with one Binaryen core.
Keep WASM exceptions; no fast math, trap assumptions or source changes.
Compile the result for static import and export checks only, never
instantiate it. BuildKit exports just the proposed SHA-256 line, not
the module. No browser, fixture replay, lock update or speed claim.

### Optimized planner replay

Two fresh ARM64 builds at `dea4552b202fcb0da160da40c31349e9de3655e3`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52755936107/job/163284326332),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52755936252/job/163284313279))
verified the original 14,257,317-byte planner. Binaryen 132 produced
identical SHA-256s for the 6,508,157-byte `plan-optimized.wasm`. The
[separate diagnostic pin](wasm/plan-optimized.sha256) records that result.
Size and reproducibility do not establish faster execution or equivalence.

```sh
sh engines/prusaslicer/verify.sh --optimized
```

The `prusa-optimized` replay rebuilds from the verified original and
checks the optimized bytes against the committed lock, **not** the
build's proposed digest. Only that verified pair supplies `plan.wasm`
and `plan.sha256` in the optimized browser image. The worker rechecks
the digest and zero imports before instantiation. `--wasm` still selects
the original pair. Neither mode can fall back to the other.

Both run the same native suite, probe and browser harness. Require the
exact box, all five pinned fill refusals, sensitivity probes and exact
retries. Keep the 16 MiB fixed memory, seven planning passes per
conformance instance, five-second worker deadline and 120-second harness
guard. Compare phase timings only alongside the checks that completed;
a timeout remains a failure and a changed discrepancy requires review.

### Compiler optimization (build only)

The [post-link replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52759458682/job/163296203735)
preserved the five divergent fills but still failed on islands: 176.4 ms
fetching, then a timeout in execution 4,765 ms after the phase marker.
Unlike post-link Binaryen, Clang can optimize the C++ functions before
lowering their local variables and calls to WASM.

```sh
sh engines/prusaslicer/verify.sh --compiler-build
```

`prusa-compiler-build` and its replay select `PLANNER_CXX_OPT=-O2`. Use the [same
stages](wasm/Dockerfile) for the scheduler, planner precompiled header,
Prusa C++ units and binding. Keep the shared geometry objects at their
existing `-O2`, the separate Qhull and C builds unchanged and the final
Emscripten link at `-O0`. No post-link `wasm-opt -O2`, fast math, new
imports, parallelism change or deadline adjustment. The original and
post-link modes still compile the planner at `-O0`.

The build checks the module's imports and required export kinds without
instantiating it. It rejects a digest identical to either existing pin
and exports only a proposed checksum. Compare the final `plan-compiler.wasm`
line from two fresh ARM64 jobs at the same commit. Neither build writes
a lock or runs the browser. Matching builds alone cannot establish
performance or output agreement.

### Compiler-optimized planner replay

Two independent ARM64 builds at `36aaceefc117474d89357c47656e4f2970325ea9`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52765571448/job/163316982221),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52765572554/job/163316984117))
produced the same 5,945,652-byte `plan-compiler.wasm` digest. The
[compiler lock](wasm/plan-compiler.sha256) is distinct from the original
and post-link locks.

```sh
sh engines/prusaslicer/verify.sh --compiler
```

`prusa-compiler` rebuilds the same compiler target and checks the committed
digest before exposing the module to the unchanged worker. The browser
image contains only this planner, with no fallback. Require the
[same gates](#optimized-planner-replay): exact outputs including all five
expected fill refusals, both sensitivity probes, fixed 16 MiB memory,
seven planning passes per instance and the five-second watchdog.
The 120-second outer guard and phase timing also stay in place.

The [compiler replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52769609154/job/163330736929)
completed all four conformance workers in 500–843.2 ms each and closed
all 99 workers. It reproduced all five divergent fills. Neither probe
changed any browser layer after normalization. This was one run, not a
performance guarantee or evidence of native parity.

### Classified surface observer (build only)

```sh
sh engines/prusaslicer/verify.sh --surface-build
```

Before attributing the first moves to a tie in the monotonic selector,
check that both planners even enter that pattern with the same inputs.
For example, pinned PrusaSlicer [switches internal solid and solid-over-bridge
groups to `ipEnsuring`](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/Fill.cpp#L351-L361).
A nominal profile default or the `FillParams.monotonic` flag before
pattern dispatch cannot identify the implementation that ran.

The [build](wasm/Dockerfile) first requires the original native comparator
and compiler-optimized WASM pins on their respective branches. Recompile
only the diagnostic copies of `Fill.cpp` and the two drivers. Guard
the insertion points by the pinned source file digest. Keep the original
planner link, memory limits, zero imports and serial execution model.
The two final targets export only proposed checksums for `surface-reference`
and `plan-surface.wasm`. Compare both lines on two fresh ARM64 runners
at one commit before reviewing any lock. No new binary runs here.

The [observer](wasm/surface-trace.hpp) captures three boundaries in
`Layer::make_fills` for **all** meshes on layers 1, 3, 14 and 15:

1. Immediately before [grouping](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/Fill.cpp#L480-L487),
   record the single region's classified surfaces, including thickness,
   bridge angle and exact ordered contours and holes in object coordinates.
2. Immediately [before either pattern call](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/Fill.cpp#L541-L562),
   after clipping and spacing reset, record every grouped expolygon in
   invocation order with its group index, pattern, flow, bounding box,
   angle, spacing, linking limits and actual `FillParams`. A call is not
   necessarily one path; keep both islands and all groups.
3. At the [end of the dispatch loop](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/Fill.cpp#L613-L625),
   record the size of each group's expolygon vector. The loop moves
   individual elements, not the vectors. Their sizes therefore give
   independent expected call counts, even for groups clipped to nothing.
   Thin fills can be appended separately after this point.

Only observer builds prefix the normal plan with the instance XY shift,
then four records in ascending layer order. Each record has payload byte
length and call count followed by a payload of one-based layer, classified
count, classified surfaces, pattern calls, then group count and one
expolygon count per group. Rings have a point count
and signed XY pairs. Integers use 32 bits and real values use binary64
(widening binary32 exactly), little-endian. Reject overflow at 16 KiB per
layer and any missing classification or completion hook. Zero calls
are valid only when the group counts account for zero dispatches. The
decoder checks the group and layer of every call in order and still
requires calls on both sides of all five divergent fills. The browser's
128 KiB output cap includes the prefix.

### Classified surface replay

```sh
sh engines/prusaslicer/verify.sh --surface
```

The [first replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52781224494/job/163370386380)
stopped at `missing native fill calls` before any browser comparison.
The writer conflated a missing layer with a visited layer that entered
no pattern loop. [Every layer is visited](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/PrintObject.cpp#L450-L463),
but the log did not identify which mesh or layer failed. The new
completion record distinguishes those cases.

The [replacement lock](wasm/surface.sha256) matches both ARM64 builds at
`5bfb3e3c53ae5cd20a4f18b571591806fd8c05eb`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52788178263/job/163394226762),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52788179740/job/163394231898)).
Both verified `/reference` and `plan-compiler.wasm` and produced identical
digests for the 46,136,760-byte `surface-reference` and 5,953,111-byte
`plan-surface.wasm`. Neither build executed the observers.

Check each committed hash before execution. Keep the native observer in
its own scratch directory and check its triangles against the original
fixtures. The browser runs the complete `--compiler` checks, including
the five pinned refusals and exact retries, before switching the offline
planner route for four more disposable workers. The observer gets only
the original triangles and the same 5 s, memory and output limits.

The [comparison](wasm/surface-trace.mjs) rejects any change to the
trailing plan relative to **its own** native or compiler control. Only
after all eight suffixes pass, read the 16 `fill inputs` reports: five
`fill differs` cases and eleven `control` cases, including the box.
`classified` identifies the first changed field before grouping;
`grouped` independently identifies the first change at pattern dispatch.
`null` means the recorded fields at that boundary agreed. Order and
counts matter, array indices are zero-based and values are exact. Compare
XY in the original object frame, reporting both instance shifts separately.
`calls` summarizes the actual pattern and parameters even when both
sides agree. A call index is not a path index. Differences on matching
controls need explanation too; matching inputs do not establish line
order, winning orientation or equivalence.

The [replacement replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52793609424/job/163412931667)
verified all eight plan suffixes. The shifts, classification, group
sizes and all 34 recorded calls per side matched across the 16 records.
Roof 14 and 15 completed with no calls. Each of the five divergent
layers included monotonic fill. Hollow 3 and 14 and islands 14 also had
ensuring calls; islands 15 had two monotonic calls in the same group.

### Pattern outputs and planner choices (build only)

```sh
sh engines/prusaslicer/verify.sh --pattern-build
```

`prusa-pattern-build` verifies the [surface pair](wasm/surface.sha256)
before extending those builds. The [insertions](wasm/instrument-pattern.sh)
require exact hashes for the surface-instrumented `Fill.cpp` and pinned
`FillRectilinear.cpp`. Build sequentially and export only the proposed
`pattern-reference` and `plan-pattern.wasm` checksums. Review both lines
from two fresh ARM64 builds at one commit before proposing a lock.
This command does not execute either observer or update the lock.

The [observer](wasm/pattern-trace.hpp) prefixes the **whole** previous
surface stream, including the trailing plan. For layers 1, 3, 14 and 15,
in that order, write a payload length and completed call count, then up
to 10 KiB of payload per layer. Require the count to match the surface
trace. Even with four full 16 KiB surface records and the largest pinned
plan, the output fits the existing 128 KiB cap. Empty layers keep their
headers. The synthetic test covers mixed calls, multiple chains, a later
winner, observation outside the call, overflow and reset.

- Bind each [dispatch](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/Fill.cpp#L551-L565)
  to its zero-based group and expolygon indices, pattern and Arachne flag.
  After the call, before extrusion conversion, record caught fill failures,
  adjusted spacing, both ordered polyline lists (point counts and signed
  XY), then each thick line's widths and endpoint flags. Preserve empty
  outputs. A call index is not an extrusion path index.
- Each monotonic chain inside that call records region order, left sweep
  and low/high intersection indices, both directional costs and the ordered
  eligible queue as region indices. For [each trial](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/FillRectilinear.cpp#L2423-L2442),
  record ordinal (from 1), queue index, whether sampling advanced the
  generator, first orientation and scored cost. Compare an engine copy
  to the state **before** the orientation draw; do not draw another word.
  Record the last [accepted trial](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/FillRectilinear.cpp#L2554-L2593)
  and actual returned cost and ordered region/direction links, including
  the zero-cost exit. A nonempty monotonic output requires a chain.
- In the little-endian stream, each chain starts with 1; 0 ends the
  chain list. A zero trial ordinal ends its trial list. Lists otherwise
  carry counts. Costs are binary32, widths and spacing binary64, all
  other fields 32-bit integers.

### Pattern replay

```sh
sh engines/prusaslicer/verify.sh --pattern
```

The [diagnostic lock](wasm/pattern.sha256) matches two ARM64 builds at
`23bc8aff2c652f1f12bedffd0086e1a05e4b0a46`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52800995910/job/163438166092),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52801015436/job/163438233356)).
Both verified the prior identities and reported the same 46,142,056-byte
`pattern-reference` and 5,960,623-byte `plan-pattern.wasm`.

`prusa-pattern` runs the full compiler and surface checks, then four
additional disposable browser workers under the same five-second timer,
16 MiB memory and output limits. The harness still has 120 seconds.
Require all eight plan suffixes and all eight **complete surface streams**
as exact suffixes of the corresponding pattern streams, side by side.
Before comparing calls, require matching shifts, classified and grouped
inputs and check each call's group, expolygon, pattern and method against
that side's recorded dispatch.

Read `fill outputs` for the eleven controls and five expected refusals:

- `firstOutputCall` is the zero-based first call whose returned paths
  differ, or `null`. `output` names the first differing point component,
  count, width or endpoint flag. Compare the common sequence before
  reporting a length difference. `state` compares adjusted spacing and
  caught failures separately.
- `search` compares the ordered region records, eligible queue, trial
  history and winner. `winningLinks` compares only the actual returned
  region/direction sequence. `searchOnly` means different search records
  but identical output and state for this call. It does not imply a
  different starting point, nor clear a plan discrepancy.
- The two chain summaries show queue size, trial count, the first draw
  and directional costs, and the winning trial, cost and first link.
  `flipped` selects the high end. Check the observed winning ordinal
  against the first strict minimum without recomputing geometry.
  No trial or orientation difference alone establishes causality.

The [locked pattern replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52807555894/job/163460677719)
verified the plan and surface suffixes and closed 107 workers. All
21 ensuring calls matched. In all 13 monotonic calls the initial queue
had one eligible region. The native index draw advanced the generator;
the browser draw did not. The two planners tried opposite directions
first. Eight calls had unequal directional costs and converged on the
same links and paths. In five zero-cost ties, [the search stopped
immediately](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/FillRectilinear.cpp#L2564-L2575)
with opposite starts. Those were exactly the five changed first points:
roof 1, hollow 3 and 14, islands 14 (call 0), and islands 15 (call 1).

### Singleton index candidate (build only)

```sh
sh engines/prusaslicer/verify.sh --singleton-build
```

Test one intervention in a separate, **uninstrumented** WASM planner.
The [build](wasm/Dockerfile) verifies the compiler planner, checks
`FillRectilinear.cpp` before and after the edit and recompiles just that
unit. The pinned [first index](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/Fill/FillRectilinear.cpp#L2432-L2441)
is an `int` sampled by `std::uniform_int_distribution<>` before the
orientation draw. When the queue size is one, the [candidate](wasm/singleton.hpp)
consumes exactly one `std::mt19937_64` word and returns index zero.
For larger queues keep the original distribution and bounds. Do not
change the seed, orientation expression, cost comparisons, geometry or
fixtures. The [mixed-queue test](wasm/singleton_test.cpp) compares the
complete generator state after each index and the next orientation word.
It does not assume that larger queues sample identically across libraries.

Use the same fixed memory and link flags. Check zero imports, unchanged
export names and kinds and distinct bytes without instantiation. Compare
the proposed `plan-singleton.wasm` digest on two fresh ARM64 runners at
the same commit before considering a lock. The build does not execute it.

### Singleton candidate replay

```sh
sh engines/prusaslicer/verify.sh --singleton
```

The [candidate lock](wasm/plan-singleton.sha256) matches both ARM64
builds at `200693b5eb9bd53dd1110237d9e4fa5644ddf099`
([first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52814732396/job/163485143682),
[second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52814751721/job/163485209400)).
Both verified the compiler module and the two source hashes, then
produced the same 5,945,786-byte uninstrumented candidate.

`prusa-singleton` runs the complete `prusa-pattern` suite first. The
original compiler must still reproduce the box, five pinned fill refusals,
both sensitivity probes and conformance. Both observer pairs must pass
their suffix checks. Only then switch the offline route to the candidate
and repeat the bad digest, open mesh and outside-bed refusals.

The [candidate check](wasm/singleton.mjs) sends only the original mesh
to two fresh planning workers per fixture, then to a separate seven-pass
conformance worker at the first result's exact output limit. All three
results must equal the **complete native plan byte for byte**. The repeat
and conformance result must also match the initial candidate. Keep the
same zero imports, 16 MiB memory, 128 KiB cap, five-second worker deadline
and 120-second harness guard.

Read `singleton plan` for each initial, repeat and conformance result.
`exact` compares to native and `matchesInitial` checks repeatability
(`null` for the first run). On drift, report the first changed field on
each affected layer, including walls, volume and ordered XY, or the first
byte offset for a malformed plan. Layers are one-based; field indices and
offsets are zero-based. Report all four meshes before rejecting drift.
Timeouts, traps and refusals still fail immediately. No grid tolerance
or claim about other queues, presets, exported moves or qualification.

[PR #161](https://github.com/prism3d-app/prism3d-slicer/pull/161)
[replayed on ARM64](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52818802696/job/163499002091)
at `6e2d9af2`. The compiler control reproduced the five differences
(roof 1, hollow 3/14 and islands 14/15) and both observer suffix checks
passed. All 12 candidate plans matched native: box 9,924 bytes, roof
5,320, hollow 11,420 and islands 20,500. All eight repeat and conformance
results matched their initial run; all 122 workers closed. Keep the five
original differences as controls. Both sides of this plan comparison
use defaults with two layer-height overrides, **not** the stock presets.

### Next blockers

The singleton result does not establish parity on other queues or jobs.
The comparator shares upstream code and is not independent qualification.
Beyond the measured stock configuration and box cases, still need
the [real G-code generator and postprocessor](#before-any-browser-export) with
bounded temporary ASCII and seekable BGCODE reread, estimates, warnings
and preview. `GCode.cpp` reads `SLIC3R_PREPARED_BY_INFO` and seeds its
template RNG from the clock; both require an explicit offline policy.

## Binding

Use `prism3d::prusa::slice(plate, maxOutputBytes, host)` from
[binding.hpp](binding.hpp) in a single translation unit. The private
[plate view](selection.hpp) represents a prepared millimetre mesh, not
an imported project. It borrows XYZ storage for the invocation. Admit
one solid part touching the bed, up to 100,000 triangles, one PLA slot,
tool 0, 400 µm, no painting, modifiers, layer changes or user overrides.
The eventual worker must refuse unrepresentable input **before** projection
into this view. There is no path, arbitrary settings or script parameter.

| Native printer | Stock print | Prusament PLA | Bed / nozzle °C |
| --- | --- | --- | --- |
| Prusa CORE One L HF0.4 nozzle | 0.20mm SPEED @COREONEL HF0.4 | @COREONE HF0.4 | 60 / 230 |
| Original Prusa MK4S HF0.4 nozzle | 0.20mm SPEED @MK4S HF0.4 | @MK4S HF0.4 | 60 / 230 |
| Original Prusa MINI & MINI+ Input Shaper | 0.20mm SPEED @MINIIS 0.4 | @MINIIS | 60 / 220 |

The MK4S INI names `Prusament PLA @HF0.4` as its default, but the
parent's compatibility condition excludes MK4S. The native test refuses
that pair. Select its explicit MK4S child above, never auto-substitute.

- `supports` matches entire rows, not families, aliases or a cross-product.
  `setup` loads the system bundle without substitutions. Prusa's
  `PresetBundle` flattens each kind independently, including ordered
  multiple inheritance. Require exact system names after selection (the
  native method can fall back), native compatibility, one extruder and
  validated `full_config_secure()`. Set only `binary_gcode` according to
  `Format::gcode` or `Format::bgcode`. No Orca translation, arrangement,
  post-processing scripts or ASCII-to-binary conversion.
- [Shared lifecycle](../../families/slic3r/README.md) and default millimetre
  placement, no coordinate override. `begin_part` detects reflection;
  `triangle` preserves face order and reverses winding if needed. Reject
  degenerate, non-positive volume, open or out-of-bed input. Build one
  native model instance and call `Print::apply`, `validate`, `process`
  and `export_gcode`. Native status polls the same sticky stop as the
  shared job. Run serially in an isolated process, not concurrently.
- The sole local [patch](output.patch) changes the final stream open in
  `GCodeProcessor::post_process`. [The Linux stream](output.hpp) passes
  both text and LibBGCode writes through the bounded writer **before**
  mirroring accepted bytes for Prusa's BGCODE reread. Check close and
  export success. Prusa's intermediate ASCII `.tmp` is private scratch
  bounded separately by tmpfs, not the final artifact budget. Remove
  this hook when upstream offers a bounded final stream with reread.
  glibc `fopencookie` is **not** a WASM implementation.
- Return bytes, selected native IDs and format, normal-mode seconds,
  grams, validation and current print/object warnings, or only a typed
  refusal. No thumbnail renderer or preview. Cooperative stop checks are
  not a hard time limit. A production worker still needs independent
  authorization, catalog and module verification, exact recipe pins,
  limits, termination and safe diagnostic handling.

## Inputs and review

Official [release](https://github.com/prusa3d/PrusaSlicer/releases/tag/version_2.9.8)
[`9d6d12461f0ac466fa3f923a266a6ba818ef464a`](https://github.com/prusa3d/PrusaSlicer/tree/9d6d12461f0ac466fa3f923a266a6ba818ef464a),
no gitlinks. [Archive hashes](inputs.sha256) include Prusa's own pins
for LibBGCode, heatshrink and NanoSVG. [Dockerfile](Dockerfile) pins
the Debian base, signed package indexes and build options. The trixie
index is from the live mirror: if it rotates use the identical signed
snapshot from `20261228T000000Z`, not a refreshed checksum. Only the
security snapshot disables index expiry, not signature or hash checks.
Ordered zero-fuzz patches from Debian `slic3r-prusa_2.9.8+dfsg-1` adapt
CGAL property maps and locate Z3; remove when supported upstream. The
CGAL patch also touches GUI/test files that aren't built. Then apply the
stream hook. Build `libslic3r`, not the upstream executable; GUI, desktop
integration, STEP and upstream tests off. The native closure does not
establish WASM import safety.

Catalog `resources/profiles/PrusaResearch.ini`, version `2.4.14`, SHA-256
`a6155d92471d3b0ae11bed051bb04a4c1157fd6b05fef22416eafd12bce9c839`.
No live index or updates. [Independent input audit](profiles.py) follows
the printer defaults (with the explicit MK4S choice above) through each
kind's ordered parents and probes stock values. Its hashes cover compact
sorted-key JSON of parent-first
`[section, raw options]` lists including repeated ancestors. These are
input pins, not normalized configuration hashes or an independent slice.

Retain upstream [AGPLv3 license](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/LICENSE),
Prusa and Slic3r credits, and modification notices. Review Debian
`debian/copyright`, bundled headers, linked libraries, per-header CGAL
terms, LibBGCode and compressor notices and separate preset/template
rights before any redistribution. No source offer, relinking review,
trademark permission or release approval inferred.

## Evidence boundary

[check.cpp](check.cpp) places a 10 × 8 × 3 mm box at (33, 27, 0).
It calls the reusable suite with the real binding for each selection,
using the first slice's exact length to exercise zero, half, one-byte-short
and exact limits. It checks cleanup, revocation, cancellation at all five
milestones and successful retry. The test reads real text or verifies
checksums and decodes actual BGCODE with pinned LibBGCode. This is not an
independent decoder. Timestamps vary; per-run output hashes are evidence,
not a repeatability guarantee.

Observed stock box exports, not limits or promised results. Both formats
gave the same estimates for each target. No warning was observed on these
fixtures; this does not validate delivery of a nonempty warning.

| Printer | G-code bytes | BGCODE bytes | Seconds | Grams |
| --- | ---: | ---: | ---: | ---: |
| COREONEL | 49,850 | 13,214 | 113.261 | 0.282868 |
| MK4S | 48,143 | 12,995 | 106.724 | 0.288833 |
| MINIIS | 46,797 | 12,065 | 168.958 | 0.297333 |

Still needed: independently built same-source reference and effective
configuration comparison, a bounded browser port and trusted protocol
worker, fixture and stress matrix, measured cancellation and recovery,
multi-material decisions, warning and preview tests and both-shell
acceptance on the same approved bytes. No release or host enablement.
