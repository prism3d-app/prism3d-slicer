# Carbon: build the native `Print` path without the desktop

**Historical only.** Commands and build files below refer to
[the retired partial link](https://github.com/prism3d-app/prism3d-slicer/tree/7e49db848a368215da8c3c1420199f265ba12d2c/engines/elegoo-slicer/print),
not the [current release control](../README.md).

**Build only, no-go.** This [#29](https://github.com/prism3d-app/prism3d-slicer/issues/29)
diagnostic asks which parts of the real ELEGOO Slicer 1.5.3.5 print pipeline
can compile and link together. It produces five relocatable ARM64 objects
with unresolved references, not a slicer executable or evidence of a completed slice.
It does not unblock the adapter or qualify either printer.

```sh
sh engines/elegoo-slicer/print/run.sh
python3 -B -m unittest discover -s tools/ci/tests -p 'elegoo*_test.py'
```

Use native ARM64 Linux Docker with BuildKit. The `elegoo-print-build`
experiment runs the first command. Compare the handoff and all five
partial links on **two fresh ARM64 runners at the same SHA**. The pins
below are historical ARM64 diagnostics, not AMD64 or qualification
evidence. There is no candidate execution option,
artifact upload, fallback to the release CLI or change to the existing
[`elegoo` comparison](../README.md).

## What all five objects contain

- [The fixed entry point](carbon.cpp) selects the ECC04 machine, its
  PECC04020 process and EPLAECC filament through `PresetBundle`, sets
  Textured PEI, black PLA and the original tower coordinates, and calls
  `full_config(false)`. The build regenerates `black.stl` with
  [the same box generator](../fixtures.py) at (124,124,0), verifying
  its bytes against [the existing report](../ECC.json).
- The entry point calls `load_stl`, adds the default instance, checks
  the build volume and calls `Print::apply`, `validate`, `process` and
  `export_gcode`. These are **compiled calls**. The build does not read
  the STL through the new code, load presets, validate the plate or
  generate G-code. No Carbon 2 or GUI plate handling is claimed.
- `CMakeLists.txt` copies the pinned core into the build directory.
  From `Model.hpp` and `Model.cpp` it removes the STEP include, declaration
  and reader only, avoiding the unrelated OpenCASCADE importer. Reject
  missing section boundaries. Remove this edit if the importer is split
  upstream. Unlike the [scheduled-path probe](../factory/paths.md),
  this compiles the actual `PrintApply.cpp`, `Print.cpp`, `PrintObject.cpp`,
  `PrintObjectSlice.cpp`, `GCode.cpp` and processor, including ELEGOO's
  `M6211` timing helper, not selected methods or a reconstruction of
  the schedule.
- GNU `ld -r --gc-sections -u main` keeps the link rooted at this driver.
  [The inspector](build.py) requires `REL`/`AArch64`, `main` and strong
  text definitions for the named manufacturer entry points. It checks
  local and global symbols for known desktop, device, networking, post-processing
  and STEP boundaries. This is not an exhaustive dependency or security
  review. The second digest covers the sorted demangled `nm -C` `U`
  entries with one line feed each, not weak symbols or a list of missing
  packages.

## A specific blocker: desktop backups

The STL path [adds a volume][volume] and calls `save_object_mesh`.
Object deletion calls `delete_object_mesh`; [model destruction][destroy]
can call `remove_backup` if the backup path is set. The [vendor
implementations][hooks] live in `Format/bbs_3mf.cpp`: save checks the
model and backup flag before reaching the singleton manager, delete
currently does nothing, and remove calls the manager. Linking the entire
desktop backup path is not a headless solution.

First verify the original `carbon.o` and its 951 undefined symbols
against both [first](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52794079405/job/163414571504)
and [second](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52794100356/job/163414641546)
builds of `dd1c4074`. Require the original `R_AARCH64_CALL26` counts:
two saves, one delete and one removal. A call site does not prove a
branch ran or a backup was written.

Only then [extract](backup.py) the three complete hook bodies from the
pinned source. Verify both section hashes before changing exactly the
two active manager calls. Keep both save guards and the vendor's
delete body, including its commented-out call. The replacement calls
[a named `[[noreturn]] noexcept` refusal](refuse.hpp) using `std::abort`.
Removal may run during model destruction; do not throw through a destructor
or silently claim a backup succeeded. This is **not** a production
failure policy. Remove the adaptation when an upstream headless target
can exclude the manager with equivalent guards and explicit failures.

Only the [synthetic harness](guard_test.cpp) executes the extracted
hooks, compiled separately with stand-in types and **no slicer objects**.
Run each case in its own process with both core dump limits zero:

| Expected result | Cases |
| --- | --- |
| Return normally | Detached object, backup disabled, no volumes, no instances, vendor delete |
| `SIGABRT` | Active save, remove with `removeAll` false, remove with `removeAll` true |

The second partial link uses the original lifecycle objects plus the
[isolated hooks](backup.cpp) compiled against real `Model.hpp`. Require
the same 16 lifecycle definitions and 2/1/1 call sites, strong definitions
of all three hooks and the refusal, two calls to the refusal and no
manager symbol or relocation. Only the three hook references may leave
the undefined inventory, with `abort` required. Geometry, layers, tool
ordering, G-code writing and external library references remain unresolved
in this control.

## Third link: G-code generation and layer filters

Verify the `isolated.o` and 948-entry inventory hashes from the two
[`f9772824` builds](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52798538376/job/163429759295)
([second runner](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52798559752/job/163429829526))
before requesting the `export_filters` target. Retain both earlier
objects, synthetic backup tests, relocation counts and refusals.

This group follows the manufacturer's [layer pipeline][layers], not
the external post-processing script runner. Add ten unchanged translation
units from the verified source:

- `GCodeWriter`, `Extruder` and `GCodeReader` for writing commands,
  tracking filament consumption and parsing lines. For example,
  [XY extrusion][writer] updates the filament state before formatting
  G-code; [retraction][retract] uses the same state.
- `CoolingBuffer`, `FanMover`, `PressureEqualizer`, `SpiralVase` and
  `AdaptivePAProcessor`, plus the latter's `AdaptivePAInterpolator` and
  `PchipInterpolatorHelper`. [Cooling][cooling] can change feed rates
  when the buffer flushes. Linking conditional filters does not show
  that this particular plate would use them.

The [dependency check](filters.py) compares [raw global linker names](abi.py)
and symbol types, not just the net size of the demangled `U` inventory.
It includes undefined weak functions and objects (`w`, `v`), and
reports newly required symbols separately from resolved ones. A
reference disappearing through section collection is not a definition.
The comparison does not measure runtime use or library availability.

The local ARM64 link removed 74 entries from the undefined list and
added seven, leaving **881 undefined** (plus the unchanged weak
`__cxa_pure_virtual`). Of the 74, only **71 are resolved**:

- 70 retained strong functions: 41 writer, 12 extruder, eight reader,
  three cooling, two each for pressure equalization and adaptive pressure
  advance, and one each for vase mode and fan moves.
- One initialized data definition, `GCodeWriter::full_gcode_comment`.
- Three other references disappear **without** a retained definition:
  `GCodeReader::parse_file` with line offsets, `parse_file_raw` and
  `apply_config(DynamicPrintConfig const&)`. None has a retained
  relocation in the isolated control. Do not claim file import works.

All seven new references must have retained ARM64 calls. They include
one more manufacturer function. The cooling buffer [computes G2/G3
duration][arc-use] using `ArcSegment::calc_arc_length`, implemented in
[Circle.cpp][arc-definition], not linked here. Treat this as a real
dependency; don't replace an arc with the chord between its endpoints.
The other six are C/C++ runtime calls, not six new packages:

| New reference | Example in the pinned source |
| --- | --- |
| `atan`, `lrint` | Writer lift radius and acceleration rounding |
| `atof`, `strstr` | Cooling buffer position parsing and feed-rate editing |
| `std::string::compare`, `std::istream::seekg` | Fan command recognition and adaptive pressure advance lookahead |

This is not a complete exporter. Tool ordering, towers, layer geometry,
other core definitions and the final external library link are still
missing. No command, temperature, timing or extrusion equivalence follows
from this diagnostic.

## Fourth link: planar geometry and clipping

Require the `export.o` and 881-entry undefined inventory from
[ARM64 A](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52804462332/job/163450045812)
and [ARM64 B](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52804482959/job/163450116154)
at `9159890a`, including the original export dependency checks.
Only then add the manufacturer's geometry units (`CMakeLists.txt`)
to the same partial link. These use the pinned archive's points, lines,
polygons, bounding boxes, transforms, hulls, circles, arc fitting,
Clipper and Clipper2 code. There are no new packages or geometry patches.

The cooling buffer's previously unresolved `ArcSegment::calc_arc_length`
must become a strong text definition with the same single ARM64 call
site. The [manufacturer implementation][arcs] uses the XY radius and
directed angle, treating coincident endpoints as a full circle. This
checks which code is linked, **not** the resulting arc time or motion.

The [geometry check](geometry.py) records separate SHA-256 inventories
for the following changes to the 881 undefined entries. Each record is
the `nm` type, one space, the raw name and LF, sorted by raw name then
type. These are distinct from the whole object's demangled undefined
inventory. On ARM64 the new object has **745 undefined entries** plus
the unchanged weak `__cxa_pure_virtual` reference.

| Change from `export.o` | Count | Static evidence |
| --- | ---: | --- |
| Strong text definitions (`T`) | 110 | Exact overload inventory and a retained `CALL26` for each definition in `geometry.o` |
| Weak functions (`W`) | 12 | Explicit [bounding box template instantiations][bounds]; check each raw name, binding and call count before and after |
| Weak objects (`V`) | 3 | `Polygon`, `Polyline` and `Polyline3` vtables; check counts of both `ADR_GOT_PAGE` and `LD64_GOT_LO12_NC` per name in each object |
| Discarded (`U` to absent) | 18 | Exact names, no retained relocation in the control, **not** definitions |
| Newly undefined (`U`) | 7 | Exact names and separate relocation inventory below |

The 15 weak definitions are **not** strong resolutions. Only these exact
transitions are measured separately for geometry; the export control
still rejects weak replacements. The point bounding-box merge goes
from two to five calls; the `Polyline` vtable goes from six to seven
GOT pairs. The other weak relocation counts are unchanged.

| New undefined entry | Retained relocations |
| --- | ---: |
| `nextafter` ([polygon angle threshold][threshold]) | 1 call |
| `nearbyint` | 0 |
| `std::ostream::operator<<(long)` | 0 |
| `__cxa_throw_bad_array_new_length` | 0 |
| `Slic3r::chain_clipper_polynodes` | 0 |
| `Slic3r::Geometry::MedialAxis` constructor | 0 |
| `Slic3r::Geometry::MedialAxis::build` | 0 |

An undefined name without a retained relocation is **not** evidence
that a final executable will link. The manufacturer [still calls the
medial axis][medial] from `ExPolygon` and [chain ordering][chain] from
clipping. No implementation is substituted, and this partial link
does not exercise them. A retained definition or call site likewise
does not prove a job executes it.

## Fifth link: extrusion, flow and path ordering

Verify the geometry object and its 745-entry inventory from
[ARM64 A](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52815509979/job/163487795384)
and [ARM64 B](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52815529494/job/163487859711)
at `f15cdf71` before starting the extrusion verifier. Add only
these eight unchanged translation units from the same archive:

- `libslic3r.cpp` and `ObjectID.cpp` supply coordinate scaling and
  object identity state.
- `Flow.cpp`, `Surface.cpp` and `SurfaceCollection.cpp` supply the
  [full flow implementation][flow], surface extents and filtering.
- `ExtrusionEntity.cpp`, `ExtrusionEntityCollection.cpp` and
  `ShortestPath.cpp` include loop operations, entity chaining and
  [print-instance ordering][ordering]. This is not tool ordering.

Use the complete vendor units, not the scheduled-path probe's trimmed
`Flow` and `ShortestPath`. Linking these inputs does not demonstrate
extrusion volume, the order a plate would print, or a valid toolpath.

The [comparison](extrusion.py) follows the 47 previously undefined
names with retained references, not just the change in inventory size:

| Binding in `extrusion.o` | Count | Relocations before → after |
| --- | ---: | --- |
| Strong text `T` | 37 | 77 → 85 direct calls, 5 → 12 absolute addresses |
| Initialized data `D`: `SCALING_FACTOR` | 1 | 168 → 175 GOT pairs |
| Zero-initialized data `B`: `ObjectBase::s_last_id` | 1 | 3 → 3 GOT pairs |
| Weak objects `V` | 8 | Four typeinfo records and four vtables; require each exact GOT, absolute and page-relative count |

Four loop methods have only `ABS64` references, not direct calls.
For text, compare the raw definition inventory and the per-symbol
relocation inventories on both sides, using `kind:count` in place of
the symbol type in the geometry digest format. For data, check both
halves of every address pair. The `B` and `V` cases apply only to
named symbols here, not to arbitrary weak or zero-initialized definitions.

Separately, `ObjectWithTimestamp::s_last_timestamp` and
`chain_clipper_polynodes` disappear without retained definitions or
prior relocations. Five new `SVG` names (`open`, `Close`, `draw`,
`draw_text`, `draw_legend`) have no retained relocation. See the
[vendor surface exporter][svg]. This leaves **701 undefined entries**
plus the unchanged weak reference. It does not prove a final executable
can omit SVG or that the remaining names are all missing implementations.

## Verified geometry → extrusion handoff

Require the `extrusion.o` and inventory hashes from
[ARM64 A](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52823193805/job/163513891426)
and [ARM64 B](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52823210964/job/163513947894)
at `ee1347f` before reporting the raw inputs. **Do not substitute `geometry.o` for
its inputs:** `--gc-sections` can discard definitions later units need.

The [verifier](measure.py) pins four digests recomputed from the printed
rows of both historical ARM64 runs [A](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52835587950/job/163556000829)
and [B](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52835604974/job/163556058688)
at `3f4c6c594d231051da6f2eb9494ca64eb1134aee` (measurement only,
merged in [#167](https://github.com/prism3d-app/prism3d-slicer/pull/167)).
They measured 177,924,568 raw geometry bytes plus 7,137,648 entity
bytes, 185,062,216 in total. They did not test reuse.

1. After the first four links and checks, `build.py` starts a separate
   verifier process in the same offline container. Only the run's tmpfs
   holds the build tree. No producer-supplied manifest, cache or upload.
2. Read the expanded `geometry` and `extrusion` commands with `ninja -t
   compdb`. Require 48 inputs in the same order (19 lifecycle, one guard,
   ten export and 18 planar), followed by eight entity inputs, covering
   all 56 distinct outputs. Match by build-relative path, not basename
   or database order. Verify the build inputs and 48 raw objects **before**
   requesting just `entities` from CMake.
3. Re-read the graph, build inputs and actual files after the eight
   compiles. Require all four pins before calling `ld` directly with
   the checked flags and ordered raw paths. Do not run the `extrusion`
   target: it could rebuild inputs after verification. No shell evaluates
   the command. After static inspection, recheck the pins for the report.

Compare both verifier checkpoints, the ordered linker inputs and these rows:

- `Input:` rows pair names with SHA-256 values for the verified archive,
  package and profile inventories, compiler driver and front end, assembler,
  linker, CMake, Ninja, recipe, refusal header, fixture, generated headers
  and transformed model sources. This is not a complete toolchain attestation.
- Numbered `Raw` rows give the object path, byte length, object SHA-256,
  source path, source SHA-256 and SHA-256 of Ninja's compile command string
  (UTF-8 without an added newline). The command includes the effective
  defines, ordered include paths and flags.
- For each summary, hash just the printed compact JSON arrays in order,
  one LF after each, excluding labels and runner prefixes. Compare the
  build inputs, rows 1–48 (`geometry`), 49–56 (`entities`) and 1–56
  (`extrusion`). The last three also report total raw byte lengths.

A matching final link alone cannot establish the bytes of discarded
sections. The synthetic tests reject changed, reordered and incomplete
inputs and repeat with clean data. A failed real run stops; start over
in a fresh container. This checks a sequential handoff, not isolation
against another writer, persisted reuse or a cold-build speedup.

## Isolation and remaining work

The `print-build` stage (`../factory/Dockerfile`) branches from the factory's
verified Debian Bookworm compiler inventory before CGAL or the GUI helper
sources. Use the same GCC 12.2, C++17, Boost 1.81, Eigen 3.4, TBB 2021.8,
CMake and Ninja, and the same [manufacturer source pin](../README.md#what-was-measured)
(`3f1042e9e44c4ad10a721d7c9432c8fe15205202`). Only the core, selected
in-tree dependencies, version input and profile JSON are extracted.
The runner (`run.sh`) stages public inputs, then builds offline as a
non-root user with no host mounts or capabilities, a read-only root,
one CPU, 4 GiB RAM, 1 GiB temporary storage and 128 PIDs.
The 1,200-second timeout covers all five partial links and their checks
together. This is a [temporary build-only limit](https://github.com/prism3d-app/prism3d-slicer/issues/29#issuecomment-8233459288)
until the build is split into independently verified stages. It does not
change the release comparison or browser slicing deadlines.

The geometry, extrusion and measurement checkpoints show elapsed time,
CPU time (Python and reaped children), cumulative cgroup `memory.peak`
in bytes if readable, and current `/tmp` usage in bytes. The first interval
between checkpoints covers the verifier, eight compiles, partial link and inspection;
the second covers rechecking and reporting inputs. Neither a change in the cumulative
peak nor a filesystem snapshot is a per-stage peak. Only the report
leaves the container.

Before any run, resolve the remaining native dependencies without dummy
implementations or desktop services, review the final executable and
loader closure separately, and bind the exact factory configuration and
output checks. The [rights and source obligations](../README.md#build-and-distribution-blockers)
still apply. No distribution, qualification or enablement.

[volume]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Model.cpp#L1258-L1269
[destroy]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Model.cpp#L176-L183
[hooks]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Format/bbs_3mf.cpp#L9039-L9062
[layers]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L3716-L3816
[writer]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCodeWriter.cpp#L933-L955
[retract]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCodeWriter.cpp#L1004-L1049
[cooling]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode/CoolingBuffer.cpp#L316-L335
[arc-use]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode/CoolingBuffer.cpp#L439-L468
[arc-definition]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Circle.cpp#L624-L627
[arcs]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Circle.cpp#L592-L627
[bounds]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/BoundingBox.cpp#L69-L218
[threshold]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Polygon.cpp#L276-L301
[medial]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/ExPolygon.cpp#L261-L269
[chain]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/ClipperUtils.cpp#L971-L1004
[flow]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Flow.cpp#L219-L272
[ordering]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/ShortestPath.cpp#L2009-L2042
[svg]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/SurfaceCollection.cpp#L140-L162
