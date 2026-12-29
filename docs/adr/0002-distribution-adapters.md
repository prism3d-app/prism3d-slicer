# Give each slicer distribution an independent adapter identity

- Status: proposed
- Deciders: coffeehorn
- Date: 2026-12-29

## Context and Problem Statement

Stock OrcaSlicer and Snapmaker Orca can both target the U1. How do we
reuse code without silently changing the engine behind a saved recipe?

## Decision Drivers

- A shared printer or preset name does not guarantee matching semantics.
- A build variant, upstream release and profile catalog can change separately.

## Considered Options

- Identify each distribution and share compatible adapter helpers
- Select one adapter and release stream per slicer family

## Decision Outcome

Identify the independently maintained distribution, not its ancestry or
printer brand. Compile its adapter against the pinned upstream revision.
Share tested helpers, not a universal C++ ABI. A data-only preset pack
does not create an engine. A runtime variant changes the build identity,
not the distribution.

Keep protocol, distribution and source, build digest and resolved profile
pins distinct. Never silently substitute another distribution on reopen.

### Consequences

Two distributions can coexist and update independently. Each needs its own
source, license review and [qualification evidence](0003-native-reference.md).

### Confirmation

Use a U1 fixture and colliding version and preset names. Reject mismatched
catalogs. Withdraw one distribution and verify the other's recipe still
resolves. A deliberate switch must create a new recipe.

## Pros and Cons of the Options

### Identify each distribution and share compatible adapter helpers

Preserves release independence at the cost of separate build matrices.

### Select one adapter and release stream per slicer family

Reduces package count but loses the identity of vendor-specific behavior.

## More Information

[Plate contract](0001-headless-plate-contract.md) and
[manufacturer support](https://github.com/prism3d-app/prism3d-slicer/issues/25).

## Amendments

None.
