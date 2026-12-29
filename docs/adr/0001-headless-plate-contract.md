# Slice one immutable plate through a headless protocol

- Status: proposed
- Deciders: coffeehorn
- Date: 2026-12-29

## Context and Problem Statement

How can a host use interchangeable slicers without passing its editor,
session or credentials into the engine?

## Decision Drivers

- Different plates in a project can target different engines.
- Cancelling a job must not lose edits or invalidate another plate's result.

## Considered Options

- A versioned protocol for one prepared plate
- Bind each engine directly to the editor's document

## Decision Outcome

Choose a versioned protocol for one prepared plate. The caller schedules
plates and owns the editable document. The SDK describes capabilities,
validates a snapshot and returns a complete artifact or a typed failure.
Use bounded handles for binary data and identify each invocation separately.

Expose lightweight descriptions without starting engines. Resolve the
selected build and required profile data on first use. The caller supplies
verified assets and controls access. Neither personal preferences nor a
specific distribution channel belong in the SDK.

### Consequences

Callers can use the same protocol without a workshop or Store account.
Adapters must explicitly report unsupported inputs, and protocol changes
require compatibility tests.

### Confirmation

Exercise a non-Slic3r test adapter outside Prism3D. List two engines without
loading either. Use only one, cancel, reject its late reply and complete a
new invocation. Verify no unrequested asset load or model upload.

## Pros and Cons of the Options

### A versioned protocol for one prepared plate

Keeps execution disposable but requires explicit input and output ownership.

### Bind each engine directly to the editor's document

Avoids a conversion step but couples the engine to mutable application state.

## More Information

[Protocol 1 messages](../plate-protocol.md),
[host contract](https://github.com/prism3d-app/prism3d/blob/main/docs/adr/0037-slicing-sdk.md)
and [standalone consumer](https://github.com/prism3d-app/prism3d-slicer/issues/18).

## Amendments

None.
