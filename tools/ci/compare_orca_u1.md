# Diagnose the stock Orca 2.5.5 U1 box

Use two **saved G-code files** from the same placement in the
[original comparison](https://github.com/prism3d-app/prism3d/blob/a1c0f38856f0b2040f0ad836c25cec68a84881ea/docs/development/orca-u1-comparison.md).
Supply the independent Linux arm64 export first and the worker export
second. `original` is the STL; `moved` is the prepared 3MF translated
+30 mm in X. Do not substitute the Node smoke test, another distribution
or a second worker run. Keep the files local; never print them.

```sh
python3 -B tools/ci/compare_orca_u1.py original native/original.gcode worker/original.gcode
python3 -B tools/ci/compare_orca_u1.py moved native/moved.gcode worker/moved.gcode
python3 -B -m unittest discover -s tools/ci/tests -p '*_test.py'
```

The tool reads files only. Exit **1** means `blocked` (JSON on stdout),
**2** means missing or invalid input (diagnostic on stderr), and **0**
means `match` for this comparison only. Check each exit separately.
An unchanged copy of a pinned native file is a positive control, not
evidence of a WASM run.

## Read the report

- `first` compares the **entire** ordered executable stream, including
  startup and shutdown. `index` is zero-based; source lines and layers are
  one-based, with layer 0 before the first `;LAYER_CHANGE`. No numeric
  tolerance, sorting or macro expansion. As in the
  [proof](https://github.com/prism3d-app/prism3d/blob/a1c0f38856f0b2040f0ad836c25cec68a84881ea/e2e/apps/slicer/orca/comparison.proof.ts),
  command SHA-256 covers LF-joined nonempty commands without semicolon
  comments or surrounding spaces/tabs. The selected native digest is
  mandatory. The two historical worker digests identify **failures**.
- `firstPath` independently aligns only layer `G1` records with explicit
  XYZ words. Use the source lines, last `;TYPE:` label and next spatial
  commands to inspect the approach and direction. A feed-only change
  need not change this sequence. This is not a reconstruction of modal
  positions, firmware behavior or the upstream path-selection algorithm.
- `layers` includes changed commands (even non-motion) and inherited feed
  changes. As in [deposition.ts](https://github.com/prism3d-app/prism3d/blob/a1c0f38856f0b2040f0ad836c25cec68a84881ea/e2e/apps/slicer/orca/deposition.ts),
  align **all** `G1` records by ordinal within each layer through EOF,
  including travel, wipes, retractions and feed-only records. `xyz` and
  `e` count differing explicit coordinates and relative extrusion values
  among paired records. `maxFeedDelta` is the largest absolute difference
  in modal feed (mm/min); `countDelta` is WASM minus native. Insertions
  can shift the remaining pairs. These are not nearest-path distances.
- Both effective configurations must match the proof's LF-joined config
  digest. The tool checks the recorded estimates, 15 layer markers,
  initial heights, resets, counters and positive XY extrusion. It also
  compares comments and their command positions, normalizing only the
  generated date/time in the header. Metadata alone can block a match.

## Historical refusal

[Issue #14](https://github.com/prism3d-app/prism3d-slicer/issues/14#issuecomment-8193476459)
records command **107**, `G1 F2719` versus `G1 F2720`, for both placements.
The proof reports 1,252 layer `G1` records per export, differences on
layers **1, 2, 3, 11, 12, 13**, and a peak of **4 mm/min**. On the
original box the layer-1 bottom surface starts at (41.993, 28.921)
versus (41.079, 28.007) and the first diagonal reverses. Compare the
full report with the linked table; none of these changes is allowed.

The parser tests use reduced synthetic controls, not those four exports.
See the [separate source experiment](compare_orca_u1_trace/direction.md)
for fresh paired runs, the singleton draw that changes path direction and
the downstream cooling adjustment. A [separate WASM candidate](compare_orca_u1_candidate/results.md)
matches both native boxes but still fails a rotated multi-region fixture.
[#20](https://github.com/prism3d-app/prism3d-slicer/issues/20)
still needs the upstream CLI settings cross-check and independent semantic
checks including warnings. A match does not qualify an engine.
