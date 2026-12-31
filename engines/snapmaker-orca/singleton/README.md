# Singleton region selection: locked diagnostic, no-go

**Historical only.** Commands and build files refer to the
[retired experiments at `7e49db8`, not the current release control](../README.md).

For [#26](https://github.com/prism3d-app/prism3d-slicer/issues/26), test
whether a single change to the [original scan](../scan/README.md) can
reproduce the [direction experiment](../draw/README.md#observed-result)
without its probes. The candidate is locked only for this comparison.

The build (`Dockerfile`) branches from `monotonic`, not `draw_module`.
Check the exact generated `mono.cpp` before replacing only the
[first region index call](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2426-L2427).
For a queue of one, [reserve one draw and return zero](region_index.hpp)
**instead of** invoking `uniform_int_distribution(0, 0)`. Calling both
could consume two draws on a library that already advances the engine.
For larger valid queues use the original distribution unchanged. Reject
empty queues and sizes outside the upstream signed index range.

No seed, layer, geometry or cost determines whether to advance. Keep
the original orientation expression, search, inherited scan ABI and
module limits. There is no trace export or runtime switch in this
module. Retire the replacement if the pinned upstream and toolchain
provide the same draw contract. Retain all [notices and blockers](../README.md).

## Checks and collection

From the root, `python3 -B -m unittest tools.ci.tests.snapmaker_walls_test`
includes a [native C++17 sampler test](region_index_test.cpp). Compare
index, engine state and the next draw over mixed queue sizes, including
consecutive singletons. The same standalone test can be compiled with
Emscripten 6.0.10 using `-std=c++17 -O2 -fwasm-exceptions -sENVIRONMENT=node`
and run under Node. These unit tests do not execute `singleton.wasm`.

Use native ARM64 Docker with BuildKit, Python 3.11+ and curl:

```sh
sh engines/snapmaker-orca/run.sh --singleton-build
```

Or dispatch `experiment=snapmaker-singleton-build`. The target requires
the mesh and all four observer/module locks, then prints the proposed
`singleton.wasm` SHA-256 and byte count. No AppImage, candidate execution,
lock generation or artifact uploads. Compare two fresh builds on the
same SHA and review the inputs before proposing any lock or replay.

## Locked replay

The [diagnostic pin](singleton.sha256) matches both ARM64 jobs on
`3378432e8dbcf6276617791e20c6d8dcfc390250`:
[163422064926](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52796267499/job/163422064926)
and [163422129249](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52796286386/job/163422129249).
Both checked the earlier locks and generated source and reported
224,886 bytes. Neither job executed the candidate.

Use the [scan replay prerequisites](../scan/README.md#compare-the-locked-pair),
including amd64 translation for the release controls and the frozen Bun
install, or dispatch `experiment=snapmaker-singleton`:

```sh
bun test engines/snapmaker-orca/scan/compare-singleton.test.mjs
sh engines/snapmaker-orca/run.sh --singleton
```

Run the unmodified native scan observer, both release repetitions and
the mesh, wall and fill checks. Use the same classified polygon, layer
and instance shift, **never** native extrusion outputs, in fresh scan
and candidate workers. Require digest, interior-layer and winding
refusals and recovery for each module. All 31 workers must close.

- **Negative control:** compare all four original scan reports with the
  [recorded summaries](../scan/scan-control.json) from
  [job 163386409273](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52785895664/job/163386409273).
  Require the matching tops and both known bottom failures including
  their first differences and span counts. These are summaries, not
  full-stream hashes. An unexpected pass also fails this control.
- **Candidate:** the [separate gate](../scan/compare-singleton.mjs)
  requires all four native matches, including path order, breaks,
  every XY coordinate in nm, role, dimensions and volume per length.
  No tolerance, direction adjustment, fallback or traced intervention.
  The native reference is regenerated, not copied from a prior run.

The evidence so far covers only four **native-classified** exterior
surfaces: the top and bottom of each U1 box. The [scan](../scan/README.md)
and [draw](../draw/README.md) gates must still reject the unmodified
bottom paths. No multi-region equivalence, gap fill, internal infill,
browser classification, travel or G-code parity is established. Keep
the `1000C001` warning discrepancy open. No qualification or enablement.
