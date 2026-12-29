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

- Identify each distribution and share an adapter SDK
- Share utilities but let each port assemble its own lifecycle
- Select one adapter and release stream per slicer family

## Decision Outcome

Identify the independently maintained distribution, not its ancestry or
printer brand. Compile its adapter against the pinned upstream revision.
Share source, not a universal C++ ABI. A data-only preset pack
does not create an engine. A runtime variant changes the build identity,
not the distribution.

Keep protocol, distribution and source, build digest and resolved profile
pins distinct. Never silently substitute another distribution on reopen.

Applications use the engine-neutral [plate contract](0001-headless-plate-contract.md).
Slic3r-family extensions use a separate adapter SDK at build time. It
owns the default validation, setup, slicing, export and cleanup sequence.
Require bindings to the upstream model, native settings and output APIs.
Document which defaults an extension can override. Share mesh conversion,
profile resource handling and diagnostics only where semantics agree.
An override cannot skip resource limits, cancellation or cleanup.
Other engine families can implement the public protocol directly.

### Consequences

Two distributions can coexist and update independently. Each needs its own
source, license review and [qualification evidence](0003-native-reference.md).

### Confirmation

Exercise the shared conformance suite with a minimal extension, an override
and an intentionally faulty implementation. Check refusals, bounded output,
cancellation, cleanup and retry. Run the suite on each real adapter, then
qualify each candidate independently. A passing lifecycle test does not
establish native toolpath equivalence.

Use a U1 fixture and colliding version and preset names. Reject mismatched
catalogs. Withdraw one distribution and verify the other's recipe still
resolves. A deliberate switch must create a new recipe.

## Pros and Cons of the Options

### Identify each distribution and share an adapter SDK

Preserves release independence at the cost of separate build matrices.

### Share utilities but let each port assemble its own lifecycle

Allows local variation but duplicates control flow and makes it easier for
an export error or cancellation to bypass cleanup in one adapter.

### Select one adapter and release stream per slicer family

Reduces package count but loses the identity of vendor-specific behavior.

## More Information

[Plate contract](0001-headless-plate-contract.md) and
[manufacturer support](https://github.com/prism3d-app/prism3d-slicer/issues/25).

## Amendments

None.
