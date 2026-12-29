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

### Consequences

Each variant needs renewed evidence. An unexplained difference or resource
failure blocks that combination, even when a related engine passes.

### Confirmation

Test known geometry, transformations and intentional discrepancies. Compare
parsed paths, extrusion, tools, temperatures, warnings and estimates. Justify
tolerances separately from timestamp normalization. Measure scratch space,
memory and time, bound output during writes, and prove cancellation and
recovery on representative workloads.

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

None.
