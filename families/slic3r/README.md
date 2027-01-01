# Slic3r adapter SDK

Engine authors compile [the lifecycle](adapter.hpp) with **one** pinned
distribution. Applications use the [public client](../../docs/sdk.md),
not this directory. There is no separate Slic3r runtime, universal C++ ABI
or dependency on the frozen Orca bridge. See [SLC-0002](../../docs/adr/0002-distribution-adapters.md).

## Bind one upstream

```cpp
using namespace prism3d::slic3r;
auto result = run<MyBinding>(input, output_limit, host);
// For an upstream whose vertices use a different representation:
auto other = run<OtherBinding, ToIntegerMicrons>(other_input, output_limit, host);
```

Use the first call or the second, never both for one selection.
`input` is the port's private view of the SDK-prepared plate, not an
imported document. It supplies an ordered `parts` collection. Each part
has a `Geometry geometry`: aligned float32 XYZ values, a **float count**
divisible by nine, and the protocol's 3×4 placement. The backing storage
must outlive the call. Preserve object and part identities, material
assignments, per-face data and settings in the port's input types.

The binding is default-constructible, synchronous and scoped to the call:

| Required binding | Responsibility |
| --- | --- |
| `static bool supports(input)` | Refuse any unsupported combination or semantics before native setup. Never drop a feature to make it fit. |
| `bool setup(input)` | Bind the distribution's model, verified native profiles, resolved settings, tools and plate-level state. |
| `bool begin_part(part)` | Start the appropriate object or volume. Keep face order and account for reflection when the native model requires it. |
| `bool triangle(a, b, c)` | Consume the three **already placed** points in source order. Do not apply the transform again. |
| `bool slice(check)` | Invoke the upstream print pipeline. Poll `check()` in long work and stop on any refusal. |
| `bool export_to(write)` | Stream binary chunks through the supplied writer. Include finalization in the success decision. |
| Destructor | Release native state and job-local resources even on partial setup, failure or exception. Do not throw. |

The optional second template argument is a stateless coordinate converter.
By default each point is an `std::array<double, 3>` in millimetres.
The [integer port](tests/extensions.hpp) checks range, then rounds to
signed micrometres after placement. Refuse coordinates that cannot be
represented. A converter cannot replace the lifecycle or writer.

`host.progress(percent)` receives milestones 5 (validation), 10 (setup),
30 (slice), 85 (export) and 100 (cleaned up). `host.check()` returns an
optional `OutputError` for cancellation or loss of access. The first stop
is sticky, even if the upstream ignores it. Check again after destruction
and final progress. Only a `std::string` result carries bytes; `BindingError`
and `OutputError` are refusals. Catch native exceptions at the port boundary.
Hard worker termination cannot guarantee destructors run: never depend on
them to reclaim storage outside the disposable job.

## Worker and profile boundary

Compile [worker.ts](worker.ts) into trusted host glue. Implement `Port`
with an independently selected description, verified catalog and synchronous
`run` translating the checked job into this distribution's memory layout.
Use `serve(port, message)` once per worker. The [fixture glue](tests/fixture.worker.ts)
illustrates that boundary; its buffers, method names and single-triangle
restriction are **not** a production interface.

The bridge reuses [protocol 1](../../docs/plate-protocol.md) to check selection,
capabilities, transferred mesh pins, native profile resolution and the plate
and effective-settings digests. The public client already checked the sparse
override digest; those edits are not resent. Pass `job.maxOutputBytes` to
the bounded writer. Map progress and safe diagnostics to `emit`, and return
only a failure or final bytes and estimates. The bridge copies, hashes and
transfers the completed artifact. The client checks it independently.

This is not a sandbox. Host authorization, verification of the actual
module, catalog and inherited preset bytes, approved imports, scratch and
memory limits, and termination on cancellation or expiry remain mandatory.
Never load package JavaScript. Nothing here widens `serial-v1` or `slice-v1`.

## Run conformance

From the repository root, use Bun 1.4.4, Python 3.11+, a C++17 compiler
and native Linux AMD64 or ARM64 Docker with BuildKit:

```sh
bun install --frozen-lockfile --ignore-scripts
bun run check
python3 -B -m unittest tools.ci.tests.slic3r_output_test
sh tools/ci/verify-slic3r.sh
```

For a new port, call `testing::conformance<Binding, Coordinates>` from
[conformance.hpp](conformance.hpp) with a deterministic plate, unsupported
input, exact expected length, cleanup predicate and independent output
check. See [the native suite](tests/conformance.cpp). Test the port's own
capabilities, profile collisions, transfer layout and format through the
same client as [the browser suite](tests/browser.mjs).

The [fixture recipe](tests/Dockerfile) builds a separate module per port
without networked build steps. The Emscripten 6.0.10 index selects the
original [#19 ARM64 compiler](../../docs/orca-source-offer.md) or its
AMD64 sibling. Both native builds must produce the same reviewed wasm32
bytes for each port. Do not repin per CPU to make a mismatch pass.
The host checks [artifact pins](tests/artifacts.json) and permits only
`fixture.progress`. Chromium runs offline. The two synthetic U1 ports
share preset names but inherit different spacing. The output is three
little-endian signed 32-bit integers: left and right X bounds and spacing
in micrometres. Both must produce `28250, 30250` for the transformed
triangle. A deliberately faulty port produces `28, 30` instead; the suite
must detect that exact error, not just any failure.

The same offline suite checks [independent recipe identities](https://github.com/prism3d-app/prism3d-slicer/issues/25).
The ports also share a display label, release, package version and catalog
version. Fresh SDK clients reopen serialized recipes against exact assets,
refuse a missing selection or a changed distribution, build or catalog, and
reject a sibling catalog even with the same preset names. Replacing the default
port's module and then its inherited spacing creates new recipes; the sibling
reopens with the same selection, recipe and bytes both when alone and after
replacement. The asset slots exist only in the test page; this is not package
installation, persistence, rollback or revocation conformance.

These in-repository test sources are covered by the repository license.
No actual engine, printer profiles or printable artifacts are included.
Keep generated modules local. Verify real builds separately under
[SLC-0003](../../docs/adr/0003-native-reference.md), including notice,
source-offer and import review. Lifecycle conformance is not qualification.

## Bounded adapter output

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
