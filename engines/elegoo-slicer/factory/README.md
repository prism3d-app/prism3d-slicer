# Centauri factory settings: 68 mm, not 65 mm

**Historical only.** Commands and build files below refer to
[the retired source experiment](https://github.com/prism3d-app/prism3d-slicer/tree/7e49db848a368215da8c3c1420199f265ba12d2c/engines/elegoo-slicer/factory),
not the [current release control](../README.md).

**Both printers remain no-go.** ELEGOO Slicer v1.5.3.5's own source
resolves different settings from the [flattened CLI controls](../README.md).
Feeding those factory presets to the verified Linux release changed the
export and G-code metadata on both beds. It did **not** change any byte
of the four executable blocks. These small by-layer fixtures do not test
sequential-print clearance, collision avoidance or firmware.

From the root, on a local ARM64 Docker engine with BuildKit and amd64
translation, run:

```sh
sh engines/elegoo-slicer/run.sh --factory
python3 -B -m unittest discover -s tools/ci/tests -p 'elegoo*_test.py'
```

Exit 0 reproduces the **differences and warnings**, not qualification.
The first command includes the original controls. No packages, vendor
profiles, credentials, model files or printer connection needed from the
caller. The second command is offline and needs no Docker.

## Two paths, same manufacturer

1. The [source probe](probe.cpp) runs the tagged
   [system bundle loader][load] on the whole Elegoo catalog, not the
   Python flattening, CLI leaves or a stock library. It returned 556
   instantiated presets, zero reported substitutions with substitution
   disabled, and `has_errors()` false. Require exact system names and
   vendor, select the machine's default process and filament, and check
   both with ELEGOO's compatibility predicate. Verify the inherited
   filament ID `EPLAB00` and the setting IDs below. The [release build
   check](../Dockerfile) binds all 612 JSON files under `profiles/Elegoo`
   in the AppImage to source by sorted path and SHA-256, in addition to
   the [catalog, selected profile and data pins](../profiles.sha256).
2. For these single-nozzle machines, [the plater][apply] passes
   [full_config(false)][full] to background processing. Run this method
   with the same explicit bed, tower XY, PLA selections and opaque colours
   as the controls. Save with [the manufacturer's serializer][save].
   This includes typed defaults, per-file legacy handling, normalization
   and multi-filament vector assembly. It does **not** run desktop setup,
   account sync, user presets, device mapping or plate application.
3. Separately serialize the **individual** factory presets. Restore only
   collection `type` and the source-resolved `filament_id` needed by the
   [CLI loader][cli]. Verify each input hash before use. The unmodified
   x86-64 ELF receives those three presets, not the probe's combined
   settings or flush matrix. Compare its independent pre-slice export
   against the source result, and its completed plate against the control.
   [Pins](pins.json) cover the three CLI inputs, both full exports per
   bed and the whole timestamp-normalized G-code. The original reports
   independently pin STL bytes, executable blocks and estimates.

| Target (0.4 mm, 0.20 mm Standard) | Machine / process / PLA setting IDs | Factory-fed CLI vs flattened CLI | Source vs factory-fed CLI |
| --- | --- | --- | --- |
| Carbon, T0 | `ECC04` / `PECC04020` / `EPLAECC` | 25 additions, one changed scalar | 661 equal of 668 union keys |
| Carbon 2, T0 and T1 | `ECC204` / `PECC204020` / `EPLAECC2` | 24 additions, 59 singleton vectors repeated twice, one changed scalar | 660 equal of 668 union keys |

Results hold separately for Cool Plate (35 °C) and Textured PEI (60 °C),
nozzle 210 °C. The only changed scalar is `extruder_clearance_radius`.
[The root][root] sets 65. [Its child][child] sets the **legacy**
`extruder_clearance_max_radius` to 68. [Deserialization][legacy] renames
the key before each `config.apply(config_src)`. In a single flattened
file, both keys survive and the later canonical key overwrites the
converted value. The raw leaves alone give 40. The factory-fed export
and G-code metadata both give 68. [By-object spacing][spacing] can use
this value; never treat the old flattening as equivalent.

[The comparison](check.py) checks all keys, presence, values, templates
and vector order without a tolerance. Of 663 source and 666 CLI keys:

- Only source has `filament_colour_type=["1"]` and
  `filament_multi_colour=[""]` (project defaults even for this pair).
  Only CLI has `compatible_printers_condition=""` and all-empty
  `compatible_machine_expression_group`, `compatible_process_expression_group`,
  `different_settings_to_system` and `inherits_group`. Source drops
  empty groups. The CLI [creates slots][slots] for the supplied presets.
  These are observed differences, not approval to discard project data.
- Only on Carbon 2, `filament_map` is `["1","1"]` in source vs `["1"]`
  in the CLI export. [Plate setup][mapping] expands the latter to `1,1`
  in G-code. No inferred mapping to physical spools.

## Export versus plate

**An exported `filament_map` does not prove that the printer has those
nozzles or that the slice used the requested mapping.** Both Centauri
fixtures have one nozzle. On each bed, changing only `--filament-map`
to `2` on Carbon or `1,2` on Carbon 2 puts that impossible request in
the [pre-plate JSON][export]. There is no additional CLI or plate
warning. The complete timestamp-normalized G-code is **identical** to
the pinned factory-fed baseline, including `filament_map = 1` or `1,1`.
The two PLA assignments and five changes on Carbon 2 survive. The
[release source][mapping] extends short maps and then forces **every**
loaded filament to nozzle 1 before `Print::apply` on a one-nozzle
machine. This is a negative control, not a valid input to accept or
repair silently. Reject impossible routing before relying on a slice.

Two further [release controls](resolution.py) per printer and bed
separate the project and preset effects. Start again from the verified
system presets, not from the impossible map:

| CLI input on original boxes | Differences from source `full_config(false)` | G-code change vs preceding row |
| --- | --- | --- |
| Original factory-fed baseline | 7 Carbon / 8 Carbon 2 | Original pins required |
| Supply source map and both project colour defaults | 5 on each | Two added configuration lines |
| Same, omit only three verified-empty preset conditions | 2 on each | Three deleted configuration lines |

1. The source [initializes project options][project] and [resizes the
   map][resize] to the selected filament count. The CLI gets individual
   presets instead. Pass `--filament-colour-type 1` and
   `--filament-multi-colour '""'` (the [singleton defaults][defaults],
   not a second palette) with the explicit source map. Only these two
   settings are added to G-code; the map was already correct there.
2. In separate copies of the process and filament presets, omit
   `compatible_printers_condition=""` from each, plus
   `compatible_prints_condition=""` from the filament. Missing or
   nonempty values fail this control. Keep the actual compatibility
   lists and source compatibility checks. The [process scalar][scalar]
   and both [filament expression groups][groups] disappear from JSON
   and G-code. This tests presence versus empty values, not bypassing
   a compatibility rule.
3. Only `inherits_group` and `different_settings_to_system` remain:
   [the CLI allocates][slots] one slot each for process, each filament
   and printer even when all are empty. They serialize as `;;` or `;;;`
   in G-code. [Source assembly][omit] omits all-empty groups. Neither
   control removes these vectors or tests nonempty inheritance.

`--factory`, `--walls` and `--paths` require the exact predicted JSON
bytes and full normalized G-code in all twelve additional slices,
including unchanged commands, estimates and baseline diagnostics.
These comparisons do not redefine the original preset pins, establish
multi-nozzle behavior or qualify a mapping to a device.

## Purge and positioning

The [CLI calculation][calc] checks [per-printer rules][rules] before
the dataset and HSV paths. The previously unlisted
`profiles/Elegoo/flush/flush_volumes.json` **is an input**. Source and
AppImage agree on its bytes. Carbon 2 black → white hits a 900 mm³
override. White → black has no override; dataset 0 has no matching
white, and the [luminance term][formula] contributes 80 to the
[107 mm³ minimum][minimum] with cutting retraction disabled. The
probe calls ELEGOO's rule lookup and calculator, not a copied matrix.
The release independently agrees on `[0,900,187,0]` at multiplier 1.
The five changes, lengths, tower bounds and estimates reproduce
[the release report](../ECC2.json); physical consumption is unknown.

The matching start and end templates account for the observed service
commands. [Carbon][ecc] uses `M729`, a half-width X start at Y=-1.2
and `M749` before Y=264.5. [Carbon 2][ecc2] takes the
`first_layer_print_min[1] > 0.5` branch with `G180 S7`, X=127 at
Y=-1.2 and `S8`, ending with `S9`. [Coordinate conversion][offset]
subtracts the 1.5 mm Y offset from model paths. This explains the
observed shift; it does not establish safe travel outside the bed.

## Carbon 2 warning controls

The `SupportSpotsGenerator` warning does not require support generation,
two distinct materials or a tool change. In [print processing][objects],
[curled-extrusion estimation][curl] constructs parameters for each object
when any region enables overhang slowdown. [The constructor][warning]
warns for more than one filament entry and selects the first, even for
`PLA;PLA`. The [curl calculation][estimate] reads geometric thresholds,
not the selected material's bed adhesion strength.

`--factory`, `--walls` and `--paths` test this explanation against the
unmodified release. On **each** bed, keep both PLA presets, the black
and white palette and `enable_support=0`. Check the CLI log separately
from the empty plate warning:

| Factory-fed Carbon 2 slice | `enable_overhang_speed` | CLI warnings | Result |
| --- | --- | --- | --- |
| Original two boxes | 1 | 2 | Five changes; all existing pins required |
| Black box only | 1 | 1 | Same export bytes; T0 only, tower disabled |
| Original two boxes | 0 | 0 | Only this setting changes in the export and G-code metadata |

The single-box control drops the white STL and its assignment, **not**
the white filament slot. [Separate pins](pins.json) bind its whole
timestamp-normalized G-code. For the other control, [change one boolean](check.py)
in a copy of the verified process preset. Require the same one-byte
change in the full export and in the G-code configuration block after
the usual timestamp normalization. Commands, estimates and all other
bytes must match. Missing, additional or changed diagnostics fail replay.

This isolates the warning trigger on these boxes, not the behavior of
actual overhangs, supports or mixed materials. It is not a recommendation
to disable slowdown or discard the warning. The original two-object
plates, including the rib variant, still require both warnings. Carbon
still requires none. Both printers remain **no-go**.

## How much runs without the cloud?

**Settings, these flush calculations, [classic walls](walls.md) and
[scheduled model and tower paths](paths.md)
run; a full source slice is unproven.** The ARM64 build (`Dockerfile`) checks the same [source][tag]
archive as the release test. Debian Bookworm by digest, signed main and
security snapshots (2026-12-20; historical security metadata expiry
disabled, not signatures), CA bootstrap and complete package inventory
are pinned. GCC 12.2, C++17, CMake 3.25.1, Ninja 1.11.1, Boost 1.81,
Eigen 3.4, Cereal 1.3.2, TBB 2021.8 and OpenSSL 3.0.22 are probe inputs,
not claims about the publisher's compiler or dependency versions. The
image also verifies the package inventory after adding GMP and MPFR
development files and stages pinned CGAL headers for [scheduled paths](paths.md).

`CMakeLists.txt` builds a narrow executable with unused sections
discarded. It includes `TriangleSelector.hpp` directly instead of
`Model.hpp` (avoids STEP/OCCT), omits `PrintObject` support flows after
the width helpers, and uses Boost 1.81's free directory test. It extracts
`RGB2HSV` and `get_min_flush_volumes` from the pinned translation units
without wx. Remove these adaptations if upstream separates the helpers
and supplies a compatible core target; recheck every pin. No substitution
for the factory loader or `full_config`. GCC reports three OpenSSL 3
deprecations in upstream `utils.cpp`'s `bbl_calc_md5`; the probe does
not call that file helper. Verification uses SHA-256.

Build and execution (`build.sh`) use one compile job, 4 GiB RAM, 1 GiB
executable tmpfs, one CPU, 128 PIDs, 900 s total and 30 s for the
probe. For `--factory`, check the ELF digest before loading it, then the 15-entry loader
and library manifest before running. No wx, Sentry, MQTT, Agora or
ElegooLink required in this link. Both containers run offline without
host mounts, non-root with read-only roots and dropped capabilities.
Only settings and the selected comparison traces cross via temporary JSON
and stdin. Release slicing keeps
the [separate limits and dependencies](../README.md#replay).

The [standard build][build] still requires Sentry; the shipped ELF
still requires proprietary libraries. Isolate model/plate handling,
complete print processing and export next, then repeat against the exact release
and resolve all differences. Preserve [upstream notices, corresponding
source and license review](../README.md#build-and-distribution-blockers),
including source transformations and toolchain dependencies. No
redistribution clearance, browser comparison, publication or enablement.

[tag]: https://github.com/elegooofficial/ElegooSlicer/tree/3f1042e9e44c4ad10a721d7c9432c8fe15205202
[load]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PresetBundle.cpp#L4860-L5120
[apply]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/slic3r/GUI/Plater.cpp#L8137-L8145
[full]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PresetBundle.cpp#L3909-L4190
[save]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Config.cpp#L1507-L1550
[cli]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/ElegooSlicer.cpp#L1950-L2008
[root]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/resources/profiles/Elegoo/machine/fdm_machine_common.json#L79
[child]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/resources/profiles/Elegoo/machine/fdm_elegoo_3dp_001_common.json#L99
[legacy]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PrintConfig.cpp#L8270-L8271
[spacing]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PrintConfig.cpp#L8526-L8551
[slots]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/ElegooSlicer.cpp#L2812-L2816
[export]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/ElegooSlicer.cpp#L5570-L5575
[project]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PresetBundle.cpp#L397
[resize]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PresetBundle.cpp#L3909-L3931
[defaults]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PrintConfig.cpp#L2481-L2501
[scalar]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/ElegooSlicer.cpp#L2790-L2809
[groups]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/ElegooSlicer.cpp#L3254-L3269
[omit]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PresetBundle.cpp#L4167-L4185
[mapping]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/ElegooSlicer.cpp#L6025-L6040
[calc]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/ElegooSlicer.cpp#L3463-L3496
[rules]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/resources/profiles/Elegoo/flush/flush_volumes.json
[formula]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/FlushVolCalc.cpp#L60-L147
[minimum]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/slic3r/GUI/Plater.cpp#L773-L836
[ecc]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/resources/profiles/Elegoo/machine/ECC/Elegoo%20Centauri%20Carbon%200.4%20nozzle.json#L67-L68
[ecc2]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/resources/profiles/Elegoo/machine/ECC2/Elegoo%20Centauri%20Carbon%202%200.4%20nozzle.json#L91-L92
[offset]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/GCode.cpp#L8194-L8205
[objects]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Print.cpp#L2301-L2309
[curl]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/PrintObject.cpp#L897-L911
[estimate]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Support/SupportSpotsGenerator.cpp#L100-L208
[warning]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/libslic3r/Support/SupportSpotsGenerator.hpp#L19-L35
[build]: https://github.com/elegooofficial/ElegooSlicer/blob/3f1042e9e44c4ad10a721d7c9432c8fe15205202/src/CMakeLists.txt#L7-L19
