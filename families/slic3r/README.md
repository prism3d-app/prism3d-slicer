# Bounded adapter output

[`export_bounded`](bounded_output.hpp) is a C++17 source helper for
[Slic3r adapters](../../docs/adr/0002-distribution-adapters.md), not a public
plate API. Run it once per synchronous, sequential export:

```cpp
using namespace prism3d::slic3r;
auto result = export_bounded(byte_limit, check_job, [&](auto write) {
    return write(header.data(), header.size()) && write(body.data(), body.size());
});
```

`check_job()` returns `std::optional<OutputError>`: no error to proceed,
`cancelled` or `access_denied` to stop. It runs before export, on each write
and before handing off the result. Pass the writer only to synchronous code;
stop on `false` and report success only after the exporter finishes. A refused
chunk discards the prefix and fails the job even if the exporter ignores it.
Only success returns a nonempty binary string. Exporter exceptions unwind
the private buffer; retry with a new invocation.

The [frozen U1 proof](../../engines/orca/browser.cpp#L67-L70) reads a file
**after** export. A production binding needs to intercept writes instead,
including [G-code emission](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode.cpp#L9161-L9169)
and [post-processing](https://github.com/OrcaSlicer/OrcaSlicer/blob/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a/src/libslic3r/GCode/GCodeProcessor.cpp#L880-L887).
No engine is wired here. This bounds payload bytes, not allocator capacity,
scratch files or time. Real bindings, worker interruption and measured
browser limits remain in [#21](https://github.com/prism3d-app/prism3d-slicer/issues/21).

Run the [native checks](tests/bounded_output_test.cpp) from the repository
root with Python 3.11+ and a C++17 `c++` compiler, without an engine build:

```sh
python3 -B -m unittest tools.ci.tests.slic3r_output_test
```
