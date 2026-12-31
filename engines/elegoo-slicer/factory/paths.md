# Centauri: ordered model and prime tower paths

**Historical only.** Commands and build files refer to the
[retired source experiment](README.md), not the [current release control](../README.md).

**No-go for both printers.** [#29](https://github.com/prism3d-app/prism3d-slicer/issues/29)
checks all five model layers in plate order on the original boxes and
a narrow-rib variant. This is a projection, not a complete export. Run
with the [factory prerequisites](README.md) on local ARM64 Docker:

```sh
sh engines/elegoo-slicer/run.sh --paths
python3 -B -m unittest discover -s tools/ci/tests -p 'elegoo*_test.py'
```

The runner builds ELEGOO v1.5.3.5 from the same pinned archive, without
the desktop or cloud link. It verifies the ELF and library hashes before
execution. The [wall build](walls.md) also has a new ELF pin for the
shared geometry driver. Its trace, all prior preset and release pins,
and both release reports are unchanged. No release data enters the source
calculation. The verified x86-64 CLI reruns all leaf, flattened and
factory-fed controls. Each comparison below is against the **factory-fed**
executable block; the original whole-plate checks still run independently.

| Original boxes per bed (Cool and Textured PEI) | Carbon ECC04 | Carbon 2 ECC204 |
| --- | ---: | ---: |
| Wall XY/E | 36 | 72 |
| Bottom / top XY/E | 32 / 25 | 64 / 50 |
| Internal solid XY/E | 135 | 270 |
| Travels into fill / between internal paths | 5 / 9 | 10 / 18 |
| Travels between top lines | 24 | 48 |
| Tower XY/E / XY travel, including final unload | 0 / 0 | 2,356 / 36 |
| Filament-change Z lifts | 0 | 5 |
| Total compared G1 lines | 266 | 2,929 |
| Ordered trace SHA-256 | `625cba3145a0453419aa1e136ab49835eb79ce0098285074b306ae068a8556ac` | `22ae98dfa5d13eb997b939deda65cf147d1e2d9408369b0b2e907f6c45903a01` |

The [comparison](check.py) keeps tool, Z, role and tower boundaries, the
listed G1 lines, fill `;WIDTH:` tags and each change's complete `M6211`
and `T` lines. Skip wipe blocks, not subsequent fill moves. The CLI may
insert a progress `M73 P… R…` between a lift and `M6211`; keep the lift.
Compare line text including XY, E, inline F and spacing, without numeric tolerance
or reordering. Hash the projected lines joined and terminated by LF.
Bed temperatures differ in the excluded startup sequence, as checked by
the [release replay](../README.md).

## Travel into walls

`--paths` also checks the **destination XY** of travel into every wall.
This is separate from the complete G1 lines and trace hashes above and
below. The [source driver](geometry.cpp) fixes each seam at the upper
right. A counterclockwise rectangle goes first to the upper left, then
lower left, lower right and back up the right edge. The fourth endpoint
is **short** of the seam because the loop is clipped. Require that shape
and take X from the third extrusion and Y from the first, already in
nozzle coordinates. Compare the original printed coordinate strings
without rounding or tolerance.

The [exporter][entry] travels **before** writing the destination
[`;TYPE:` tag][role]. In the release, take the last non-wipe XY motion
before that tag within the current layer or after `SET_CONDITION_END`
for a tower return. Require a non-extruding G1 with both axes. A
[sloped approach][slope] can have one earlier non-extruding G1 waypoint
with the same explicit Z as the destination. Between an inner and outer
wall require exactly four inner extrusion moves followed by one XY travel
without a Z word outside wipes. Match the arrivals in the same order as the
source walls, including on the rib plate with its changed first tool.

Expected XY checks per bed from the fixture geometry (not additional
whole-line matches):

| Plate | Layer entry | Return from tower | Inner to outer |
| --- | ---: | ---: | ---: |
| Carbon box | 5 | 0 | 4 |
| Carbon rib | 5 | 0 | 0 |
| Carbon 2 boxes | 5 | 5 | 8 |
| Carbon 2 rib and box | 5 | 5 | 4 |

The top layer and the rib have no inner loop. Final unload has no
following object. These checks do not predict seam placement, feedrate,
general approach geometry or the safety of the route. The release
hashes still cover the complete commands.

### Carbon 2: segmented layer lift

The [first schedule replay](https://github.com/prism3d-app/prism3d-slicer/actions/runs/52749999686/job/163264313252)
at `1c8b8f0` reproduced both Carbon plates on both beds, then rejected
Carbon 2 textured after the 72 wall movements. The first unexpected
approach closed at `X133.241 Y128.573 Z0.8`, then travelled level to
`X139.398 Y129.898 Z.8`. It wasn't a two-leg slope.

- [Changing layers][layer-lift] with Auto Lift requests a spiral and sets
  the writer's nominal Z to the **new** layer. The [common process][process]
  uses 0.012 mm resolution and enables arcs, but the [Carbon 2 process][cc2-process]
  disables arcs. For Carbon 2 **after the first layer** require the
  [writer's linear substitute][segments]: `round(8 × 0.01 / 0.012) = 7`
  rising G1 segments, including the forced return to the pre-lift XY,
  then one horizontal G1 to the independently checked wall seam.
  Tower returns, first entries and wall-to-wall moves cannot use this case.
- The [machine][machine] supplies a 0.4 mm hop. The [3° default][angle]
  is [converted to radians][radians] before the [writer][radius] takes
  `atan`. The radius is `0.4 / (2π × atan(3π / 180))` mm. Place the
  center to the left of the direction toward the seam and turn once
  counterclockwise in equal angles, interpolating Z. Compare the seven
  default-stream strings (six significant digits), then the usual
  `GCodeFormatter` spelling for the level leg. No extrusion or extra
  motion is allowed between these points.
- The G-code doesn't expose the writer's full-precision start or seam.
  Recomputing from just their printed values changes individual digits.
  [The checker](spiral.py) requires **one** start and seam on the
  [internal grid][grid] that reproduce **every** printed XY exactly.
  These rectangular upper-right seams have the same inset on both axes.
  In this coordinate range, each 0.001 mm output cell has 1,000 possible
  0.000001 mm grid positions per axis. Subdivide the two start cells
  and the common seam inset, using a bound on direction change only to
  prune impossible boxes. Stop with an error if 100,000 boxes aren't
  enough. The search doesn't identify a unique hidden start or independently
  predict the wipe. Different plausible lifts are still distinguished by
  the unchanged full release hashes.

The [tests](../../../tools/ci/tests/elegoo_paths_test.py) include the eight
logged commands with a synthetic preceding endpoint, and a separate
synthetic plate. The [subsequent ARM replay][replay] reproduced all
eight cases including four lifts per Carbon 2 plate. On failure the comparator reports the
first differing projected command or event, or up to ten recent XY
lines for an approach, not a full export.

## Startup, layer events and motion accounting

The [schedule check](schedule.py) runs **in addition to**, not inside,
the hashed projection. The [ARM replay][replay] verified these checks
without changing any source executable or output pin.

- The first model header supplies the first non-support PLA tool. The
  [Carbon][cc] and [Carbon 2][cc2] start templates load it with `M6211 A1
  L200`, Q/R/S all 210, then select it with `T`. On Carbon 2, [priming
  order][prime] puts that same tool last for the [skipped priming
  towers][initial]. After startup, [`set_extruder`][select] selects it
  again. The diagonal purge is zero; both colours use identical PLA, so
  take the feedrates and temperatures from the first **source** change.
  Expect T0 twice for the two boxes but T1 twice for the mixed plate.
  Neither selection counts as a directional change.
- Compare the complete ordered sequence of those commands, subsequent
  `M6211` and `T` lines, `;Z:` tags, wall tags, tower boundaries and
  `SET_PRINT_STATS_INFO` lines between the custom start and end tags.
  Count [distinct model heights][layers], not objects or tower passes:
  `TOTAL_LAYER=5`, `CURRENT_LAYER=0` in startup, then [1 through 5][stats].
  Neither the second object nor final unload advances this counter.
- Walk all release G1/G2/G3 lines, including sections skipped by the
  projection. Report counts by start, model, tower and end section,
  separating XY and XYZ travel, extrusion, wipe XY, Z-only moves, arc
  lifts, E-only moves and feed settings. These are **release** counts:
  for example, the original [Carbon](../ECC.json) and
  [Carbon 2](../ECC2.json) boxes gave 408 and 3,382 lines per bed,
  not that many independently generated matches.
- In the absolute XYZ, relative E fixture, require **every positive-E
  XY move** between startup and shutdown to appear in the source projection
  in order, byte for byte. In particular, do not miss extrusion before a
  tower change or inside a wipe. Require the last commanded Z at each
  such extrusion to be the scheduled model height, including after
  [tower restoration][restore] and [unlift][unlift]. The [axis formatter][axis]
  emits `Z.2` for the `;Z:0.2` layer and `Z1` at the top. Compare that
  spelling exactly; no coordinate rounding or numeric tolerance.

This checks the return to print height, not the height, clearance or
speed of each intervening move. No firmware macros are simulated.

## Travel out of the outer wall

The [departure check](departure.py) predicts the G1 commands and wipe
markers **between the fourth wall edge and the next feature tag**.
It uses the ordered source wall, first fill destination and scheduled Z.
It does not copy a wipe from the release or add lines to the trace hash.
These are new `--paths` expectations, not part of [the earlier run][replay].

1. Measure XY travel from the clipped endpoint **before** any wipe.
   [Shorter than 0.8 mm][travel] means direct XY at `F30000`, without
   retract, wipe or hop. This is the rib-to-gap control. Longer moves
   from an external perimeter require retraction even on Carbon with
   reduced infill retraction.
2. For each box, [store the loop forward][loop] and [replace its start][wipe]
   with the clipped endpoint. Move 1.2 mm along the line from there
   to the **first** extrusion endpoint, not horizontally along the seam.
   Refuse a wipe that would reach another segment. This uses the printed
   source coordinates of the fixed rectangles, not a general reconstruction
   of sub-micron geometry. Format XYZ to three places and E to five with
   the [writer's rounding and zero stripping][axis], then compare text
   exactly.
3. The [machine][machine] specifies 0.8 mm retraction, 30 mm/s retract
   and restart and 0% requested before wipe. The [process][process]
   sets wipe speed to 100% of 500 mm/s. [Rate limiting][split-retract]
   moves `30 × 1.2 / 500 = 0.072` mm of filament during the wipe, so
   retract `0.728` mm first. Predict the wipe feed and XY/E, hop to the
   first fill point at Z + 0.4, [descend and restart][restart] with
   `E.8 F1800`. Only the incoming feed is read from the CLI to model
   [duplicate F suppression][cooling]; this does not predict wall cooling.

The offline tests independently recover the two saved first wipes:
`X130.45 Y131.617 E-.072` on Carbon and `X122.45 Y130.117 E-.072`
on Carbon 2. Expect five wipe/hop transitions per box and five direct
ones per rib, in print order on both beds. Each hop destination already
belongs to the pinned projection. This does not reconstruct wipes between
fill lines, at layer changes, at the tower or at the end of a plate.

## Gap and scheduling counterexample

Replace only black with a [pinned 1.25 × 8 × 1 mm rib](../fixtures.py)
at the same lower corner. The release must keep the original settings
export and warning count. [Separate whole-file hashes](pins.json) cover
its new G-code and estimates, replacing only the timestamp. The rib has
one outer wall, one short travel and one `Gap infill` line on each layer:
width 0.135842 then 0.480842 mm, `E.05026` then `E.24881`. These are
**not** the variable-width corners of the original solid infill.

| Rib plate per bed | Carbon ECC04 | Carbon 2 ECC204 |
| --- | ---: | ---: |
| First layer | T0 | T1 then T0 |
| Rib / white box / tower and change G1 lines | 30 / 0 / 0 | 30 / 266 / 2,397 |
| Total compared G1 lines | 30 | 2,693 |
| Ordered trace SHA-256 | `a2c0ae7cb8316e9189f69b7e5c3b014fee746cfe19f7ccf75cd7889f689b7ee5` | `0024550bbd2e2e37665b49107d18fc6669318ddd776c242da9d4e5601b58ea7a` |
| Release-only estimates | 1m 32s, 0.61 g | 11m 55s, 3.93 g |

On Carbon 2 the original equal-area tie disappears. The same solver
now starts with the larger white box, **T1**, and the five changes
go to T0/T1/T0/T1/T0. The first purge is 187 rather than 900 mm³.
Reusing the original order or tower trace fails.

## What is generated, not replayed

- [Solid fill](geometry.cpp): the configured five-layer top shell covers
  each vertical prism. Bind bottom, internal solid and top explicitly.
  Use the [native splitter][split] on layers 2–4 in [object coordinates][center].
  It finds a monotonic center and narrow corners; those corners require
  [internal concentric fill][narrow] with Arachne even though **walls**
  are classic. A single monotonic fill over the square is not equivalent.
  Bind [fill parameters][fill], including the perimeter generator's
  no-overlap mask clipped per polygon. Use `fill_surface_extrusion`,
  including the [gap pass][gap] on the monotonic regions. The skin
  generators remain `FillMonotonic` and `FillMonotonicLines`.
- [Gap processing][medial]: the rib leaves no ordinary fill surface.
  Classic perimeters emit the gap through `ExPolygon::medial_axis`,
  Voronoi, the configured 1 mm length filter and `variable_width`.
  Keep the manufacturer's [CGAL angle test][validator] and repair
  attempts. The probe throws on an invalid diagram after morphological
  closing rather than continuing after an error log. The smaller
  `--walls` link still refuses all medial-axis work.
- Chain the [fill collections][chain] from the clipped outer wall.
  Require fixed order within each generated collection. Simplify with
  the printer's resolution and arc setting; refuse fitted arcs. Restore
  placement and subtract nozzle offset, use each path's volume per mm
  and role ratio (including Carbon 2's 1.09 top ratio). Compare the
  `GCodeWriter` extrusion, straight travels and short hop destinations
  (`GCodeG1Formatter`). On these internal moves Carbon suppresses
  retractions inside the island; Carbon 2 lifts 0.4 mm on long enough
  moves. This binds only the [closed travel cases][travel], not the
  collision or retraction planner.
- [Order](paths.cpp): one box per assigned filament, one region per box,
  identical layer heights. Bind the [first-layer rule][first] for one
  large contour per filament (area descending, ascending ID on ties).
  Call ELEGOO's [minimum-flush solver][order] with the [Type 2
  costs][costs] and no custom sequence. Carbon stays on T0 and
  normalization disables the tower. With equal boxes Carbon 2 prints T0
  then T1, then T1 then T0, alternating over five layers. The comparison
  checks which box is printed before and after every tower change.
- [Type 2 tower][tower]: `purge_in_prime_tower` is off. With one
  physical nozzle, use **45 mm³** for tower sizing, not the purge
  amounts. Set filament slots in ID order, initialize `prime` in priming
  order (separate priming lines disabled), plan one transition per layer,
  run `WipeTower2::generate` and request the final unload. Apply the
  [exporter's XY transform][transform] including the 1.5 mm Y offset.
  The [factory matrix](README.md) instead supplies **900/187 mm³**
  through `ToolChangeResult::purge_volume`. No object or infill flushing,
  supports or grab length. Bind the [change parameters][change] and
  run `PlaceholderParser` on the actual machine template. The five
  changes produce `L374.177` and `L77.7456` by direction. The sixth
  tower block is an unload, not a sixth colour change.

## Remaining boundary

`paths.cmake` compiles the pinned solver, tower, arc fitter,
Clipper2, Arachne, Voronoi and fill generators. Restrict the fill factory to
the three used patterns (others throw); remove its all-pattern bridge cache.
Extract the narrow-region detector and its data structures from `Fill.cpp`
into the build directory alongside the shared brim helper and XY transform.
Remove these adaptations when a standalone
core can link the full units. Keep the [source and license review](../README.md#build-and-distribution-blockers),
including Clipper2 (Boost Software License), CuraEngine-derived Arachne
(AGPLv3+), CGAL and GMP/MPFR, open. Build (`Dockerfile`) with the
manufacturer-pinned CGAL 5.6.3 archive, `-frounding-math` on the validator,
Debian GMP 6.2.1 and MPFR 4.2.0. Verify all 18 loader/library paths and
hashes. Same one-job and container limits as the wall probe.

- **Carbon:** seven pre-plate settings differences remain. The closed
  classification does not test shell propagation, sparse fill, bridges,
  or a region with simultaneous perimeter gaps and ordinary fill.
- **Carbon 2:** the same limits plus the eighth settings difference and
  two [first-material-only warnings](README.md#carbon-2-warning-controls)
  per two-object baseline slice. This is not automatic
  spool mapping, mixed-material validation or physical purge measurement.
  The startup comparison tests the tool and purge commands, not the
  firmware's response or actual load.
- **Both:** fixed seams and assigned logical tools, not the complete
  `ToolOrdering(Print)` or `Print::apply/process/export_gcode` lifecycle.
  Apart from the approach shape, arrival XY and print-height checks,
  no comparison of object entry or wall-to-wall travel. No comparison of object exit,
  other retractions and wipes, cooling, general arc fitting, service moves,
  other macros, standalone speeds,
  time or mass estimates. The release controls still pin these outputs.
  No printable artifact, browser qualification, publication or enablement.

[center]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PrintObject.cpp#L99-L130
[fill]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Fill/Fill.cpp#L1222-L1356
[split]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Fill/Fill.cpp#L597-L827
[narrow]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Fill/FillConcentricInternal.cpp#L12-L97
[gap]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Fill/FillBase.cpp#L133-L248
[medial]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PerimeterGenerator.cpp#L1573-L1627
[validator]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Geometry/Voronoi.cpp#L166-L178
[chain]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L6221-L6245
[travel]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L7597-L7717
[entry]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L6432-L6455
[role]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L6856-L6865
[slope]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCodeWriter.cpp#L730-L771
[layer-lift]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L5754-L5782
[process]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/resources/profiles/Elegoo/process/fdm_process_elegoo_common.json
[cc2-process]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/resources/profiles/Elegoo/process/ECC2/0.20mm%20Standard%20%40Elegoo%20CC2%200.4%20nozzle.json
[machine]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/resources/profiles/Elegoo/machine/fdm_elegoo_3dp_001_common.json
[replay]: https://github.com/prism3d-app/prism3d-slicer/actions/runs/52754949965/job/163281060836
[loop]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L6047-L6063
[wipe]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L451-L501
[split-retract]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L322-L371
[restart]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCodeWriter.cpp#L1034-L1092
[cooling]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode/CoolingBuffer.cpp#L901-L974
[segments]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCodeWriter.cpp#L849-L899
[angle]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PrintConfig.cpp#L5310-L5317
[radians]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Extruder.cpp#L215-L218
[radius]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCodeWriter.cpp#L701-L729
[grid]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/libslic3r.h#L60-L71
[cc]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/resources/profiles/Elegoo/machine/ECC/Elegoo%20Centauri%20Carbon%200.4%20nozzle.json
[cc2]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/resources/profiles/Elegoo/machine/ECC2/Elegoo%20Centauri%20Carbon%202%200.4%20nozzle.json
[prime]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode/ToolOrdering.cpp#L921-L952
[initial]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L2833-L2846
[select]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L3281-L3287
[layers]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L2525-L2545
[stats]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L4722-L4747
[restore]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L1222-L1229
[unlift]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCodeWriter.cpp#L1084-L1092
[axis]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCodeWriter.cpp#L1224-L1265
[first]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode/ToolOrdering.cpp#L518-L580
[costs]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode/ToolOrdering.cpp#L1235-L1361
[order]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode/ToolOrderUtils.cpp#L605-L780
[tower]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Print.cpp#L3573-L3722
[transform]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L1418-L1502
[change]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L7861-L8005
