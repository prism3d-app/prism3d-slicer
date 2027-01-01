# Standalone native Orca on Linux

This is an **explicit native execution option** for the private Slicer SDK.
It is independent of the [browser WASM adapter](../orca-adapter/README.md).
Neither can fall back to the other. No UI, HTTP server, job store, printer,
application checkout or Extension Store is required. The package is for local
development, not a published runtime or an approved printer configuration.

## Build and install

On native Linux AMD64 or ARM64, use Bun 1.4.4, Python 3.11+ and a matching
local Docker daemon with cgroup v2 and default seccomp. The host process
needs access to `/var/run/docker.sock`; it is never passed to the engine.
Use the two matching [upstream archives](../../qualification/comparisons/native-orca/README.md#official-orca-cli-reference-for-the-22-generic-box):
the Orca 2.5.5 AppImage for your CPU and the source tarball for
`3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a`. The build verifies the exact
archive and executable identities and does not launch the AppImage.

At the repository root:

```sh
bun install --frozen-lockfile --ignore-scripts
image=$(sh engines/orca-native/build.sh /absolute/path/to/official.AppImage /absolute/path/to/source.tar.gz)
bun pm pack --ignore-scripts --filename "$PWD/target/slicer-sdk.tgz"
sh engines/orca-native/pack.sh "$PWD/target/slicer-orca-native.tgz"
```

In a separate Bun project on the same host, install the two tarballs by
absolute path (`bun add --offline --ignore-scripts ...`). Supply the local
image ID printed by the build, not a tag, registry URL or a value from a
plate. The installed adapter is imported directly; do not bundle it into
another module. The image ID, executable and adapter digests enter the
recipe. No package publishing or remote image push is part of these steps.

```ts
import { createClient } from "@prism3d/slicer";
import { openNativeOrca } from "@prism3d/slicer-orca-native";

const adapter = await openNativeOrca(imageId, AbortSignal.timeout(30_000));
const client = createClient(adapter.description, adapter.source);
```

Use the existing [SDK contract](../../docs/sdk.md#validate-slice-and-release):
describe, validate the plate with binary mesh handles, then slice with its
returned recipe. Use `AbortSignal` or the SDK `cancel` request. Cancellation
does not return a file. Await `adapter.idle()` before retrying after an abort
so Docker has finished removing the previous container. A cleanup failure
rejects `idle()` and blocks further jobs on that adapter.

## Initial scope and checks

Only Generic Marlin, 0.4 mm nozzle, 0.20 mm layers, Generic PLA and High Temp
Plate are admitted. Accept one solid, in millimetres, placed on the bed in
the 250 mm cube after its transform; at most 4,096 triangles. Arrangement,
orientation, arbitrary settings, profile scripts and multicomponent jobs
are not enabled. Use the pinned upstream preset tree and native CLI, not
the comparison's fixed-fixture runner.

One invocation gets a fresh, offline container with read-only image, a
non-root user, no capabilities, no host mounts and a private bounded
scratch volume. Limit it to two CPUs, 2 GiB memory with no swap, 64 MiB
scratch, 512 KiB per file and a fixed deadline. Only a complete CLI result
can enter the SDK's final identity and digest checks. An unavailable image
or isolation check fails closed; this does not authorize service deployment.

```sh
sh engines/orca-native/verify.sh /absolute/path/to/official.AppImage /absolute/path/to/source.tar.gz
```

The check installs both tarballs offline in an empty project and proves
missing-mesh refusal, cancellation after creation, container cleanup and
verified G-code on retry. It runs the one redistributable box on each
native CPU in CI; it does not claim parity or qualification of either build.
