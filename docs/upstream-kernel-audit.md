# Upstream kernel audit: four distribution integrations

**Historical snapshot: [prism3d-slicer `7e49db8`][base]. All four are blocked.**
This inventory describes the inputs and selectors at that revision, not a
list of commands to run or a claim that those selectors still exist. Stock
OrcaSlicer, including its U1 proof, is outside this audit. A Snapmaker printer
profile does not make that proof a Snapmaker Orca build. None of these four
recipes imports stock Orca's patch series or compiled kernel.

| Distribution at this revision | Furthest evidence | Decision |
| --- | --- | --- |
| [PrusaSlicer 2.9.8, `9d6d124`][prusa] | Native test export; browser configuration and plans; failed exporter link | Block [#24](https://github.com/prism3d-app/prism3d-slicer/issues/24) → [#13](https://github.com/prism3d-app/prism3d-slicer/issues/13). Even the dual-host stock planner includes a downstream RNG change. |
| [Bambu Studio v02.09.02.65, `7aff212`][bambu] | Release CLI and modified native source produce sliced 3MF; no WASM | Block [#23](https://github.com/prism3d-app/prism3d-slicer/issues/23) → [#12](https://github.com/prism3d-app/prism3d-slicer/issues/12). H3C commands and effective settings disagree. |
| [Snapmaker Orca 2.4.3, `4e2cec3` + profiles `655b5b7`][snap] | Release and source U1 G-code; partial browser geometry only | No go from [#26](https://github.com/prism3d-app/prism3d-slicer/issues/26) for [#40](https://github.com/prism3d-app/prism3d-slicer/issues/40) or [#28](https://github.com/prism3d-app/prism3d-slicer/issues/28). Exclusions, warnings and infill order remain open. |
| [ELEGOO Slicer v1.5.3.5, `3f1042e`][elegoo] | Release CLI; source projections and Carbon relocatable objects; no WASM | Neither printer has a go from [#29](https://github.com/prism3d-app/prism3d-slicer/issues/29) for [#41](https://github.com/prism3d-app/prism3d-slicer/issues/41) or [#30](https://github.com/prism3d-app/prism3d-slicer/issues/30). |

**Keep** intact upstream units, ordinary build plumbing, external adapters,
fixtures, comparisons and historical failures. **Remove** downstream kernel
edits, including generated copies, substituted symbols, instrumentation and
behavior or performance fixes. Those changes belong upstream. **Block** a
dependent path if removal breaks it or a proposed WASM exception lacks proof
of strict target necessity and preserved semantics. No native exception.
Do not drop output limits, diagnostics or refusal checks to obtain a build.

This is a static trace of launchers, build contexts, selected stages, compile
and link inputs, checked against recorded runs, not a fresh engine replay.
An object being compiled does not prove it survives section collection or
executes. A matching digest proves neither upstream fidelity nor qualification
under [SLC-0003](adr/0003-native-reference.md), [#176](https://github.com/prism3d-app/prism3d-slicer/issues/176)
or the [initiative](https://github.com/prism3d-app/prism3d-architecture/issues/1).

## CI and local entry points at `7e49db8`

- **Remove the affected-engine `prusa-stock` selection as built here.**
  [PR/push CI][ci] → [shared and Prusa paths, including uncertain diffs][gate]
  → [native matrix][native] → [native-replay.sh][launcher] →
  [`verify.sh --{amd64,arm64}-stock-build`][verify]. The manual
  `prusa-stock-native` dispatch uses the same chain with two jobs per CPU.
  These are **build-only**, but [both identity targets][identities] require
  modified inputs: five native records and the compiler, config, singleton
  and stock WASM hashes. Removing only manual replays misses the automatic job.
  None of the other three has an automatic engine matrix here.
- **Retire these [manual choices][dispatch] and their [launcher routes][routes]**
  as built here, including local equivalents and digest-only variants.
  `[-build]` means both names. The mixed ARM64 source comparisons use
  translated AMD64 vendor controls, not a second native host.

  | Distribution | Noncompliant paths |
  | --- | --- |
  | Prusa | `prusa`, `prusa-{optimized,compiler,surface,pattern,singleton,config,config-wasm,stock-plan}[-build]`, `prusa-snapshot`, `prusa-export-link`, `prusa-stock-native`; also local default native export |
  | Bambu | `bambu` (`--compare`), `bambu-core`, `bambu-observer` |
  | Snapmaker | `snapmaker` (`--wasm`), `snapmaker-{walls,fill,scan,draw,singleton}[-build]`; also local `--factory` and `--project` |
  | ELEGOO | `elegoo` (`--paths`), `elegoo-print-build`; also local `--factory` and `--walls` |

- **Keep** `bambu-release`, `snapmaker-release`, `elegoo-release`: no-argument
  vendor runners, direct AMD64 release controls only. Keep the independent
  SDK and synthetic adapter checks. [Prusa][ptest], [Snapmaker][stest] and
  [Bambu][btest] unit tests compile isolated sampler or observer helpers,
  not the upstream kernels. Retire helper-specific expectations with the
  removed implementations; preserve evidence of the original discrepancies.

## PrusaSlicer

**Native — remove two kernel patches; keep build-only plumbing.**
The [recipe][pn] applies three patches, in order, **before** branching.
The first two come from the [Debian archive][debian], checked against
[inputs.sha256][pins], not from local `.patch` files:

1. **Remove** `compatibility-with-CGAL-6.0-and-5.6.x.patch`: changes property
   map access and includes in `CutSurface.cpp`, compiled in the native
   [`libslic3r_cgal` dependency][cgal]. Its GUI and test hunks are inactive.
   WASM copies the changed tree but does **not** compile `CutSurface.cpp`.
2. **Keep** `Workaround-missing-Z3-cmake-files.patch` as dependency discovery
   only: `FindZ3.cmake` and `libseqarrange` CMake include/link settings.
   No solver code change; the cross build copies interface headers, not Z3.
3. **Remove** [output.patch][out]: `GCodeProcessor.cpp` opens the final
   postprocess file through `Slic3r::prism3d_output`, implemented by a
   [GNU `fopencookie` tee][tee] for bounded writes and scratch reread.
   [Native export][binding] exercises it. Block export without equivalent
   enforcement outside the kernel.

**Keep** the headless CMake options, appended driver targets, native Clang
`-O0`, section GC and external one-worker TBB limits. `prusa-check`, the
[fixture comparator][fixtures], configuration reader and stock reference
share the patched library build, not an independent vendor executable.
Configuration and plan-only runs do not exercise the export hook.

**WASM — trace the forks, not just the checked-in diff.**

| Build input | Disposition and reach |
| --- | --- |
| [`cross` and `schedule`][cross] | **Keep** generated version headers, pinned compression/LibBGCode, mesh and clipping sources, Emscripten exceptions and memory/import limits. No native objects. **Block pending necessity** the serial TBB/oneAPI header aliases, allocator, mutex, ranges, reduction, task group, grid and ordered pipeline, substituted `Thread.hpp` locale setup, forced TBB 2021 branch, Boost lock and thread-disabled Asio. **Remove** the silent Boost log sink; missing diagnostics are not compatibility. [Scheduling scope][sched]. |
| [`module`][probe] versus [`planner`][planner] | `probe.wasm` links root `*.o`, not `print/*.o`; mesh, fixed infill and codec only. **Remove** its `FillBase.cpp` eager bridge-flow initializer deletion. The planner keeps that initializer and compiles the full pattern set, Print, support, Arachne and geometry. **Block** the Boost.QVM syntax edit and `CGAL_DISABLE_GMP`/`CGAL_ALWAYS_ROUND_TO_NEAREST` predicate configuration pending target-specific justification. **Remove** the fuzzy-skin RNG-to-throw replacement. |
| [`process` and descendants][process] | **Remove** placeholder environment deletion and epoch/UTC substitution, cut-down `Thumbnails.cpp`, generated `portable.cpp` from `utils.cpp`, and `PrintBase.cpp` filesystem rewrite. `ArrangeHelper.o` and `GCode.o` are moved out of the normal link; [offline.cpp][offline] supplies a throwing `check_seq_conflict` instead of the solver. **Remove** that kernel substitute; keep caller refusal of sequential jobs. The patched processor is compiled for probe and planner, not a working browser exporter. |
| [Link wrappers][link] | **Keep** no-filesystem, fixed memory, strict imports and [denial of environment/descriptor access][deny] at the host boundary. **Block** reliance on wrapped `clock`/`time` returning unavailable or trapping WASI clock, exit, read and `dup3` as proof of equivalent kernel behavior. No native output tee in WASM. |
| [Compiler][process] and [Binaryen][opt] | **Remove** the performance variants as active paths. Base geometry uses `-O2`, planner defaults to `-O0`; `PLANNER_CXX_OPT=-O2` recompiles scheduler/planner including PCH, still links at `-O0`. `wasm-opt -O2` instead transforms the verified base module after linking. Neither is a necessary source port. **Keep** the separate [standard-library choice control][choice]; it patches neither engine. |
| [Surface and pattern branches][surface] | **Remove** injected `Fill.cpp` classification/dispatch hooks and [pattern instrumentation][pattern] in `Fill.cpp` and `FillRectilinear.cpp`, rebuilt for **both** native and WASM. These observers are separate from the uninstrumented compiler objects. |
| [Config, singleton, stock and export][stock] | `config.wasm` archives compiler objects without the planner entry and pulls needed members only; **not** a singleton build. Keep typed input validation; **block** its inherited build. **Remove** the separate `FillRectilinear.cpp` first-index replacement: [one forced RNG draw][rng] for one region. `stock-plan-wasm` inherits that object, adds the stock entry and checks `config.wasm`; it does not start from the configuration archive. `export-link` inherits stock. Native stock does not receive the RNG edit. |

The [five original differences][pdrift] disappeared on [four modified
synthetic plans][pfix]. The [dual-host stock replay][pstock] checked six
settings, ten plans and two MINI refusals per host, not template execution.
The [strict link probes][plink] restore `GCode.o`, add writer/reader, motion,
seams and finally `FindReplace`; [ten symbols remain][pfail], including the
downstream output boundary. No browser G-code or BGCODE.

## Bambu Studio

- **Keep** the [release route][brun]. The [release image][brelease] builds
  the family binding separately, verifies source resources against the
  AppImage and stages `machine_full`/`process_full` data. No source kernel
  enters `reference`. ZIP inspection and bounded replay happen **after**
  CLI export. `--compare` also feeds source-derived inputs to the same ELF.
- **Remove** the [ARM64 core rewrites][bcore] in **all** source modes.
  CMake generates a build-tree `libslic3r`: extracts `StepTree.hpp`, cuts
  STEP from `Model.hpp/.cpp`, replaces two `bbs_3mf.cpp` backup calls with
  aborts, seeds `GCode.cpp`'s last position from the writer and changes
  `PrintConfig.cpp` nullable filament selection to unsigned bytes. The last
  two alter tower travel and retraction commands [even without tracing][bproof].
  Remove extracted `LogGuard.cpp` and `Purge.inc` (HSV and GUI minimum flush)
  from the kernel path. Keep normal version generation, intact FFF, preset,
  mesh, G-code and archive units, PCH exclusions and link checks. [mesh.cpp][mesh]
  includes `PrintObjectSlice.cpp` once and declares a private region helper;
  **block** treating this access as an upstream adapter API.
- **Remove** the separate [generated transition executable][transition]:
  geometry, route, parser, trie and cooling excerpts with synthetic types,
  no-op handlers and test positions. [All source modes run it][bbuild];
  it does not link into the factory or release. `--core` also builds, but
  does not launch, the [observer][observer]; `--observer` runs it.
  **Remove** its extra `GCode.cpp` and `GCodeProcessor.cpp` edits, including
  selectable writer/zero/box-center X and cooling traces. [Three streams][bresult]
  reproduced with different seeds do not reveal the release's actual X.
  Preserve the H3C `T65535` diagnostic and release variability.

## Snapmaker Orca

- **Keep** the [release CLI][srelease], verified profile gitlink and
  [two AMD64 receipts][sresult]. The ARM64 Flatpak is input evidence only.
  [Runner selection][srun] matters: **remove** local [factory-only][sfactory]
  `PresetBundle.cpp` include substitution and truncated `Flow.cpp`.
  **Keep** the distinct [`--pipeline` source selection][pipeline]: intact
  manufacturer preset, flow, STL, FFF and 3MF backup units, filtered upstream
  list, PCH exclusions and external [one-slot TBB arena][slice]. It does
  **not** compile the factory-generated units.
- **Remove** the [project reconstruction][project] from native evidence:
  `Snapmaker_Orca.cpp` becomes `defaults.inc`, `load.inc`, `finish.inc`
  with inserted refusal branches and [one-filament mapping][map]. It
  relinks the intact pipeline units with a different driver. All browser
  comparisons depend on it. [Eight settings differences][sproof] disappear
  and normalized exports match only with that initializer; source `1000C001`
  versus empty plate warning and the CLI exclusion error remain.
- **Block** the [mesh port][smesh] pending strict necessity: serial TBB and
  allocator, Boost lock/mutex and stderr headers, removed OpenSSL include,
  `edges.cpp` extracted from `TriangleMesh.cpp` to bypass STEP. Keep intact
  `TriangleMeshSlicer`, polygon, multipoint, Clipper and core units, bounded
  [worker imports][worker] and [box-only STL/plane checks][plate] as controls,
  not browser repair, scheduling or export.
- **Remove** [wall excerpts][walls] (`grid.cpp` minus PNG, Flow and seven
  perimeter fragments in a [local classic generator][classic]), [fill][fill]
  `domain.inc` and fixed overlap logic. [Scan][scan] generates partial
  `mono.cpp`, `base.inc` and `spacing-adjust.inc`, with a multi-sweep throw;
  [scan.cpp][scanentry] replaces another Fill method with a throw and drives
  fixed exterior patterns. It links inherited objects, not the wall/mesh
  entry points. Native wall/fill/scan observation edits the **driver**
  `slice.cpp`, not vendor units; keep external observations only.
- **Remove** [draw instrumentation][draw] of native `FillRectilinear.cpp`
  and WASM `mono.cpp`; only [WASM can advance the live RNG][advance].
  [Singleton][single] branches from uninstrumented scan, verifies draw as
  a build prerequisite, runs the native scan observer and forces one draw
  in generated `singleton.cpp`. [Both bottom failures][sdrift] and [four
  patched matches][sfix] concern native-classified surfaces, not browser
  `Print` or G-code.

## ELEGOO Slicer

- **Keep** [direct CLI and resource checks][erun]. [AMD64 receipts][eresult]
  cover Carbon and Carbon 2 separately. [Seven versus eight settings
  differences][elegoo] and Carbon 2 first-material warnings remain.
- **Remove** the ARM64 [factory][efactory] `PresetBundle` include change,
  cut-down Flow, Boost filesystem rewrite in `FlushVolumeRules`, and
  `hsv.inc`/`minimum.inc` from desktop units. Both extensions inherit these.
  [Walls][geometry] also rewrites Slicing and ShortestPath to omit adaptive
  layers and instance ordering, strips TriangleMesh/EdgeGrid includes,
  bypasses fuzzy skin in PerimeterGenerator and extracts `tags.cpp` from
  the processor. **Remove** these and the walls-only ExPolygon medial-axis
  throw.
- **Remove** [scheduled-path changes][paths]: restricted `FillBase` factory
  and bridge cache deletion, `split.inc` from Fill, `tower.inc` from
  WipeTower/GCode and [local integration type][tower]. This branch **does**
  link Arachne, Voronoi, CGAL, rectilinear and tower units, but changes a
  MedialAxis error log to a throw. Fixed seams and tool scheduling are
  [fixture projections][projection], not a full source export.
- **Block** the separate [Carbon-only `print-build`][print] branch. It
  starts from the compiler, **not** factory or paths. **Remove** the
  [Model STEP cut][objects] in all five partial links. `carbon.o` leaves
  three backup hooks unresolved; `isolated.o` and later links include
  [generated `backup.inc`][backup] from `bbs_3mf.cpp` with two manager calls
  replaced by an abort helper. **Remove** that substitute. Keep static
  inspection distinct from the synthetic guard executable. Export adds
  writer/reader and filters; geometry adds planar/clipping units; extrusion
  adds eight intact units including full Flow and ShortestPath. The
  [raw-object handoff][handoff] uses `ld -r --gc-sections -u main`, not a
  runnable slicer. [56 inputs verified, 701 undefined entries remain][efail].

**Compiler boundary across the three vendor forks:** keep ordinary
source selection, dependency paths, version headers, section GC, compiler
memory limits (including ELEGOO's GCC `ggc` parameters) and external
CPU limits as build records. The linked recipes above also specify
`-fsigned-char` and `-ffp-contract=off` on source targets, including
Snapmaker WASM; ELEGOO additionally uses `-frounding-math` on the CGAL
validator. These are not evidence of release flags. **Block** any reliance
on numeric or scheduling overrides to fix behavior or performance downstream.

[base]: https://github.com/prism3d-app/prism3d-slicer/tree/7e49db848a368215da8c3c1420199f265ba12d2c
[ci]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/.github/workflows/ci.yml#L135-L157
[gate]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/tools/ci/orca_gate.py#L24-L78
[native]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/.github/workflows/native-engines.yml#L13-L59
[launcher]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/tools/ci/native-replay.sh#L17-L18
[dispatch]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/.github/workflows/engine-replay.yml#L25-L137
[routes]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/tools/ci/replay-engine.sh#L58-L95
[ptest]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/tools/ci/tests/prusa_selection_test.py#L47-L79
[stest]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/tools/ci/tests/snapmaker_walls_test.py#L117-L124
[btest]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/tools/ci/tests/bambu_observer_test.py#L137-L153
[prusa]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/README.md#L1253-L1308
[verify]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/verify.sh#L112-L126
[identities]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/stock/Dockerfile
[pn]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/Dockerfile#L34-L103
[pins]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/inputs.sha256
[debian]: https://deb.debian.org/debian/pool/main/s/slic3r-prusa/slic3r-prusa_2.9.8+dfsg-1.debian.tar.xz
[cgal]: https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/src/libslic3r/CMakeLists.txt#L582-L660
[out]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/output.patch
[tee]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/output.hpp
[binding]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/binding.hpp#L195-L232
[fixtures]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/fixtures.sh
[cross]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/Dockerfile#L6-L81
[sched]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/README.md#L620-L670
[probe]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/Dockerfile#L389-L413
[planner]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/Dockerfile#L82-L136
[process]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/Dockerfile#L137-L178
[offline]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/offline.cpp
[link]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/link-plan.sh
[deny]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/deny.cpp
[opt]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/Dockerfile#L366-L387
[choice]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/first-choice.cpp
[surface]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/Dockerfile#L281-L362
[pattern]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/instrument-pattern.sh
[stock]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/Dockerfile#L184-L277
[rng]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/singleton.hpp
[pdrift]: https://github.com/prism3d-app/prism3d-slicer/issues/24#issuecomment-8230689193
[pfix]: https://github.com/prism3d-app/prism3d-slicer/issues/24#issuecomment-8232017482
[pstock]: https://github.com/prism3d-app/prism3d-slicer/issues/24#issuecomment-8241572584
[plink]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/prusaslicer/wasm/export_link.py#L144-L260
[pfail]: https://github.com/prism3d-app/prism3d-slicer/issues/24#issuecomment-8240175138
[bambu]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/bambu-studio/README.md
[brun]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/bambu-studio/run.sh#L35-L59
[brelease]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/bambu-studio/Dockerfile
[bcore]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/bambu-studio/core/CMakeLists.txt#L5-L157
[bproof]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/bambu-studio/core/README.md#L535-L578
[mesh]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/bambu-studio/core/mesh.cpp#L1-L16
[transition]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/bambu-studio/core/transition.py#L34-L209
[bbuild]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/bambu-studio/core/build.sh#L8-L73
[observer]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/bambu-studio/core/observer.cmake
[bresult]: https://github.com/prism3d-app/prism3d-slicer/issues/23#issuecomment-8226359999
[snap]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/README.md
[srelease]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/Dockerfile
[sresult]: https://github.com/prism3d-app/prism3d-slicer/issues/26#issuecomment-8239915514
[srun]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/run.sh#L50-L122
[sfactory]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/factory/CMakeLists.txt
[pipeline]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/pipeline/CMakeLists.txt
[slice]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/pipeline/slice.cpp#L130-L167
[project]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/factory/Dockerfile#L48-L73
[map]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/pipeline/project.cpp
[sproof]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/pipeline/README.md#L52-L98
[smesh]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/wasm/Dockerfile
[worker]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/wasm/worker.mjs
[plate]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/wasm/plate.mjs
[walls]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/walls/extract.sh
[classic]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/walls/walls.cpp
[fill]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/fill/Dockerfile
[scan]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/scan/extract.sh
[scanentry]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/scan/scan.cpp
[draw]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/draw/Dockerfile
[advance]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/draw/draw.hpp
[single]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/snapmaker-orca/singleton/Dockerfile
[sdrift]: https://github.com/prism3d-app/prism3d-slicer/issues/26#issuecomment-8227858914
[sfix]: https://github.com/prism3d-app/prism3d-slicer/issues/26#issuecomment-8229772552
[elegoo]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/README.md
[erun]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/run.sh
[eresult]: https://github.com/prism3d-app/prism3d-slicer/issues/29#issuecomment-8239916903
[efactory]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/factory/CMakeLists.txt
[geometry]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/factory/geometry.cmake
[paths]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/factory/paths.cmake
[tower]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/factory/paths.cpp#L10-L19
[projection]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/factory/paths.md#L274-L304
[print]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/factory/Dockerfile#L17-L40
[objects]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/print/CMakeLists.txt
[backup]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/print/backup.py
[handoff]: https://github.com/prism3d-app/prism3d-slicer/blob/7e49db8/engines/elegoo-slicer/print/measure.py#L129-L140
[efail]: https://github.com/prism3d-app/prism3d-slicer/issues/29#issuecomment-8239775184
