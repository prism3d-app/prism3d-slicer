# Keep slicing kernels upstream

- Status: proposed
- Deciders: coffeehorn
- Date: 2026-12-31

## Context and Problem Statement

How can an SDK consumer know which engine actually generated a plate?
Several experimental builds changed the very behavior the native comparison
was intended to test. An unchanged source directory alone does not rule out
compiling a replacement implementation.

## Decision Drivers

- [Beta acceptance](https://github.com/prism3d-app/prism3d-slicer/issues/5)
  requires pinned official inputs, not maintained downstream forks.
- A matching export is not evidence of fidelity when both paths have been
  changed to make them agree.

## Considered Options

- Integrate upstream and make engine changes upstream only
- Carry per-release fixes for parity, performance and resource use

## Decision Outcome

Use the first option for OrcaSlicer, PrusaSlicer, Snapmaker Orca, Bambu
Studio and ELEGOO Slicer. The adapter may select supported features,
resolve native presets, supply models and settings, invoke the engine,
bound host I/O, deliver diagnostics and clean up. Do not substitute kernel
code, alter arithmetic, change algorithms or storage, suppress warnings or
tune compilation per unit to reproduce an export. This includes generated
sources, shims, instrumentation, link overrides and inherited patches.

Only allow a minimal reviewed **WASM compatibility** exception when the
target cannot compile or execute correctly without it. Record the exact
input, failing target and cause, scope, check and condition for removal.
Do not apply the exception to a native reference. Use host-side measurements.
If a defect, performance limit or disagreement remains, preserve the
failure, take the fix upstream, then adopt a reviewed upstream revision.
No locally carried backport. The frozen U1 experiment stays historical.

### Consequences

Some previous demonstrations are no longer available as current builds.
Their results and locks cannot be transferred to a new candidate. A
compile-only control is not slicing evidence. Keep unsupported combinations
blocked under [SLC-0003](0003-native-reference.md).

### Confirmation

Review the actual compilation inputs, including transitive build steps,
against immutable upstream archives. Mount kernel sources read-only.
Restrict generated replacements to the reviewed exception list. Test
source drift, stale artifacts and retired entry points in CI. Compare
independent native and browser results without changing either to fit the
other. Review exceptions again on every upstream or toolchain change.

## Pros and Cons of the Options

### Integrate upstream and make engine changes upstream only

Preserves distribution identity and makes upgrades smaller. A missing
upstream capability can block an integration.

### Carry per-release fixes for parity, performance and resource use

Can improve individual workloads but creates multiple downstream engines
and makes a matching comparison ambiguous.

## More Information

[Adapter boundary](0002-distribution-adapters.md) ·
[Target architecture](https://github.com/prism3d-app/prism3d-architecture/blob/main/docs/diagrams/adapters.md) ·
[Orca inventory](../../engines/orca-adapter/README.md) ·
[Other distribution audit](../upstream-kernel-audit.md)

## Amendments

None.
