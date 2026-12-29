# Headless OrcaSlicer 2.5.5 on wasm32

[#1588](https://github.com/prism3d-app/prism3d/issues/1588) is a **disposable
build test**, not an engine package. The [C++ test](../engines/orca/smoke.cpp)
and the real FFF slicer run together in WebAssembly under Node. There is
no browser, app, server job, model upload, printer, installer or release.
Do not put this executable or its JavaScript in a Store package.

## Repeat the experiment

From the repository root, on native Linux arm64 Docker with BuildKit
(tested on Apple Silicon with OrbStack, 16 GiB Docker memory):

```sh
sh tools/ci/verify-orca.sh
```

This runs the Node smoke and checks the stock and fine browser artifacts.
Add `--with-native` to also compile the Linux reference and rerun both
placements. Neither command runs a browser. See [retaining the exports](#retaining-the-exports)
for the separate build targets.

Check each exit status. A download, checksum, patch, compile, dependency
test, timeout or slice failure is a failed experiment. Never fall back to
a native slice. Use `python3 -B -m unittest tools.ci.tests.orca_u1_inputs_test`
to exercise profile staging independently of the C++ build.

The [recipe](../engines/orca/Dockerfile) downloads only public build
inputs. BuildKit verifies source archives before extraction; `embuilder`
verifies zlib and libpng against the SHA-512 pins in this SDK. All other
`RUN` steps are offline. The official [Orca tree][orca] has no gitlinks.
The build uses its `src`, `deps_src`, CMake files, `version.inc` and
resources, **not** a fork, desktop installation, AppImage or prebuilt port.
Keep the full archive hashes even for GitHub commit URLs. In a pin update,
review the new source list, notices, patches, stubs, settings and imports
before accepting new output digests.

The [input check](../engines/orca/inputs.py) runs inside the build, including
when exporting a target directly. It verifies the extracted Muon `LICENSE`,
`NOTICE`, `THIRD-PARTY-NOTICES.md` and `engine/PATCHES.md` before the
dependency patch, then Orca's `version.inc`, `LICENSE.txt` and `README.md`
(including upstream attribution) before the core patch. These are records
from the pinned archives, **not** a complete source offer or clearance for
the [dependency inventory](#license-inventory-not-redistribution-clearance).

Run `python3 -B -m unittest tools.ci.tests.orca_build_inputs_test` with
Git to check the local patch inventory and exercise drift, ordering and
retry on temporary files without Docker or downloads.

## What the smoke proves

The only model is the 12-triangle, 684-byte binary STL described by
[`box_stl(3)`](https://github.com/prism3d-app/prism3d/blob/e3ac339c77614f7a19626884f79b6149a4c77f83/crates/test-support/src/slicer.rs). The test first
requires a zero-area triangle to fail with `CLI_DATA_FILE_ERROR`. Then
it slices the valid box in the same instance, using the
[native U1 tuple](https://github.com/prism3d-app/prism3d/blob/e3ac339c77614f7a19626884f79b6149a4c77f83/docs/development/orca-u1-qualification.md#pinned-tuple). Orca's
`PresetBundle::resolve_preset_config` reads the embedded manifest-backed
paths, including the cross-vendor filament parent. No JSON overlay or
third-party preset catalogue. Check the resolved bed before selecting
Textured PEI, the four-tool / single-filament shape and the **enabled**
input tower. Reject nonempty post-processing, plugin or pipeline hooks.
Stock printer G-code templates expand to data only.

The test reads at most 512 KiB of G-code from private MEMFS and checks
Orca 2.5.5, 15 layers, `M190 S55`, positive outer-wall extrusion within
X 33–43 / Y 27–35 mm and `PRINT_END`. It prints a summary, not the
toolpath. The size check bounds consumption **after** export; the process
limit also covers MEMFS while writing. The non-root container has no host
mounts, network or credentials. Node's permission flags allow reads of
only the two runtime files. Its default command kills Node after
60 seconds with a two-second grace period. Neither this timeout nor
the serial scheduler tests user cancellation.

The [separate browser experiment](https://github.com/prism3d-app/prism3d/blob/e3ac339c77614f7a19626884f79b6149a4c77f83/docs/development/orca-browser-proof.md) tests translated
3MF, local preview/download, privacy and cancellation. The later
[comparison][comparison] found different commands on six layers at both
placements (first mismatch: native 2,719 vs worker 2,720 mm/min). The
[resource trials][limits] timed out after 60 seconds on nine knurls at
both layer heights. Firefox lacked 3D preview in the test container.
The [no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14) stands.
Reproducing these builds does not repeat those browser tests, qualify
the engine or authorize printing. See [ADR 0037](https://github.com/prism3d-app/prism3d/blob/main/docs/adr/0037-slicing-sdk.md).

## Retaining the exports

Use fresh output directories. Each command needs only `engines/orca` as
its build context, not an application checkout. `comparison` is opt-in
because it compiles the core a second time. BuildKit caches even the
reference runs; `--no-cache-filter native` repeats them. Use `--no-cache`
instead to rebuild from scratch.

```sh
docker buildx build --platform linux/arm64 --target browser \
  --output type=local,dest=target/orca-browser engines/orca
docker buildx build --platform linux/arm64 --target browser-fine \
  --output type=local,dest=target/orca-browser-fine engines/orca
docker buildx build --platform linux/arm64 --target comparison --no-cache-filter native \
  --output type=local,dest=target/orca-native engines/orca
python3 -B engines/orca/native/verify.py target/orca-native
```

These targets preserve Maxwell Burdick's [Prism3D proof][proof] from
[PR #1638](https://github.com/prism3d-app/prism3d/pull/1638)
(AGPL-3.0-or-later). The native CMake files, dependency patch, reference
and fine lock are unchanged. The same [port attribution](#port-review-and-patch-inventory),
[profile pins](../engines/orca/u1.sha256) and [license review](#license-inventory-not-redistribution-clearance)
apply. No binaries or generated toolpaths belong in source control.

- `browser` and `browser-fine` each export `browser.mjs` and `browser.wasm`.
  Check the [stock](../engines/orca/browser.sha256) and
  [fine](../engines/orca/browser-fine.sha256) locks separately: identical
  glue, different modules. After verifying stock, the build applies the
  [fine patch](../engines/orca/fine.patch) in place of the proof's inline
  edit. It sets resolved `layer_height` to
  0.10 mm before validation, leaving the first layer at 0.25 mm and the
  embedded 0.20 Standard preset unchanged. Remove this override when the
  sensitivity trial ends. It is not a general settings interface.
- `comparison` exports `native.sha256` and `original` / `moved` files
  (`.stl`, `.json`, `.gcode` for each). The [reference](../engines/orca/native/reference.cpp)
  constructs the box at X 33 and 63 mm directly, not through a 3MF loader.
  It shares configuration helpers but calls Orca's print pipeline without
  the worker. It is **not** the release CLI; the settings export differs
  from the earlier CLI record. The build checks the [ELF digest](../engines/orca/native/reference.sha256)
  before running two non-root, offline processes with a 256 MiB temporary
  filesystem and 60 seconds per placement. The 512 KiB check is **after**
  G-code export, not a write limit.

The [export check](../engines/orca/native/verify.py) uses the native mesh
digests in the [comparison report][comparison] and the [app test's][pins]
settings, effective configuration and ordered command digests. Raw G-code
contains a timestamp. Hash the lines between configuration markers and,
separately, all nonempty commands stripped of semicolon comments and
surrounding whitespace, each joined with LF and no added final newline.
These are **native** regression pins, not expected browser commands.
Use the exports for [comparison](https://github.com/prism3d-app/prism3d-slicer/issues/20)
and [resource tests](https://github.com/prism3d-app/prism3d-slicer/issues/21)
without substituting one target for another.

## Build identity and runtime boundary

The clean arm64 run rejected the degenerate mesh, then checked 84,063
bytes of G-code. Rebuilding with the box moved 30 mm to the right must
fail the outer-wall assertion. The [artifact lock](../engines/orca/smoke.sha256)
checks both raw and `gzip -n -9` bytes at build time, not the timestamped
G-code. For an intentional source change, inspect the new hashes printed
before that check and review the changes before updating the lock.

| Output | Bytes | Gzip bytes | SHA-256 (raw) |
| --- | ---: | ---: | --- |
| `u1.wasm` | 10,565,947 | 3,381,081 | `0c0d7a5605d0f4716935fa92b14d093faecdd2279109cfe5fd70dd49737a574c` |
| `u1.js` | 101,202 | 28,920 | `b6f90a66b0de90f2d3b7fd5e2b0db0d02f0b5f4621e2f060eaaddd7e00016ce7` |

Serial `wasm32-emscripten`, C++17 Release `-O2`, native Wasm exceptions
with legacy encoding and Wasm longjmp, assertions in the generated runtime,
dynamic execution disabled. No pthread pool, shared memory, memory64,
embind or package JavaScript. The module defines and exports its own
memory: 4,096 to 8,192 pages (256–512 MiB), including a 16 MiB stack.
These are configured bounds, **not** measured browser requirements.

| Tool | SHA-256 |
| --- | --- |
| `emscripten/emsdk` 6.0.10 linux/arm64 OCI manifest | `ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd` |
| `emcc` (`d6c521a7f05449857c76bd99e396895583cf2083`) | `498eba9b6aacffca1c358ba340fc7b37015d7867cb211c7f2d45784ee9310f03` |
| `clang` | `4a5319b956e64deb849d99ac63a046771d1cef7e6b244b355cb4cbff33f57eb2` |
| `wasm-ld` | `d4bd251b68b9f637c1537f53144cad5ad7e7e6cb6b02c9011d785e4bd091d2c2` |
| `wasm-opt` | `cd6f20e6ee8f5e5c6bc2db02127906bbde13955baf4213b42a956389c53cd81f` |
| CMake 3.28.3 | `05e8a03ddf5a5075139760bcf4fc5bb73112246c5cd796dc85854589cfa502cb` |
| Ninja 1.13.1 (built from source) | `81283f049b3dbab308662f11bfff1628be9c30abebc6c0b4ee207bd31792397f` |
| Node 24.19.0 | `16d343028731d8b6afc5e7370ecda1482f5ba36dc6b4d1a5455a06bd547da93a` |

The module embeds the [15 pinned profile files](../engines/orca/u1.sha256)
under `/resources/profiles` (12 presets, model metadata, two projected
indexes). [Staging](../engines/orca/profiles.py) checks the full
upstream indexes and their projections. No `.opc` caches, arbitrary overrides
or sidecar data file. Four further inputs from the same archive:

| `/resources/info/` | SHA-256 |
| --- | --- |
| `filament_info.json` | `453dbf345d16cc50ca888b75d09c3a1e46175a61e8d95f630bb84f57ce7c37e5` |
| `legacy_compatible_printers.json` | `c381de06bee235015180c20520eb024abd6798614ef0bf352f7fda37274c5a69` |
| `nozzle_incompatibles.json` | `0f33961e388101d61e2ab5a0434f3d9218a8e18c2f8815c4af5e319b43dee0e1` |
| `nozzle_info.json` | `8d19040e70e55f5974e9b1e97b400b7ab8e6812a511cc5255a11805aef886033` |

### Imports

Inspect the actual module with the SDK's `/emsdk/upstream/bin/wasm-dis u1.wasm`.
All 35 imports are functions. The matching generated `u1.js` loads the
adjacent module, initializes Emscripten's virtual filesystem, supplies the
libc and exception helpers and calls `main`. This is **not** a generic
WASI command. A future reviewed host must bind an exact runtime and
signatures, use synthetic environment values, private bounded files and
diagnostics, and never map these names to ambient host calls. Re-audit
the worker link; do not copy this list into a general permission policy.
The Node glue reads the adjacent `.wasm` via `node:fs`. It still contains
an inactive non-Node streaming `fetch` branch and lazy-file XHR support.
Neither is an import or used here. This glue is not a reviewed browser
runtime.

| Module | Names |
| --- | --- |
| `wasi_snapshot_preview1` | `environ_sizes_get`, `environ_get`, `clock_time_get`, `fd_close`, `fd_write`, `fd_read`, `fd_seek` |
| `env` | `emscripten_get_heap_max`, `exit`, `_emscripten_fs_load_embedded_files`, `_abort_js`, `emscripten_date_now`, `_tzset_js`, `_mktime_js`, `_localtime_js`, `_gmtime_js`, `emscripten_resize_heap`, `__throw_exception_with_stack_trace`, `__assert_fail` |
| `env` (each name prefixed with `__syscall_`) | `fchmodat2`, `openat`, `fcntl64`, `ioctl`, `dup3`, `fstat64`, `stat64`, `newfstatat`, `lstat64`, `getcwd`, `mkdirat`, `getdents64`, `readlinkat`, `unlinkat`, `rmdir`, `renameat` |

## Port review and patch inventory

Each patch must match its reviewed SHA-256 and follow its predecessor in
the same build stage or an inherited layer. Apply `deps.patch`, `core.patch`,
then `u1.patch` for stock. Only the verified stock worker feeds `fine.patch`;
the native build applies `native/dependencies.patch` to the smoke stage
instead. Neither branch can consume the other's patch.

The original diffs include zero-context hunks. Git checks all supplied
lines without ignoring whitespace. The build also rejects relocated hunks:
only per-file check messages from the pinned SDK's `git apply --check
--verbose` are accepted before applying the same bytes. Three destination
line numbers in `core.patch` account for earlier insertions; the resulting
files are unchanged. On drift, review the source and regenerate or retire
the affected patch. Do not relax matching or refresh the frozen output locks.

The [Muon3D source][muon] (© 2026 Muon 3D Technologies Limited,
AGPL-3.0) supplies its CMake selection, dependency recipes, serial shims,
stubs and the C++ `cli_config`, `model_input`, `slice_job`, `neighbours`
and `toolpaths` helpers. No Muon gitlink, UI, host, profile packer, JS
bridge or release assets. Its added neighbour logic has no second object
here. Its CLI adaptation is **not** a native comparison oracle.
[OrcaWasm][ow] (Oskar Drozda and contributors, AGPL-3.0) targets 2.4.2
and a threaded bridge; Muon's serial TBB shim derives from that work.
[Neo][neo] (AGPL-3.0) pins its own fork at
`8f2cfb8c79ab5374fd1ead4f1f3ac2f3e42934f4`. Neither is a build input.

- [Dependency patch](../engines/orca/deps.patch): use Orca's
  CGAL 6.2.1 and libjpeg-turbo 3.2.0 instead of the port's older versions.
  Fix the JPEG build string rather than reading the date.
- [Core patch](../engines/orca/core.patch): follow 2.5.5's
  Clipper2-only build, external Expat 2.10.0 and `MeshRepair.cpp`; remove
  the obsolete text-shape exclusion, fail on stale exclusions and omit
  the general JS bridge. CGAL's unused rational-arc traits depend on
  hardware rounding unavailable on wasm32. Forward-declare them for the
  segment sweep; instantiating them must fail. Keep CGAL's nearest-rounding
  mode and Boost.Multiprecision, not GMP/MPFR. No CGAL parallel mode.
- [Serial TBB additions](../engines/orca/tbb): `std::sort`,
  sequential invoke, libc allocation for Clipper2 and no enclosing
  task-group cancellation in the synchronous resolver. Muon's ranges,
  parallel loops, reductions, pipeline, partitioners, task groups, arena,
  global control, mutexes, containers and allocator all run on one thread.
  Do not reuse these substitutions for threaded builds.
- [Muon patches and stubs][patches]: the Arachne reverse-loop fix casts
  the vector size to `coord_t` **before** subtracting one on wasm32.
  Its replacement must match once. STEP, SVG, Draco and Assimp imports
  throw; Open CASCADE declarations include two more aliases here.
  The hollowing replacement retains only Orca's `DrainHole` definitions.
  Platform reports unknown; thread names are local. Boost supplies the
  MD5 compatibility API, a `wxColour` stand-in permits the upstream
  `RGB2HSV` utility without wxWidgets, and the libigl CGAL square-root
  kernel placeholder is declaration support only. No desktop GUI,
  OpenCV texture tools, OpenVDB, SLA printing, CAD, device integrations,
  network plugin or host scripts.
- [Fixture patch](../engines/orca/u1.patch): restore native
  source-path inheritance in the flattened-only helper, select and check
  the stock bed, reject hooks and a changed tool/tower shape, and match
  the reference STL's zero header and normals. These assumptions are
  private to this single fixture. No caller-selected preset, mesh,
  printer, other tool, multi-material job or general project import.
- [Native dependency patch](../engines/orca/native/dependencies.patch):
  after staging the same smoke inputs, switch the port's CMake commands
  to a separate prefix without Wasm flags. Use the pinned SDK image's
  Clang 24 targeting `aarch64-linux-gnu` with libstdc++ and GCC 13 for
  zlib, libpng and Expat. The [native core](../engines/orca/native/CMakeLists.txt)
  keeps serial shims and the Arachne fix, uses signed char and disables
  fused multiply-add contraction. It does not use the Wasm CGAL header
  workaround or forced rounding mode. Retire this patch when the port
  supports a separate native build.

Drop each port change when the pinned upstream supplies that behavior;
remove the fixture glue rather than exposing it as an SDK.

## License inventory, not redistribution clearance

Keep [Orca's license][orca], its ancestry notices (Slic3r, PrusaSlicer,
SuperSlicer, Bambu Studio and CuraEngine), Muon's `NOTICE`, [third-party
notices][notices] and actual source licenses. Orca is AGPL-3.0; its
non-free optional networking plugin is excluded. No separate license was
identified in the selected vendor JSON. Review rights to redistribute
those presets, metadata and templates before packaging. Do not assume
Muon's notices cover newer dependency versions or our inputs.

| Inputs, including headers and static build dependencies | License families to retain |
| --- | --- |
| Boost 1.84.0, Eigen 5.0.1, cereal 1.3.0 | BSL-1.0; MPL-2.0 with per-file BSD, Apache and MINPACK notices; BSD-3-Clause including RapidJSON (MIT) and RapidXML (BSL/MIT) |
| CGAL 6.2.1, NLopt 2.5.0, libnoise 1.0, Qhull 8.0.2 | GPL/LGPL-3.0-or-later and BSL per CGAL header; LGPL-2.1-or-later, MIT and NLopt algorithm notices; LGPL-2.1-or-later; Qhull |
| libjpeg-turbo 3.2.0, Expat 2.10.0, zlib 1.3.2, libpng 1.6.58 | IJG and BSD-3-Clause; MIT; Zlib; libpng-2.0 |
| Emscripten glue, musl, LLVM runtimes, dlmalloc; build-only Ninja | MIT/NCSA; MIT and component notices; Apache-2.0 with LLVM exception; CC0; Apache-2.0 |
| Bundled ADMesh, libigl, libnest2d, MCUT | GPL-2.0-or-later, MPL-2.0, LGPL-3.0, GPL-3.0-or-later respectively |
| Bundled Clipper2, AGG, GLU tessellator, NanoSVG, earcut, fast_float | BSL-1.0, AGG, SGI-B-2.0, Zlib, ISC, MIT/Apache/BSL |
| Shiny, unordered_dense, miniz, nlohmann/json, QOI, semver, stb_truetype | MIT (stb also offers public domain) |

Before distribution, assemble the corresponding source for **each**
build, including the exact archives, SDK ports, modified files, recipes,
glue, profile sources and projection, notices, license texts and required
relinking materials. Test rebuilding from the offer and provide the
network source offer where applicable. No assets are published by this test.

[proof]: https://github.com/prism3d-app/prism3d/tree/86a735df99523d63b7b694e06cc032b9363cbff0/tools/ci/orca_wasm
[comparison]: https://github.com/prism3d-app/prism3d/blob/86a735df99523d63b7b694e06cc032b9363cbff0/docs/development/orca-u1-comparison.md
[limits]: https://github.com/prism3d-app/prism3d/blob/86a735df99523d63b7b694e06cc032b9363cbff0/docs/development/orca-browser-limits.md
[pins]: https://github.com/prism3d-app/prism3d/blob/86a735df99523d63b7b694e06cc032b9363cbff0/e2e/apps/slicer/orca/comparison.proof.ts
[orca]: https://github.com/OrcaSlicer/OrcaSlicer/tree/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a
[muon]: https://github.com/Muon-3D/muon3d-slicer-engine/tree/207d6dd47db10fa61afd51e854b8ffd54043943b
[patches]: https://github.com/Muon-3D/muon3d-slicer-engine/blob/207d6dd47db10fa61afd51e854b8ffd54043943b/engine/PATCHES.md
[notices]: https://github.com/Muon-3D/muon3d-slicer-engine/blob/207d6dd47db10fa61afd51e854b8ffd54043943b/THIRD-PARTY-NOTICES.md
[ow]: https://github.com/Hiosdra/OrcaWasm/tree/60a09e04f1990be39c8f6f35dffef1a2c9e224c4
[neo]: https://github.com/Noisyfox/OrcaSlicerNeo/tree/2f3088b69c5dffe60ca690a82dd7fc022e709f5f
