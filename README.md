# Prism3D Slicer

Headless slicing tools for browser and server callers. This repository is the
home for the public SDK and the engine build recipes. It does not contain
a plate editor, a playground, a printer connection or a hosted service.

Read the [engine architecture](docs/engine-architecture.md) for the proposed
design and the [decision records](docs/adr/README.md) for the alternatives,
tradeoffs and checks. The [slicing initiative](https://github.com/prism3d-app/prism3d-architecture/issues/1)
connects this work to its consumers.

Compare [Today and Target](https://github.com/prism3d-app/prism3d-architecture)
and follow [ecosystem review](https://github.com/prism3d-app/prism3d-architecture/blob/main/CONTRIBUTING.md)
before changing the SDK, host or verifier contract. See the
[qualification handoff](docs/engine-architecture.md#qualification-handoff)
for the evidence required between repositories.

## What works here

The [headless browser client](docs/sdk.md) runs one disposable worker
through a host-supplied asset source. The [plate protocol](docs/plate-protocol.md)
prepares one immutable plate and checks its [recipe identity](docs/recipe-identity.md)
before execution. Run the unit tests with Bun 1.4.4. The separate Chromium
test builds a plain HTML consumer against a local package tarball and uses
a synthetic adapter, not a production engine:

```sh
bun install --frozen-lockfile --ignore-scripts
bun run check
bunx playwright install chromium
bun run test:browser
```

For engine authors, the [Slic3r adapter SDK](families/slic3r/README.md)
provides a C++17 lifecycle, host worker glue and conformance tests. Run
`sh tools/ci/verify-slic3r.sh` with native Linux AMD64 or ARM64 Docker after the frozen
Bun install to exercise the default, integer-coordinate and deliberately
faulty test ports. No engine package is installed.

The [OrcaSlicer experiment](docs/orca-wasm-smoke.md) builds the official
2.5.5 source for serial WebAssembly, runs a fixed Snapmaker U1 fixture
offline under Node, and checks the separate worker build against its
recorded digests. **This build is not qualified.** The U1 is a printer
fixture for stock OrcaSlicer, not a build of Snapmaker Orca. See the
[no-go decision](https://github.com/prism3d-app/prism3d-slicer/issues/14).
The separate [Orca plate adapter](engines/orca-adapter/README.md) targets
protocol 1. Earlier browser results used a modified kernel. Its replacement
is **blocked** pending a reviewed upstream build and new evidence.
The [kernel policy](docs/adr/0004-upstream-kernels.md) applies to all five
distributions. See the [other four integrations](docs/upstream-kernel-audit.md)
for the scope of the historical experiments.

From this directory, with Python 3.11+ and native ARM64 Docker with BuildKit:

```sh
python3 -B -m unittest discover -s tools/ci/tests -p '*_test.py'
sh tools/ci/verify-orca.sh
```

The first command needs no engine or Docker. The second fetches pinned build
inputs, runs the real smoke test without networking and checks the browser
artifacts. It does not run a browser or publish anything.

The [standalone Linux executor](engines/orca-native/README.md) is a
separate, explicit native option. It installs the SDK and adapter from
local tarballs and runs pinned stock Orca in an isolated container. It does
not require a browser, the Prism3D app, or a server job service.

The [native vs browser qualification](qualification/comparisons/README.md)
controls test the decision rules separately from the frozen proof. No
engine here is qualified for printing.

## Relationship to Prism3D

The build history comes from
[Prism3D’s original Orca proof](https://github.com/prism3d-app/prism3d/tree/e3ac339c77614f7a19626884f79b6149a4c77f83/tools/ci/orca_wasm).
The U1 manifest, profile selection, tests and attribution check come from
the same snapshot. The build uses only this checkout and verified upstream
inputs. The application owns the editor, import policy, viewport, access
control, Library and Production. Its [Chromium proof](https://github.com/prism3d-app/prism3d/blob/e3ac339c77614f7a19626884f79b6149a4c77f83/docs/development/orca-browser-proof.md)
is a consumer test, not a second UI to maintain here.

Prism3D code is licensed under [AGPL-3.0-or-later](LICENSE).
Upstream sources, build helpers, patches and profiles retain their own
licenses and notices. Review the [license inventory](docs/orca-wasm-smoke.md#license-inventory-not-redistribution-clearance)
before distributing any artifacts.
