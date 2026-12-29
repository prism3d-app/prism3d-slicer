# Rebuild the frozen Orca 2.5.5 experiment from local sources

This is a local source-offer rehearsal for [#19](https://github.com/prism3d-app/prism3d-slicer/issues/19),
not clearance to distribute these files or binaries. The
[stock no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14) stands.

From a trusted clean checkout with Git, Python 3.11+ and native Linux ARM64
Docker with BuildKit, choose a new directory. Collection can access the network.
It uses the original `deps` stage and the recipe files from `HEAD`, not
uncommitted changes. Check needs only Git, Python and the same checkout.

```sh
python3 -B -m tools.ci.orca_offer collect target/orca-offer
python3 -B -m tools.ci.orca_offer check target/orca-offer
```

Check against the same trusted revision before building. `SHA256SUMS` alone
is not an independent trust anchor. Inside the verified directory, use the
local recipe, **not** the original networked `Dockerfile`:

```sh
cd target/orca-offer
for target in proof browser browser-fine comparison; do
  docker buildx build --platform linux/arm64 --network=none \
    --target "$target" --output type=cacheonly \
    -f engines/orca/Dockerfile.local engines/orca || exit 1
done
```

BuildKit still needs the pinned SDK image. `--network=none` isolates build
steps, not registry resolution. Use `--no-cache` for a fresh compile. These
targets check the original smoke, worker and native locks and run the native
placements. They do not run Node or a browser. For exports, replace
`--output type=cacheonly` on the worker and comparison targets with
`--output type=local,dest=...` using distinct fresh paths.
For a shorter dependency and patch check, stop at `--target configured`.
This does not build the slicer core.

The bundle keeps the original recipe and local inputs, upstream and dependency
archives including both Emscripten ports, the profile sources in `orca.tar.gz`,
the projection and patch scripts, license and selected source notices. See the
[patch rationale and license inventory](orca-wasm-smoke.md#port-review-and-patch-inventory).
The [source and license review](orca-license-review.md) lists the runtime
source archive, package-specific notices, evidence and remaining release
blockers. The pinned SDK image itself is still required. Do not publish.

## Relink the two browser variants

From the same trusted checkout, with a verified offer and a **new** output
directory outside it:

```sh
sh tools/ci/orca_relink/run.sh target/orca-offer target/orca-relink
```

This builds the local recipe with the network disabled for build steps.
The separate [collector](../tools/ci/orca_relink/stage.sh) checks the exact
Ninja link command, then stages its object files, static libraries and
embedded resources. A fresh [link stage](../tools/ci/orca_relink/Dockerfile)
uses only the pinned SDK image and each variant's kit, not the original
build tree. Both the glue and module must match the reviewed locks.
The runner intentionally fails if a toolchain or input change affects them.

`kits/stock` and `kits/fine` contain build products. Keep them local and
separate from the source offer. Each `inputs` list uses paths relative to
the kit root. `relink.sh` runs inside the SDK image from `/work/build`.
For example, the kit includes `work/prefix-st/lib/liblibnoise_static.a`
and `work/prefix-st/lib/libnlopt.a`; build replacement libraries from
the local dependency sources with the supplied flags. An intentional
replacement needs a separate output and fresh review, not edits to the
baseline locks. Inlined header changes require recompiling affected objects.
This exercise checks mechanical relinkability, not redistribution rights.

## Review an update without installing it

The [build policy](../tools/ci/candidate_review.py) exercises
[SLC-0002](adr/0002-distribution-adapters.md) and
[SLC-0003](adr/0003-native-reference.md) with independent fixture producers:

```sh
python3 -B -m unittest tools.ci.tests.orca_offer_test tools.ci.tests.candidate_review_test
```

`review_update` is an in-process preflight for a **trusted** maintainer,
not a public protocol or a verifier of untrusted attestations. Start with
the currently approved package pin and its actual rollback bytes. Take
candidate pins from independent package verification, including the full
source commit, offer and notices digests, and the native and worker artifact
digests. Bind the release, source tree, ordered patches, toolchain, flags
and adapter in the offer manifest; bind the exact target, nozzle, output,
settings, profiles, fixtures and browser matrix in the scope digest.

The source reviewer supplies the checked manifest and notice bundle and
must explicitly clear redistribution and rule out proprietary dependencies.
**The frozen experiment does not have this clearance.** Its `check` command
verifies bytes only; it cannot produce a passing review.

Each attempt requests a new native build, serial worker and any declared
threaded worker. Trusted build callbacks must compile from the checked
sources for that request, not wrap cached reports in new IDs. Each worker
and the same-run native bytes go to a trusted
[#7](https://github.com/prism3d-app/prism3d-slicer/issues/7) producer.
It must check imports and the entire requested scope before returning
a passing comparison. The policy checks identities and outcomes, not the
report contents. Only fixtures provide these callbacks today.

Any error stops review; retry starts a new run. A complete tuple of reports
is evidence for review, not promotion. The preflight never replaces the
previous package, grants access, runs a fallback or publishes anything.
