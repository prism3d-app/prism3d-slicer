# Prism3D Slicer

Headless slicing tools for browser applications. This repository is the
home for the public SDK and the engine build recipes. It does not contain
a plate editor, a playground, a printer connection or a hosted service.

## What works here

The [OrcaSlicer experiment](docs/orca-wasm-smoke.md) builds the official
2.5.5 source for serial WebAssembly, runs a fixed Snapmaker U1 fixture
offline under Node, and checks the separate worker build against its
recorded digests. It does not produce a qualified engine package. The
public SDK, Bambu Studio and PrusaSlicer adapters are still planned.

From this directory, with Python 3.11+ and native ARM64 Docker with BuildKit:

```sh
python3 -B -m unittest discover -s tools/ci/tests -p '*_test.py'
sh tools/ci/verify-orca.sh
```

The first command needs no engine or Docker. The second fetches pinned build
inputs, runs the real smoke test without networking and checks the browser
artifacts. It does not run a browser or publish anything.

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
