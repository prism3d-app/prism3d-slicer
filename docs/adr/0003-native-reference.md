# Qualify each build against its own native reference

- Status: proposed
- Deciders: coffeehorn
- Date: 2026-12-29

## Context and Problem Statement

The stock Orca U1 experiment produced real G-code, yet commands diverged
on six layers and larger jobs timed out. What evidence permits a host to
advertise a supported combination?

## Decision Drivers

- A reproducible artifact can still produce incorrect toolpaths.
- Distributions can intentionally differ. A trusted package is not proof
  that it honors a printer's settings.

## Considered Options

- Compare each candidate with a matching independent native execution path
- Treat a successful smoke test and matching artifact digests as sufficient

## Decision Outcome

Use an independent native path from the same distribution, source revision
and effective profiles. Cross-check any shared configuration helper against
upstream export. Record toolchain, patches, inputs and comparison evidence
for the exact build, runtime, printer, nozzle, profile set and output format.
The reference is test infrastructure, not a server executor.

Require [both native Linux architectures](../../qualification/comparisons/README.md#combine-native-evidence)
for every Beta distribution: stock OrcaSlicer, Snapmaker Orca, ELEGOO Slicer,
Bambu Studio and PrusaSlicer. Compare the **same** reviewed WASM and worker
on ARM64 and AMD64. Pin the independent native executables and build
recipes per architecture. Run the same fixtures through the headless API
and require the same semantics and original resource budgets on both.
Two fresh, independent clean builds **on each architecture** must reproduce
the reviewed artifacts. Repeated exports do not establish reproducibility.

### Consequences

Each variant needs renewed evidence. An unexplained difference or resource
failure blocks that combination, even when a related engine passes.
Missing, reused or translated runs are a no-go. A match is evidence for
review, not permission to enable, sign or distribute an engine.

### Confirmation

Test known geometry, transformations and intentional discrepancies. Compare
parsed paths, extrusion, tools, temperatures, warnings and estimates. Justify
tolerances separately from timestamp normalization. Measure scratch space,
memory and time, bound output during writes, and prove cancellation and
recovery on representative workloads.
Check the [aggregation controls](../../tools/ci/tests/qualification_architectures_test.py)
against mixed scopes, changed artifacts, reused hosts and failed comparisons.
Keep the [historical harness](https://github.com/prism3d-app/prism3d-architecture/blob/main/docs/diagrams/experiment.md)
separate from [qualification](https://github.com/prism3d-app/prism3d-architecture/blob/main/docs/diagrams/qualification.md).

## Pros and Cons of the Options

### Compare each candidate with a matching independent native execution path

Detects adapter drift, but requires maintaining reference builds and fixtures.

### Treat a successful smoke test and matching artifact digests as sufficient

Cheap to repeat, but proves neither semantic parity nor safe resource bounds.

## More Information

[Stock U1 no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14#issuecomment-8193476459),
[comparison](https://github.com/prism3d-app/prism3d-slicer/issues/20) and
[resource budgets](https://github.com/prism3d-app/prism3d-slicer/issues/21).

## Amendments

### Operational CI does not change acceptance

The [CI split](../ci.md#native-engine-checks) changes when checks run, not
what qualifies a build. Static, unit and synthetic checks exercise shared
behavior. The pinned Orca browser smoke checks one real export, refusal
and retry through the packed public SDK. Agreement between repeated runs
and CPUs is repeatability of the same browser path, not agreement with an
independent native reference. The manual full matrix retains its old
comparisons and fails on mismatches, but does not supply independent
evidence for the exact candidate scope. Separate build-only replays check
identities, not toolpaths.

[#7](https://github.com/prism3d-app/prism3d-slicer/issues/7) still requires
exact-scope comparison against independent matching native execution, with
upstream settings verification, measured resource evidence under the original
limits, and the clean-build and dual-native evidence above. Its negative
fixtures must still reproduce and reject the old stock result.
[#22](https://github.com/prism3d-app/prism3d-slicer/issues/22) still requires
the U1 regression and a changed target, translation, multiple materials,
cancellation and unsupported-input checks. The exact replacement needs a
go/no-go explaining and testing the six-layer differences at both placements
and demonstrating bounded handling of both nine-knurl workloads, with explicit
refusal outside measured limits. The historical U1 no-go and frozen proof
remain unchanged.

[#5](https://github.com/prism3d-app/prism3d-slicer/issues/5) still requires all
five independently qualified packages through the public SDK in a clean
standalone consumer and the same package digests in Workspace and Workshop.
This record remains proposed; the CI split does not authorize merge,
publication or enablement.
