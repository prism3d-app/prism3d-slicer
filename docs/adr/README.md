# Slicer architecture decisions

Record decisions about the SDK, adapters and evidence here. Read the
[design overview](../engine-architecture.md) for how they fit together.
The [architecture repository](https://github.com/prism3d-app/prism3d-architecture)
owns cross-repository views and initiatives. The host owns its
[editor and execution policy](https://github.com/prism3d-app/prism3d/blob/main/docs/adr/0034-slicing.md).
Link to those decisions rather than maintaining copies.

## Records

- [0001 Slice one immutable plate through a headless protocol](0001-headless-plate-contract.md)
- [0002 Give each slicer distribution an independent adapter identity](0002-distribution-adapters.md)
- [0003 Qualify each build against its own native reference](0003-native-reference.md)
- [0004 Keep slicing kernels upstream](0004-upstream-kernels.md)

## Maintaining a record

Use the [MADR template](template.md), based on
[Prism3D's template](https://github.com/prism3d-app/prism3d/blob/2ef91da7e769114bb3d565aa37676b7d242e2177/docs/adr/template.md).
Use `NNNN-short-title.md`, never renumber, and link the record above. Use
`SLC-NNNN` with a link when referring to this repository's records elsewhere.
Describe how to verify a decision, not the current status of every task.

Follow [Prism3D's decision lifecycle](https://github.com/prism3d-app/prism3d/blob/main/docs/adr/README.md).
Until Beta Ready ships, records remain `proposed` even after merge. Review
changes in place by pull request. Once accepted, preserve the original text.
Append amendments quoting and striking the affected sentence and giving its
replacement. Use a new number for a different decision. Acceptance of a
decision is not qualification of a build.
