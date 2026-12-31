# Bambu Studio source core: factory presets through sliced 3MF

**Historical only.** Commands and build files below refer to
[the retired source experiment](https://github.com/prism3d-app/prism3d-slicer/tree/7e49db848a368215da8c3c1420199f265ba12d2c/engines/bambu-studio/core),
not the [current release control](../README.md).

**No-go for printing or qualification.** The headless ARM64 executable runs
the official v02.09.02.65 print scheduler and archive writer with the
[adaptations below](#headless-build-boundary). It writes three local
archives from factory selections. The H3C pair differs from the
[verified amd64 release](../README.md) in travel and temperature commands.
Both H3C paths still log `Invalid T command (T65535)`. Neither replay
matches the factory settings on every key.

From the repository root with native ARM64 Docker, BuildKit and curl:

```sh
sh engines/bambu-studio/run.sh --core
```

For the end-to-end comparison, use `sh engines/bambu-studio/run.sh --compare`
**instead** after the [Bun install](../README.md#reproduce). This includes
the source build, then runs the control and factory inputs under amd64
translation. Neither command accepts a model, project or settings file.
Success reproduces the findings below. No server, device, app launch, plugin
or upload.

## What ran from source

1. Build (`Dockerfile`) the same [official source][source] as the control.
   The sorted SHA-256 inventory of 2,872 BBL JSON files (including the
   index), four flush inputs and four info files matches the AppImage
   before staging the CLI's `machine_full` and `process_full` files.
2. [Load](probe.cpp) the entire BBL `02.09.00.89` catalog with
   `PresetBundle::load_vendor_configs_from_json`, `LoadSystem` and
   substitutions disabled. The [active loader][loader] resolves parents
   and includes, comparing fragments with internal defaults. It returned
   **2,576 presets, zero substitutions**. Require exact system selections,
   vendor, model ID and compatibility. Use the machine's own defaults;
   add only the H3C Matte leaf for the second slot.
3. Let `NozzleInventory::select_printer` resolve the rack from the
   factory preset without history, project or device data. Set Textured
   PEI and opaque black/white. Use [full_config(false)][full] to retain
   variant vectors, not just one value per filament. Compute the matrix
   using the [release calculation][purge] restricted to one physical
   extruder, no support material. The manufacturer's `get_index_for_extruder`,
   `get_min_flush_volumes` and `FlushVolCalculator` give **900 mm³**
   black Basic → white Matte and **90 mm³** in reverse. Both CLI exports
   independently agree. No physical consumption or AMS assignment inferred.
4. Check `DynamicPrintConfig::validate(true)`. Reject a zero layer height,
   require the native compatibility predicate to refuse P1S process and PLA
   on H3C, and throw through the real `slice_mesh_ex` cancellation callback.
5. [Build a Model](mesh.cpp) per selection. Add `its_make_cube(8,8,1)` as
   one volume per object, not imported STLs. Translate the vertices by
   (124,128,0) and, for the pair, (142,128,0) mm before adding the object,
   like the release's placed meshes. Check the one-based part assignments
   through `ModelVolume::extruder_id` and `region_config_from_model_volume`.
   Use the [static PrintObject helpers][grid] for slicing parameters and the
   height profile, then `generate_object_layers`. The five 0.2 mm intervals
   come from the preset and object height, not hard-coded slicing planes.
6. Call the internal [slice_volumes_inner][planes] on each whole-height
   region, including the real volume transform and regular-mode selection.
   Require a positive, hole-free 64 mm² contour at the exact expected bounds
   on every plane. Use [elephant-foot compensation][foot] on the first
   surface (0.15 mm). The neighboring slices are uncompensated.
7. Reproduce the [one-region flow setup][region] for these explicit widths
   and one nozzle diameter. Call `Flow::new_from_config_width` and
   `PerimeterGenerator::process_classic` on each layer. Require closed-loop
   entities and no gap fill. Preserve this independent geometry control.
8. [Slice the same model](slice.cpp). Check the build volume and all
   printable instances, apply the plate-zero origin and index and use the
   [CLI rack convention][rack] on a **copy** of the H3C config. For each
   selection a separate `Print` with an exclusion rectangle inside the
   first box must fail `validate` with a layered-print collision. Never
   process that altered bed. Require the original to pass without warnings.
9. Follow [the CLI][process] for BBL mode, brim inputs, `Print::process`
   and `Print::export_gcode`, without a thumbnail callback. Check conflicts,
   completion, moves, outside and material flags. No cache, arrangement,
   preview, post-processing scripts or `no_check` override.
10. Bind the [plate fields][plate] and [first-layer bounds][bounds] to
    `PlateData` and `StoreParams` from the actual model, processor, printer
    descriptor and print statistics. Use `PlateData::parse_filament_info`
    and [store_bbs_3mf][store], including the model, G-code and sequence.
    Use the processor's `initial_layer_time`, not the CLI's unreliable
    calibration value. Value-initialize the tower record: only its bounds,
    ID and name are supplied, not a measured area. Do not compare these
    fields as estimates.

| Printer, 0.4 mm | Machine | 0.20 mm Standard | Basic PLA | Matte PLA |
| --- | --- | --- | --- | --- |
| P1S (C12) | GM014 | GP004 (X1C) | GFSA00_34 / GFA00 | — |
| H3C (N10) | GM060 | GP259 | GFSA00_44 / GFA00 | GFSA01_39 / GFA01 |

## Independent replay and differences

### Source repeatability

Use `sh engines/bambu-studio/run.sh --core` locally or dispatch only the
native ARM64 source check with `gh workflow run engine-replay.yml --ref main -f experiment=bambu-core`.
This path needs neither the AppImage nor translation. `bambu` runs the
same check **before** the release comparison; `bambu-release` still tests
the original CLI inputs on amd64. None substitutes for another.

[Job 163273123431](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52752623109/job/163273123431)
verified one source launch (`4da74928…` pair) before the release refused.
Build once and [launch](verify.py) the same verified `factory` executable
three times serially, each with the existing writer position initialization.
Each process reloads the presets, builds fresh models, and processes P1S,
H3C single and H3C pair in order. These are fresh processes in one sandbox,
not separate builds. Remove the checked JSON, G-code and 3MF outputs
between launches so missing writes cannot reuse the previous sample.
Check the exact normalized diagnostics, including both `T65535` errors,
and combined settings and wall digest `9a8fc25c…` on **every** launch.
Each case must independently pass all the checks below, including its own
complete command pin.

Record `archiveSha256` for the exact ZIP, `gcodeSha256` for **all** G-code
bytes including comments, `projectSha256` for the embedded project settings
and `membersSha256` for the sorted member-name to SHA-256 map. Compare
every decompressed member with launch 1, not ZIP packing, order or times.
Only two kinds of values are masked in this comparison:

- In `Metadata/model_settings.config`, require a distinct UUIDv4 on each
  normal part. Mask only those values, not part IDs, transforms, assembly
  references or 3D model UUIDs. The [writer][part] calls the upstream
  [random generator][guid] for each fresh model.
- In `3D/3dmodel.model`, require one equal pair of valid creation and
  modification dates, then mask only their date strings. The [writer][date]
  uses the current UTC day. Do not strip any G-code comments or metadata.

Any failed check or other member drift stops the series. Only after all
three agree does stdout carry one unchanged factory JSON for `--compare`.
The member checks detect **between-launch** drift, not a reviewed golden
archive. Matching them would not establish byte-identical ZIPs, correct
physical coordinates, release parity or qualification.

### Observer digest proposal

[Job 163322776892](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52767278864/job/163322776892)
at `86898f9` reproduced the writer-seeded source pair in three processes.
Ordered commands (`4da74928…`), whole G-code (`5ce85d84…`), project
settings (`b09821a2…`) and compared members (`a2f59cb8…`) agreed.
Raw ZIP digests did not. This establishes a repeatable control for that
run, not a deterministic manufacturer release.

To collect the next build identity, run `bambu-core` twice on fresh ARM64
runners at the **same commit**. Only after the original pinned build,
transition controls and all three source launches pass does `--core`
reconfigure the temporary build tree for a second ELF. It prints a
**proposed**, not trusted, SHA-256 for `build/observer` on stderr and
rechecks `build/factory`. Neither the observer nor a generated lock leaves
the sandbox. Compare both digests before proposing a reviewed pin.
`--compare` and the release-only run do not build this observer.

The observer patch (`observer.cmake`) operates on generated copies of two
pinned units. It uses the same toolchain and link inputs, replacing the
two instrumented objects for the second link. Its [hooks](observer.hpp)
are designed to answer whether changing **only** the initial X also
changes downstream timing or the entire command stream:

- At [the position reader call][travel], record writer X, seed X and
  parsed XY. Fixed controls are `writer` (unchanged), `zero` and
  `centers` (128 for even changes, 146 for odd). No raw coordinate
  input or uninitialized read. Record the returned path on the original
  object-space integer grid plus the origin, before travel serialization.
- At the [timed cooldown][drop], capture the free window, requested
  heating time, nominal and adjusted insertion IDs, actual lower and
  selected move IDs and times, cooling duration, rate, temperatures and
  floor. These are source processor IDs **before** insertion, not final
  command or extrusion ordinals. This hook does not cover heating-only
  or final idle shutdown.

The proposal path **does not run the observer** or measure those quantities.
Remove the diagnostic once upstream defines the missing axis and the
source timing and command differences are accounted for.

### Controlled source comparison

The [first build](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52779512102/job/163364513562)
and [second build](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52779516713/job/163364530995)
at `726b148de163bef3138a0cc0aa27f2df794925b5` reproduced the factory and
library checks, all six source launches and the same `build/observer`
[SHA-256](observer.sha256). Use the separate ARM64 diagnostic:

```sh
sh engines/bambu-studio/run.sh --observer
# Or: gh workflow run engine-replay.yml --ref main -f experiment=bambu-observer
```

This is a test plan, not an observed outcome. The [driver](control.py)
runs only after the original three factory checks and a separate link.
Verify the locked ELF before **each** of three fresh launches, with the
same CPU pin, 45 s per process and 8 MiB file cap. No AppImage, release
comparison job or upload. Require the pinned settings and wall reports,
unchanged P1S and H3C single commands, and original diagnostics including
`T65535`. Only the two altered pair runs may change the reported pair
move count, not the warning list.

1. `writer` must reproduce the source pair command pin `4da74928…` and
   all compared members `a2f59cb8…`. Stop on any difference before
   trying a different seed.
2. `zero` and `centers` change only the position reader's starting X.
   These are counterfactuals, **never accepted archives**. Check the
   inventory, identity, estimates, filament sequence, project settings,
   wall bounds, embedded/standalone equality, notice and checksum. Report
   the full ordered command hash and three independent comparisons:
   `matchesSource`, `matchesReviewedRelease` (`d9df19ef…`) and
   `matchesRejectedRelease` ([`3934eed1…`](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52749944021/job/163264119930)).
   A false result is evidence, not a new pin. The normal source and
   release checks still refuse anything except their own reviewed streams.
3. Require the 1,230 common XY extrusions and five complete changes with
   no explicit X moves in the macro. Check the seed and parsed XY against
   the source records. Compare every grid waypoint plus origin to the
   printed approach at the [writer precision][precision] (zero H3C
   extruder offset). Never apply that conversion to a command digest.
4. For the four timed cooldowns, recover binary32 move times, subtract
   the lower time from the selected one, multiply by the source rack
   rate and check the integer target with its floor. Order the cooldowns
   and reheats separately by insertion ID and check the emitted filament
   and target. Exclude the initial heat and final shutdown from that
   calculation. Use the `afterXYE` fields to compare placements, not
   source move IDs as final line numbers.

An exact match could show that a synthetic X is sufficient for a command
stream under this source build. It would not identify the release's
memory, physical position or cause, or clear the no-go.

### Print and export

The [source reader](verify.py) and [release reader](../evidence.py) check
the same ZIP inventory, CRCs, generator, plate, model, assignments, nozzle
order, embedded G-code, sidecar, attribution, time and weight. Require
complete project equality to the pinned factory JSON on P1S. For H3C
only, require empty `extruder_nozzle_slot`, `ams_nozzle_idx=["-1"]` and
the legacy `Standard#9` summary; retain all nine diameters and the distinct
current summary. Compare the archived G-code to the separately written
file byte for byte **within each execution**, not between architectures.

| Synthetic case | Source processor moves | Ordered commands, source / release | Prediction, both | Weight, both |
| --- | ---: | ---: | ---: | ---: |
| P1S Basic | 441 | 700 / 700, same SHA-256 | 416 s | 0.17 g |
| H3C Basic | 395 | 965 / 965, same SHA-256 | 463 s | 0.11 g |
| H3C Basic + Matte | 1,676 | 2,770 / 2,769, **different** | 575 s | 0.60 g |

Only remove comments, outer whitespace and empty lines. The [pins](../evidence.py)
cover every ordered command, not just geometry. Pair source `4da74928…`
and release `d9df19ef…` first differ at command 406 (one-based):
`M73 P74 R2` vs `G1 X130.6 Y135.548 E-.57`. Travel near the tower differs,
as do heater commands (`M104 I0 S174 N0 C` vs `M104 I0 S173 N0 C`) and
wait placement. Both must also match all 1,230 ordered G1 lines with
X or Y and positive E, including their internal whitespace. That subset
does not account for the starting position of each move. Matching estimates,
filament IDs, sequence 1/2/1/2/1/2 and nozzles 1/0/1/0/1/0 cannot excuse
the other differences. Empty processor warning arrays do not clear the
H3C error log. A different digest or diagnostic fails replay.

The earlier instance translation produced the same wall report but
an H3C single `G29` size of `I8.00001 J8.00001` instead of `I8 J8`.
Placing vertices before `Model` centers the volume recovered both single
command digests without rounding, translating the output or changing any
setting. This compares direct P1S to the pre-retarget source plate, not
an ARM64 import of the P1S project.

### H3C pair: separate the route from the timer

`--core` and `--compare` run a small C++ control (`transition.py`) separately
from the pinned factory ELF. It compiles fragments of the verified processor
and planner with the vendor's headers. Two findings narrow the
[pair discrepancy](https://github.com/prism3d-app/prism3d-slicer/pull/99):

- The [toolchange template][macro] ends its motion with `G387 Y295 J1`
  then `G387 Y265 J1`. With X seeded to 0, 130.6 or 149 mm, the
  [position reader][position] returned that same X and Y=265. The
  [detour planner][detour] uses both coordinates to test for an intersection
  with the expanded tower. In contrast the [timing dispatch table][dispatch]
  has **no G387 handler**. The control registers the uppercase command keys
  with no-op handlers in the actual [trie][trie]: G3 and T1 dispatch,
  G387 does not. Thus a G387 Y target used for planning is not itself a
  timed G1 move. Neither the prior printed X nor zero is a measurement of
  where firmware leaves the head.
- The differing `M104 I0 … N0 C` is **cooling**, not the print setpoint.
  The [injector][inject] puts M400 before cooling and marks heating with W.
  For a timed reheat, it chooses a move, adjusts around skippable blocks
  and [recomputes the drop][drop] from the time between two moves. With
  the [Basic][basic] Standard row (220 °C), [rack rate][rate] (0.8 °C/s)
  and zero floor, the exact integer conversion gives 174 °C at 57.5 s
  and at the float immediately below 58.75 s; **173 °C at 58.75 s**
  and immediately below 60 s; 172 °C at 60 s. The control tests both
  sides of all three boundaries, not a tolerance. A 1 °C difference
  therefore need not mean a full 1.25 s difference in cooling time.
  These are injected test times, not measured idle times or proof that
  the release took this branch. [M73 progress][progress] also uses elapsed
  time relative to total time, not just the rounded plate estimate.

After **both** the full stream and XY extrusion pins pass, look for
`blocked H3C pair` on stderr, once per pair replay. Compare by stream
digest. `counts` partitions all commands into M73, M400, generated
M104 I… N0 C/W, approach moves and everything else. `otherSha256` is a
diagnostic for that last group only. `tower` pairs M620 Q/O of the same
change (the start template also uses G387). It shows the last explicit
G0–G3 XY fields before Q, the macro's G387 fields and the ordered XY
fields after O up to, but excluding, `nextXYE`. `macroXMoves` counts
G0–G3 and G387 lines containing ` X` inside Q/O, so a new trace can
challenge the missing-X premise. These are command fields,
not reconstructed modal positions. `nextXYE` is a one-based ordinal in
the common 1,230-line sequence. `temperatures` records one-based command
positions, preceding extrusion counts (`afterXYE`) and whether a bare
M400 immediately precedes each injection. Compare those counts rather
than assuming equal line numbers after a detour.

The trace cannot establish the release's missing X, actual internal move
times or causation. A controlled route change with measured injector
inputs is still needed. Do not patch in a guessed release coordinate,
discard progress or accept the pair on the residual hash.

### Hosted replay: third stream, not a new reference

[Job 163007674371](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52672736105/job/163007674371)
at `47ceb7f4e7e15c7ae039f5b761842e113a044627` reproduced the ARM64 core
and its microprobe. The source pair had 37 M73, 80 M400, 10 generated
M104, 19 approach moves and 2,624 other commands. Changes 2–6 had
4/2/4/5/4 approach moves before XY extrusions 351/471/849/977/1177.
The first I0 cooldown (174 °C with a preceding M400) was command 827
after extrusion 350; I0 heating (210 °C) was command 966 after 391.

On the same runner, the amd64 CLI under QEMU 10.2.3 passed the original
H3C single. The original-profile pair reached the full command check
with the expected estimate and nozzle sequence, but gave SHA-256
`12fb7a10314c0e6f76ae5d7c67eeb8803bd3c5d1fda1a1e80e2e6187c21ea3e5`.
That is neither reviewed digest. The job stopped before the pair's XY
check, settings comparison, retarget or factory-fed replay. The log
cannot tell us its command count or whether travel alone changed.
This is not evidence that QEMU caused the difference.

To distinguish release variability from a translation-specific result,
run `sh engines/bambu-studio/run.sh` on native Linux amd64 and retain
`--compare` on ARM64. The unflagged control uses the same pinned release
stage, placed STLs and original presets as the first CLI pass; it lacks
the source comparison files. Compare `H3C pair release settings SHA-256`
to `EXPORTS["comparison"]["pair"]` in [compare.py](compare.py) first.
Matching settings are not proof of matching commands.

On a pair digest mismatch, `rejected H3C pair` on stderr now gives the
actual and expected digests and command count. Within a 4,096-line
diagnostic budget it also attempts the command-406 and XY checks. Only
align the routes if the XY count and digest match and there are five
changes. Detailed output is limited to 4,000 JSON characters and numeric
coordinates. `countDeltaFromSource` subtracts the above **source** counts;
`sameOtherAsSource` compares the remaining ordered lines with that job's
source residual. Neither compares against a guessed release trace. Missing
details mean no conclusion. The digest mismatch still fails the job
without returning the archive, even when every diagnostic agrees.

### H3C pair: replaying the first route decision

The [native amd64 refusal](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52701393333/job/163101422401)
and [translated match](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52687574871/job/163056315560)
shared the original settings export `d4ef9daf…`, the 1,230 ordered XY
extrusions and change anchors. The first **route** split is change 2,
before extrusion 351, not necessarily the first changed command.

| Release observation | Commands | Approach counts, changes 2–6 | First waypoint after O2 | Other 2,624 lines |
| --- | ---: | --- | --- | --- |
| Rejected `3934eed1…` | 2,764 | 2/4/4/2/2 | X9.939 Y222.910 | `c9b04cfb…` |
| Reviewed `d9df19ef…` | 2,769 | 5/2/2/5/5 | X42.020 Y234.347 | `647c9634…` |

In [append_tcr][approach], normal perimeter avoidance is disabled for
this travel. With `prime_tower_skip_points` and no timelapse endpoint,
the [tower-specific branch][travel] passes a default-constructed
`Vec3f gcode_last_pos` to the [position reader][position]. The H3C
[template][macro] has a `G1 X…` **only in the else arm** of
`next_filament_id < 255`, not for these two materials. The two G387s
set Y to 265 but leave X untouched. Unless the build initializes Eigen
storage, the caller reads an indeterminate X. The source build (`CMakeLists.txt`)
already supplies the writer's position instead; neither experiment reads
an uninitialized float.

The [planner][detour] projects the destination horizontally onto the
expanded rectangle. The first decision dependent on that X is whether
the segment from `(X,265)` to this projection intersects **another**
edge. No hit means projection then destination. Otherwise it compares
the two sums of squared segment lengths around the rectangle. At change
2, X=0 gives no hit; X=128 hits the right edge and the comparison chooses
the lower path via Y214.966. This branch uses geometry, not a timer,
random draw or thread order.

The control now compiles the upstream `generate_path_to_wipe_tower`,
intersection and bounding-box code. Reconstruct the expanded rectangle
from printed corners X9.939–42.020, Y214.966–244.454, keep it inside the
bed, and use the same logged destinations. After parsing the two G387s,
**zero X reproduces every rejected waypoint** above; alternating X=128
and 146 (the two synthetic box centers, starting at 128) reproduces every
reviewed waypoint, at three decimal places. Changes 2 and 6 repeat the
same case. These are sufficient inputs, not unique solutions or readings
of the release's memory. Neither control modifies the release or either
command pin. It does not establish the cause of the residual or temperature
differences, a translation effect, or firmware position.

### Native series: equal counts, different approaches

[Job 163264119930](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52749944021/job/163264119930)
rejected **all three** fresh native amd64 launches. The original settings
`d4ef9daf…`, 1,230 ordered XY extrusions and change anchors agreed. No
change macro had an explicit X move. Sample 1 produced `25827328…`,
then samples 2 and 3 both produced `3934eed1…`. This is variation within
one runner without translation.

Sample 1 has the same 2,769 commands **by count** and 5/2/2/5/5 approaches
as the reviewed release. At X42.020 the first waypoint changed from
Y234.347 to Y223.734 on changes 2 and 6, and from Y242.922 to Y236.676
on change 5. The first changed route precedes extrusion 351. The same
ten heater injections by count include two shifted 210 °C reheats:
I0 after 396 → 397 XY extrusions, I1 after 823 → 825. The 2,624 other
commands gave `bb54309f…`, not `647c9634…`. Comparing sample 2 to
sample 1 instead, all five approaches changed and the first heater
difference is I0 cooling after 350 (173 → 174 °C). The
[repeat report](../README.md#release-pair-repeatability) distinguishes these
comparisons, including when no launch matches the reviewed stream.

**One shared control, not a measured X.** Hold the reconstructed edges
L=9.939, R=42.020 and projection Y fixed. For a segment from (X,265)
to (L,Y), its crossing height H at the right edge implies
`X = L + (R-L)(265-Y)/(H-Y)`. Invert both ends of each printed H bin
(±0.0005 mm, excluding ties) with [transition.py](transition.py):

| Changes | Y | Printed H | Ideal open X interval, mm (rounded) |
| --- | ---: | ---: | --- |
| 2, 6 | 222.910 | 223.734 | (1647.645841, 1649.634556) |
| 5 | 236.110 | 236.676 | (1645.985055, 1648.878151) |

The only **whole** mm in the overlap is 1648. Feeding this single
off-bed value through the verified parser and planner reproduces all
19 waypoints at command precision, including the two direct approaches.
The interval is for ideal lines at fixed printed geometry, not a bound
on actual memory or machine position: input rounding and integer grid
conversion also matter. The forward check exercises that grid. No such
coordinate is sent to the release or to hardware. The differing residuals
and timing remain unexplained. The pair remains **blocked**.

### Layer and wall comparison

The source report pins each object's filament and, in order, every layer's
top Z, thickness, wall roles and unrounded XY bounds in 0.00001 mm units.
The [release reader](compare.py) uses `CHANGE_LAYER`, `Z_HEIGHT` and
`LAYER_HEIGHT` in the inspected 3MF's G-code. For the pair, match
`OBJECT_ID` to the model label list, not visit order: the CLI reverses
the order on alternating layers. For each inner or outer wall take the
extrema of its four positive XY extrusion moves. Match Z and thickness
exactly. Subtract the selected physical `extruder_offset` as in
[point_to_gcode][offset], then round XY to the release's 0.001 mm precision
and require equality. No fitted translation or extra tolerance.

| Release case | Source model | Offset (mm) | Matched wall bounds per replay |
| --- | --- | --- | ---: |
| P1S before retarget | P1S Basic | (0,2) | 9 |
| H3C single | H3C Basic | (0,0) | 9 |
| H3C pair | H3C Basic + Matte | (0,0) | 18 |
| P1S → H3C | H3C Basic | (0,0) | 9 |

On each box layers 1–4 have inner then outer walls; layer 5 has only
the outer wall. The first box's outer wall spans X 124.40–131.60 mm
on the first layer, 124.21–131.79 mm thereafter. P1S first-layer Y is
126.40–133.60 mm in commands, not the H3C 128.40–135.60 mm. The CLI
stops short at the seam. Matching bounds do **not** establish identical
paths, lengths, extrusion amounts, travel or ordering between objects.

### Project settings

The [comparison](compare.py) uses the manufacturer's own serialized leaves,
not the combined source settings or the Python flattening, for the second
CLI pass. Restore collection type and inherited filament ID from the native
selection. Replace the two staged P1S lookup files too. Preserve the
original profile and command pins for the control. Each pass rebuilds
the P1S archive before retargeting; the source comparison for retarget is
the clean H3C selection, **not** a native import of the P1S archive.

The table counts equal values over the union of project keys in the source
export and each CLI `--export-settings`, before per-plate processing.
Both inputs are pinned in full. Compare presence, arrays in order and
strings exactly. The reports name every missing, extra and changed key.

| Case | Source vs original CLI | Source vs factory-fed CLI |
| --- | ---: | ---: |
| P1S source | 624/647 | 629/649 |
| H3C single | 622/647 | 627/649 |
| H3C pair | 613/648 | 625/650 |
| H3C retarget | 621/647 | 626/649 |

- The pair's factory inputs restore two-entry fan and pressure-advance
  vectors where the control exported one entry. Even with those inputs
  the CLI exports `filament_map=["1"]`, `filament_volume_map=["0"]` vs
  source `["1","1"]`, `["0","0"]`. Both agree on variant ownership
  `filament_self_index=["1","1","2","2"]`. The inspected plate metadata
  separately requires `filament_maps="1 1"` and nozzle sequence 1/0/1/0/1/0.
- The source includes drying vectors and project defaults missing or
  shortened in CLI output. The CLI includes compatibility and inheritance
  fields not emitted by the source. Retarget also disables the prime tower.
  These are observed differences, not a policy to ignore keys.
- The H3C source has nine 0.4 mm positions, slots 0–8, TPU285 at 7,
  summary `Hybrid`. The CLI initially exports a single diameter, empty
  slot and stats vectors and `Standard`. [Per-plate handling][rack]
  fills nine diameters, uses dense indices and sets `ams_nozzle_idx` to
  `-1`. The [3MF writer][writer] calls [split_nozzle_stats_for_export][split]:
  **`Standard#9` is a legacy field**, not evidence of nine Standard
  hotends. The new field must read `Standard#8|TPU285#1`. Exercise the
  same conversion in the ARM64 core and check every project key against
  the CLI export with just these four field changes. P1S requires exact
  equality without exceptions.
- Both input sets reproduce the [ordered command digests](../evidence.py)
  and [observed estimates and warnings](../README.md#observations).
  [The processor][tool] rejects `T65535` as outside 0–254 and not one of
  its special cases. It remains in the end template and output. No claim
  about firmware behavior, byte-identical ZIPs or toolpath safety.

## Build and limits

The recipe (`CMakeLists.txt`) uses Debian Bookworm by digest, signed
2026-12-20 main and security snapshots (expiry disabled for historical
security metadata, not signature verification), pinned CA bootstrap and
package inventory. Clang/LLD 14, C++17, Boost 1.81, TBB 2021.8 and Cereal
1.3.2 are probe inputs. Use CGAL 5.5.1 headers from the verified Debian
package separately to retain Boost 1.81. Qhull, Eigen, Clipper, JSON, AGG,
GLU tessellation, miniz and semver come from the same manufacturer archive.
Verify (`build.sh`) the linked ELF, 13 loader and library entries, and the
unchanged combined ten serialized configurations and three wall reports
by SHA-256. The ten configurations alone retain
the [previous digest](https://github.com/prism3d-app/prism3d-slicer/blob/ed6f40d85a26b4cfe0b4f5589542f2f4da4a0550/engines/bambu-studio/core/build.sh).
This is not evidence of the release compiler or a complete dependency audit.

Use one compile job, one CPU, 3,200 MiB RAM with no swap, 1 GiB executable
tmpfs and 128 PIDs, non-root, no capabilities, no network, no host mounts,
read-only root and a 1,200 s outer limit (45 s and an 8 MiB file cap per
launch). Restrict CPU affinity, TBB parallelism and the caller arena to
one. The 512 KiB archive check happens **after** export; in-writer budgets
and cancellation remain open. Only checked settings and geometry JSON
cross to the release build, never the source 3MF or commands. The
[release sandbox](../README.md#reproduce) retains separate limits.

### Headless build boundary

The [full upstream build][deps] requires OpenCASCADE even without a GUI.
In the temporary build tree isolate the [STEP import tree record][tree]
needed by `Model` and omit the declaration and body of `Model::read_from_step`.
There is no replacement reader. `Model` defaults to no backup; preserve
the guards in `bbs_3mf.cpp` but abort on either backup manager call from
this path. The writer stages the project config in `Model`'s backup path.
Give it a per-case directory under `/tmp`, call the native synchronous
cleanup on scope exit and verify removal. Compile `PresetBundle`,
`Flow` and `TriangleMesh` intact instead of extracting fragments. Include
`PrintObjectSlice.cpp` once to reach its file-local helper. Still extract
the log recursion guard, `RGB2HSV` and minimum-purge helper to avoid HTTP
logging and wxWidgets. Remove these changes when upstream exposes the
corresponding headless boundaries. Compiler warnings include deprecated
OpenSSL MD5 calls and the fallback reference in `Config.cpp:1965`.

`nm` requires the actual apply, validate, process, G-code and 3MF entry
points after section garbage collection. Link the manufacturer's fill,
segmentation, tower, tool ordering, G-code processor, calibration, assembly
JSON and miniz units. No fallback for unresolved symbols. The precompiled
`Print.hpp` excludes cereal registration, Boost log setup and CGAL units.

Two additional changes in the **temporary source tree** affect behavior.
They are not claims about how the release was compiled. Recheck and remove
each when upstream preserves the missing value itself:

- [Wipe-tower travel][travel]. The H3C toolchange template moves Y and Z
  without specifying X. The [position parser][position] only assigns
  axes it sees. Seed the vector with the writer's prior position before
  parsing rather than reading an uninitialized X. With one CPU, the
  unmodified travel path produced both 2,764 and 2,767 commands and
  multiple tower approaches. The seed is a test assumption, **not**
  knowledge of the physical position after firmware macros. The patched
  path still differs from the release.
- [Filament variant selection][variants]. Use the underlying unsigned
  byte vector to preserve nullable booleans. The [bool accessor][bool]
  reads through a `bool&`, including the `255` nil sentinel. In the ARM64
  pair this turned a nil `filament_long_retractions_when_cut` into `1,1`
  and selected `M620.11 P1 … E-18` five times. With the byte accessor
  the same template emits the release's `P0 … E0` instead. Six exploratory
  repeats with both changes agreed on the 2,770-command digest. That
  does not establish general repeatability or hardware safety.

Preserve [licenses, ancestry and notices](../README.md#provenance-and-outstanding-review),
including Qhull, libnoise, Boost, libigl, Eigen, Clipper, miniz, AGG,
GLU, GMP and CGAL package-specific terms and corresponding source.
No distribution review, WASM build or qualification is implied.

[source]: https://github.com/bambulab/BambuStudio/tree/7aff212e8ab491fb29065973e65de5e5fe0918b8
[process]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L8012-L8234
[plate]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/slic3r/GUI/PartPlate.cpp#L7502-L7568
[bounds]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L9163-L9209
[store]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L9570-L9587
[part]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Format/bbs_3mf.cpp#L8728-L8745
[guid]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Model.cpp#L2229-L2235
[date]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Format/bbs_3mf.cpp#L7720-L7725
[travel]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode.cpp#L1195-L1225
[precision]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCodeWriter.cpp#L1099-L1112
[approach]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode.cpp#L1183-L1199
[position]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode/GCodeProcessor.cpp#L3318-L3434
[macro]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/resources/profiles/BBL/machine/Bambu%20Lab%20H3C%200.4%20nozzle%20template%20change_filament_gcode.json
[detour]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode.cpp#L623-L750
[dispatch]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode/GCodeProcessor.cpp#L1702-L1785
[trie]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode/GCodeProcessor.cpp#L188-L231
[inject]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode/GCodeProcessor.cpp#L6950-L6995
[drop]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode/GCodeProcessor.cpp#L7077-L7105
[basic]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/resources/profiles/BBL/filament/Bambu%20PLA%20Basic%20%40BBL%20H3C.json
[rate]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/resources/profiles/BBL/machine/Bambu%20Lab%20H3C%200.4%20nozzle.json#L61-L76
[progress]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode/GCodeProcessor.cpp#L819-L847
[variants]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintConfig.cpp#L10513-L10526
[bool]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Config.hpp#L1904-L1921
[loader]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PresetBundle.cpp#L6771-L7139
[full]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PresetBundle.cpp#L5122-L5448
[purge]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L4494-L4599
[grid]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintObject.cpp#L4007-L4113
[planes]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintObjectSlice.cpp#L181-L290
[foot]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintObjectSlice.cpp#L2288-L2326
[region]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/LayerRegion.cpp#L138-L205
[offset]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode.cpp#L8950-L8954
[tree]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Format/STEP.hpp#L30-L43
[rack]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L7614-L7637
[writer]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Format/bbs_3mf.cpp#L8545-L8552
[split]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintConfig.cpp#L1674-L1700
[tool]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/GCode/GCodeProcessor.cpp#L6032-L6053
[deps]: https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/CMakeLists.txt#L721-L751
