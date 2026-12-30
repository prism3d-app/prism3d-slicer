# Singleton region selection: build only, no-go

For [#26](https://github.com/prism3d-app/prism3d-slicer/issues/26), test
whether a single change to the [original scan](../scan/README.md) can
eventually reproduce the [direction experiment](../draw/README.md#observed-result)
without its probes. **There is no replay or approved candidate digest here.**

The [build](Dockerfile) branches from `monotonic`, not `draw_module`.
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

The evidence so far covers only four **native-classified** exterior
surfaces: the top and bottom of each U1 box. The [scan](../scan/README.md)
and [draw](../draw/README.md) gates must still reject the unmodified
bottom paths. No multi-region equivalence, gap fill, internal infill,
browser classification, travel or G-code parity is established. Keep
the `1000C001` warning discrepancy open. No qualification or enablement.
