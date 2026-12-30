# Monotonic region direction: diagnostic only

The [four-surface comparison](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52785895664/job/163386409273)
failed on both bottoms. Each single 40-span path agreed on attributes
but had 14 reversed and 26 different spans by index. Only 18 spans were
shared ignoring order and direction. Both tops matched exactly, 29 paths
each. No gap entities were reported. Keep these [scan controls](../scan/README.md)
and the ordered gate. The [stock direction finding](../../../tools/ci/compare_orca_u1_trace/direction.md)
does not establish a cause for Snapmaker.

## Test one decision

Snapmaker [starts a new generator](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2910-L2915)
for a monotonic search. The first trial [samples an index and then an orientation](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2423-L2428).
An index of zero does not tell us whether the distribution consumed a
draw. And the first orientation need not win: compare the
[relative costs](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2171-L2182)
and [strict shortest-path choice](https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Fill/FillRectilinear.cpp#L2542-L2563).

[Instrument](instrument.sh) the original unit in native `Print` and its
verified prefix in the standalone WASM build. Preserve the actual sampler,
orientation expression, seed, costs and search. The [probe](draw.hpp)
compares engine states before and after the index call. Preview two values
on a copy, split into high/low words so no 64-bit precision is lost. Record
queue size, index, consumption (zero, one or unknown), first direction,
region count, both relative costs, trial count and selected direction.
The native build has no intervention. Only a separate WASM mode can
advance one draw after each index call, and only when that call selected
the sole entry without consuming a draw. Never change a seed or inject
an expected orientation.

## Collect proposed identities

From the repository root with native ARM64 Docker and BuildKit, Python
3.11+ and curl, run `sh engines/snapmaker-orca/run.sh --draw-build`
or dispatch `experiment=snapmaker-draw-build`. Verify all previous
locks. Compare the `draw-observer` and `draw.wasm` hashes and sizes on
two fresh jobs at the same SHA before considering a diagnostic lock.
No candidate execution, AppImage acquisition, lock updates or uploads.
This is not a change to a production engine or evidence of qualification.
