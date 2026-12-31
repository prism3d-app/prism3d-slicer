# Arachne: borrow junctions when connecting paths

> **Historical experiment.** The commands and CI jobs below are retired.
> `7e49db8` was the last revision with this experiment. These results are
> not evidence for current builds.

The [hosted `--history` replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52686915292)
spent 60.135 s of a 188.793 s compact slice in `generateToolpaths`.
That's inside the 144.884 s perimeter loop, **after** reusing 6,291
Voronoi diagrams. This [#21](https://github.com/prism3d-app/prism3d-slicer/issues/21)
experiment targets work that remains on both hits and misses.

## Change

In [Orca 2.5.5 `connectJunctions`](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/Arachne/SkeletalTrapezoidation.cpp#L1952-L2072),
each quad copies both peak vectors and up to two adjacent vectors,
trims overlapping ends, reserves and appends, then reads the result
backwards. The [patch](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/paths/paths.patch) uses a [view](junction_view.hpp)
of each peak prefix and optional adjacent vector. The same `<=` rule
removes only a contiguous suffix; the adjacent junction wins ties.
No ordering assumption, reversal, rounding or geometry change.

`generateSegments` owns the vectors through `edge_junctions` until
`connectJunctions` returns. Reallocating that outer vector moves the
shared pointers, not their pointees. The loop doesn't edit the junctions;
`addToolpathSegment` copies from const references into separate output.
The views die every iteration. Revisit this patch if upstream changes
ownership, mutates the inputs, connects more than one adjacent edge
per side or stops making these copies. Do not reuse generated paths
between wall passes: bead limits and transitions can differ.

## Browser experiment

```sh
python3 -B -m unittest tools.ci.tests.orca_paths_test
bun test qualification/resources tools/ci/tests/engine-replay.test.js
sh qualification/resources/run.sh --paths-build
```

Use the [native ARM64 prerequisites](../README.md#run) or dispatch
[`orca-paths-build`](../../../docs/ci.md#on-demand-engine-replays).
The [build](https://github.com/prism3d-app/prism3d-slicer/blob/7e49db848a368215da8c3c1420199f265ba12d2c/qualification/resources/paths/Dockerfile) verifies the compact history worker, patch
order, exact source, header and diff before relinking. It prints two
proposed hashes, never writes a lock and never runs the new worker.
The [diagnostic lock](paths.sha256) matches both [ARM64 build A](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52753184158/job/163275019683)
and [ARM64 build B](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52753194154/job/163275053136)
at `8463d4d9c32d6ffa7f0002267e9a1f5d214372b7`. The glue matches
[history](../history/history.sha256); the Wasm differs. These builds
establish artifact identities only, not performance or output agreement.
For any update, review independent builds of the same commit again.

Run `sh qualification/resources/run.sh --paths` or dispatch `orca-paths`.
It checks both artifacts, rejects unchanged Wasm, then runs `history` and `paths`
in separate offline Chromium containers. Require both `closed` records
and exit 0. Both arms inherit the [compact checks](../history/README.md#what-must-pass):
the same 700-layer native export (149,463,694 bytes; only the generator
timestamp normalized), 12,591 wall calls, 6,300 builds and 6,291 hits,
15,003,316 moves and timing CRC-32 `668586106`, the 2,047 MiB linked
maximum, refusals including both one-byte-short full jobs, cancellation,
zero bytes on failure and exact-budget native recovery pairs.

The runner prints each arm's JSON lines after that container exits. Only
after both succeed, the [comparison](compare.mjs) reconciles each `costs`
event with its first successful nine-knurl job. It checks the same browser
version and normalized export digest across the pair. Read the final
`paths-comparison` event: `historyMs` and `pathsMs` show path generation,
slice including export, page elapsed and container CPU time. `changePercent`
is `100 × (candidate - control) / control` for each duration; **negative
means less time**. Report slowdowns too. Inspect the other
[intervals and CPU deltas](../history/README.md#where-did-the-time-go),
capacity and cgroup peaks across repeated runs. The
900 s diagnostic deadline doesn't replace either frozen 60 s test.
No SDK change, browser speed claim, qualification or enablement.

## Local section measurement

[sections.cpp](sections.cpp) exercises the actual upstream
`SkeletalTrapezoidation` with nine separate 112-point XY rings from the
knurl construction, one and two walls for 699 layers, one for the last.
It uses explicit synthetic beading parameters, **not** prepared slices
or resolved U1 presets. It times only `generateToolpaths` and counts
linked scalar `operator new` calls in that interval, not all allocations,
memory usage or Wasm instructions. Construction, output and teardown
are outside the interval. The dump includes every inset, line, odd and
closed flag, point, width and perimeter index in order, before stitching.

One control-then-candidate run on a shared Linux x86-64 runner:

| Section result | Compact history code | With junction views |
| --- | ---: | ---: |
| `generateToolpaths` calls | 12,591 | 12,591 |
| Exact diagram hits | 6,291 | 6,291 |
| Scalar `new` calls in path generation | 562,010,819 | 408,425,801 |
| Accumulated path generation wall time | 54.1451 s | 52.2639 s |

The view avoided **153,585,018 calls (27.3%)** in this harness. `cmp`
found no difference in the 3,346,232,473-byte dumps, SHA-256
`47e4eb510d3685c82ff71a3f2c9a4574ed5efccc0ce581051e8dce20cf0efe4f`.
One pair cannot isolate timing noise. These are native *section* results,
not stock worker timings, G-code comparisons or evidence of browser support.

To reproduce on Linux x86-64, use a fresh directory outside Git with the
verified [Orca archive](../../../engines/orca/Dockerfile) extracted as
`orca/` (strip the top directory) and `r` set to this checkout's absolute
`qualification/resources` path. The local run used Debian 12, GCC 12.2,
Boost 1.74, Eigen 3.4, TBB 2021.8 and CGAL 5.5 with development headers
including cereal, GMP and MPFR. Allow about 7 GB for both text dumps.
Only the Emscripten hooks are stubbed; the benchmark uses its own clock.

```sh
set -eu
s=orca/src/libslic3r
a=$s/Arachne
sed -E 's/@(BBL_INTERNAL_TESTING|ORCA_CHECK_GCODE_PLACEHOLDERS)@/0/g' \
    "$s/libslic3r_version.h.in" > libslic3r_version.h
printf '%s\n' '#pragma once' '#define EMSCRIPTEN_KEEPALIVE' \
    '#define EM_ASM(...) ((void)0)' 'inline double emscripten_get_now() { return 0; }' > emscripten.h
cp "$r/phases/meter.hpp" "$s/"
cp "$r/reuse/diagram.hpp" "$r/paths/junction_view.hpp" "$a/"
git apply --unidiff-zero --include='*SkeletalTrapezoidation.cpp' "$r/phases/meter.patch"
git apply --unidiff-zero "$r/reuse/reuse.patch"
cp "$a/SkeletalTrapezoidation.cpp" base.cpp
git apply --unidiff-zero "$r/paths/paths.patch"
g++ -std=c++17 -O2 -DNDEBUG -DBOOST_LOG_DYN_LINK -ffunction-sections -fdata-sections \
    -I. -I/usr/include/eigen3 -Iorca/src -Iorca/deps_src -I"$a" -c \
    base.cpp "$a"/SkeletalTrapezoidation*.cpp "$a"/BeadingStrategy/*.cpp \
    "$a/utils/ExtrusionLine.cpp" "$s/Geometry/Voronoi.cpp" "$s"/Geometry/VoronoiUtils*.cpp \
    "$s/Geometry.cpp" "$s/libslic3r.cpp" "$s/Point.cpp" "$s/Line.cpp" \
    "$s/MultiPoint.cpp" "$s/Polygon.cpp" "$r/paths/sections.cpp"
for arm in base SkeletalTrapezoidation; do
    g++ -Wl,--gc-sections,--wrap=_Znwm "$arm.o" sections.o libslic3r.o Geometry.o \
        *Strategy*.o Voronoi*.o Point.o Line.o MultiPoint.o Polygon.o ExtrusionLine.o \
        SkeletalTrapezoidationGraph.o -lboost_log -lboost_thread -ltbbmalloc -ltbb -lgmp -lmpfr -o "$arm"
    "./$arm" > "$arm.txt"
done
cmp base.txt SkeletalTrapezoidation.txt
sha256sum base.txt SkeletalTrapezoidation.txt
```
