# Carbon: build the native `Print` path without the desktop

**Build only, no-go.** This [#29](https://github.com/prism3d-app/prism3d-slicer/issues/29)
diagnostic asks which parts of the real ELEGOO Slicer 1.5.3.5 print pipeline
can compile and link together. It produces a relocatable ARM64 object with
unresolved references, not an executable or evidence of a completed slice.
It does not unblock the adapter or qualify either printer.

```sh
sh engines/elegoo-slicer/print/run.sh
python3 -B -m unittest discover -s tools/ci/tests -p 'elegoo*_test.py'
```

Use native ARM64 Linux Docker with BuildKit. The `elegoo-print-build`
experiment runs the first command. Compare the proposed `carbon.o` and
undefined-symbol SHA-256 values on **two fresh runners at the same SHA**
before review. Neither is a trusted lock. There is no execution option,
artifact upload, fallback to the release CLI or change to the existing
[`elegoo` comparison](../README.md).

## What the object contains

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
- [CMake](CMakeLists.txt) copies the pinned core into the build directory.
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
  global symbols for known desktop, device, networking, post-processing
  and STEP boundaries. This is not an exhaustive dependency or security
  review. The second digest covers the sorted demangled `nm -gC` `U`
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

Require each hook to be unresolved **and** referenced by a retained
`R_AARCH64_CALL26` relocation. This distinguishes a dependency from an
unused name in the symbol table. A call site does not prove a branch
ran or a backup was written. The next link must isolate these hooks,
preserve the vendor guards and reject any path requiring the manager;
do not supply empty stubs. Geometry, layer generation, tool ordering,
G-code writing and external library references also remain unresolved.

## Isolation and remaining work

The [print-build stage](../factory/Dockerfile) branches from the factory's
verified Debian Bookworm compiler inventory before CGAL or the GUI helper
sources. Use the same GCC 12.2, C++17, Boost 1.81, Eigen 3.4, TBB 2021.8,
CMake and Ninja, and the same [manufacturer source pin](../README.md#what-was-measured)
(`3f1042e9e44c4ad10a721d7c9432c8fe15205202`). Only the core, selected
in-tree dependencies, version input and profile JSON are extracted.
The [runner](run.sh) stages public inputs, then builds offline as a
non-root user with no host mounts or capabilities, a read-only root,
one CPU, 4 GiB RAM, 1 GiB temporary storage, 128 PIDs and 900 s timeout.
Only the static report leaves the container.

Before any run, resolve the remaining native dependencies without dummy
implementations or desktop services, review the final executable and
loader closure separately, and bind the exact factory configuration and
output checks. The [rights and source obligations](../README.md#build-and-distribution-blockers)
still apply. No distribution, qualification or enablement.

[volume]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Model.cpp#L1258-L1269
[destroy]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Model.cpp#L176-L183
[hooks]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Format/bbs_3mf.cpp#L9039-L9062
