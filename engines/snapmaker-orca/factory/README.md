# Snapmaker Orca 2.4.3: U1 system presets

**Historical only.** Commands and build files refer to the
[retired experiments at `7e49db8`, not the current release control](../README.md).

**No-go.** `--factory` tests the manufacturer’s configuration code against its
Linux CLI. The separate [print pipeline](../pipeline/README.md) also slices
from source. Neither verifies printer firmware or qualifies a browser
engine. Keep the [existing refusal and frozen release
report](../README.md), including the startup macros targeting four tools.

From the root, with Python 3.11+, curl and native ARM64 Docker with
BuildKit and amd64 translation:

```sh
sh engines/snapmaker-orca/run.sh --factory
python3 -B -m unittest discover -s tools/ci/tests -p 'snapmaker*_test.py'
```

The first command includes the original raw and flattened controls.
To reuse downloads, set `SNAPMAKER_INPUTS` to an absolute directory with
`snap.tgz`, `profiles.tgz` and `vendor.AppImage`. The same checks apply;
missing or changed files fail without fallback. Exit 0 means the
differences and errors reproduced. The unit tests are offline and need
no Docker.

## Which firmware dialect?

**Klipper for these settings.** The [release CLI][cli] loads individual
files, not a vendor bundle. The U1 0.4 mm leaf names a parent but has no
`gcode_flavor`. Without parents, [the default][default] is `gcfMarlinLegacy`
(`marlin`), **not** evidence of the U1 factory choice. Despite its name,
[fdm_klipper][root] also says `marlin`. Both [fdm_toolchanger][toolchanger]
and [fdm_U1][u1] explicitly say `klipper`.

The [probe](probe.cpp) calls Snapmaker’s [system loader][loader] on the
whole catalog. It [deserializes each profile][apply] before applying it
to its parent and normalizing the result. No stock preset, Python overlay,
user config or cross-vendor base. Require the exact system printer,
its default process and single default filament and the manufacturer’s
printer compatibility check. Compare [full_config()][full] on Textured
PEI with one PLA to the release’s [project settings export][export].
The release receives the three *individual* [native serializations][save],
not the probe’s combined config. Restore only collection type and the
resolved filament ID. Check the [input and output pins](pins.json).

The loader returned **412** instantiated presets, zero reported
substitutions with substitution disabled and `has_errors()` false.
Machine/process/filament setting IDs: `SM_U1 / GP004 / GFSL991`.
The PLA leaf has no `filament_id`. [Snapmaker falls back][apply] to
`setting_id`, so the filament ID is `GFSL991`, not the CLI control’s
empty string. Neither source nor release needs a material account.

## Where did the 56 differences go?

The [comparison](../../../qualification/snapmaker/factory.py) reruns
the 606-key raw and 607-key flattened CLI exports. For **all 56**
differences, not just the examples in [native.json](../native.json):

| Keys | Result against the flattened export |
| ---: | --- |
| 40 | Exactly equal in source and factory-fed CLI, including `klipper`, tower enabled before slicing, `single_extruder_multi_material=0` and grid infill. |
| 15 | Both give the same value **twice** rather than once. For example `default_acceleration` goes from raw `[500]` to flattened `[10000]` to `[10000,10000]`. |
| 1 | Only the two CLI exports with parents carry `compatible_printers_condition=""`. Absent in the raw export and in `full_config()`. |

The [process leaf][flow] declares `standard,high_flow`. [Normalization][normalize]
pads [process flow vectors][options] for those two variants, not for
two materials or two extruders. An equal first value is not vector
equality. Across the **whole** flattened vs factory-fed CLI export,
58 keys differ: 43 singleton-to-pair repetitions, `nozzle_volume_type`
repeated four times, the filament ID and 13 extra defaults (print-host
fields, pellet mode, thumbnail format and upward compatibility). The
host, user, password and API key fields are empty; no user inputs.

**Source vs factory-fed CLI: 612 equal of 620 union keys.** Compare
presence, scalar values, templates, vector lengths and order, with
no normalization of the exports. Source has 615 keys. The eight
differences are checked, not exempted:

- Five CLI-only keys: the empty condition above, `inherits_group`,
  `different_settings_to_system`, `compatible_machine_expression_group`
  and `compatible_process_expression_group`. [Source][full] erases
  the condition and omits all-empty groups; the CLI creates [preset
  slots][slots] and [expression slots][expressions].
- `filament_multi_colors`: `["#F2754E"]` vs `[""]`. [Source][colors]
  aligns the project’s empty multi-color field to the default filament
  color. No explicit color was supplied; the release still warns.
- `nozzle_volume_type`: one `standard` vs four. [Preset normalization][normalize]
  sizes the machine vector to four extruders. The CLI gets that vector.
  [Project defaults][project] include this option and are applied after
  the machine in `full_config()`, restoring [the singleton][nozzle].
- `overhang_totally_speed`: `["10","10"]` vs `["10"]`. Source pads
  this process vector, but [legacy handling][ignore] discards that same
  key on load. The release has [the singleton default][speed].

The factory-fed 70,692-byte G-code still says `klipper`. The config
block changes (including `GFSL991` and all four nozzle types), but the
**executable block is byte-identical** and the original diagnostics,
plate warning, 15 layers, 65/220 °C, T0, tower off, 91.87 mm / 0.27 g
and 2m 3s reproduce. Check the whole timestamp-normalized output as
well. This one PLA box does not exercise high flow, tool changes,
colored materials, or the missing plate/project setup. Do not use the
flattened export as a substitute or extrapolate from the common commands.

## Why does the CLI say it cannot create exclusion triangles?

[fdm_toolchanger][toolchanger] gives `bed_exclude_area=["0x0"]`.
[The CLI][shape] passes this to the plate even for settings export.
[PartPlate][polygon] rounds a four-point rectangle; otherwise it appends
each point directly. One point makes a nonempty contour but no triangle.
The [same tessellator][tess] invoked by [3DBed][bed] returns zero vertices
in the probe. This fails model initialization, which [logs an error][error].
No GL session is needed to test that step.

Positive control: `(2,2), (12,2), (2,12)` mm, counter-clockwise and
away from the box. The source produces three vertices. In a separate
**export only**, change just the machine exclusion to these points.
Require only `bed_exclude_area` to differ and only the exclusion error
to disappear. The missing-color warning stays. Never slice the changed
bed, skip the original diagnostic or infer that the point is a safe
sentinel. This tests display geometry, not collision checks or motion.

## Scope and reproduction limits

The [release inventory](../Dockerfile) and source build (`Dockerfile`)
check a common path-and-SHA-256 inventory of all 587 JSON files under
`Snapmaker/`, not just selected parents. The separate `Snapmaker.json`
index is among the [original pins](../u1.sha256). Five files are outside
its 582 entries; byte agreement does not mean every file is instantiated.
Only the original resources enter the CLI search path.

The narrow link (`CMakeLists.txt`) uses the manufacturer’s version header
and bundled semver, libigl headers and GLU tessellator. As in the
[ELEGOO probe](../../elegoo-slicer/factory/README.md), include
`TriangleSelector.hpp` instead of the STEP/OCCT-dependent `Model.hpp`
and keep only the prefix of `Flow.cpp` needed for placeholder width
calculations, not `PrintObject` support flows. Retire these adaptations
when a headless config target is available. No changes to loader,
normalization, compatibility, serializer or tessellation algorithms.
Debian Bookworm by digest, signed main and security snapshots (2026-12-20;
historical security metadata expiry disabled, signatures required), CA
bootstrap and package inventory are pinned. GCC 12.2, C++17, CMake
3.25.1, Ninja 1.11.1, Boost 1.81, Eigen 3.4, Cereal 1.3.2, TBB 2021.8
and OpenSSL 3.0.22 describe this probe, not the publisher’s build.

Compile serially in a non-root, read-only, offline container with no
host mounts, dropped capabilities, no new privileges, two CPUs, 5 GiB
RAM, 128 PIDs, 1 GiB executable tmpfs and 900 s overall. Verify (`build.sh`)
the ELF before loading and the 16-entry loader manifest before the 30 s run.
Transfer only settings through temporary JSON and stdin. Two fresh
release containers retain [the existing limits](../README.md#manufacturer-only).
No desktop, network service, account, printer, Flatpak or browser.
Keep the [source-offer and profile rights blockers](../README.md#port-and-source-offer-review);
also review the linked [GLU tessellator][glu] (SGI Free Software
License B 2.0, Silicon Graphics 1991–2000) and retain its notices.

[cli]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/Snapmaker_Orca.cpp#L1700-L1750
[default]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PrintConfig.cpp#L3353-L3384
[root]: https://github.com/Snapmaker/snapmaker-profiles/blob/655b5b7f1711d1aa64d5fd00e061ba76514b0e4c/Snapmaker/machine/fdm_klipper.json#L16
[toolchanger]: https://github.com/Snapmaker/snapmaker-profiles/blob/655b5b7f1711d1aa64d5fd00e061ba76514b0e4c/Snapmaker/machine/fdm_toolchanger.json#L6-L53
[u1]: https://github.com/Snapmaker/snapmaker-profiles/blob/655b5b7f1711d1aa64d5fd00e061ba76514b0e4c/Snapmaker/machine/fdm_U1.json#L6-L7
[loader]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PresetBundle.cpp#L3155-L3759
[apply]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PresetBundle.cpp#L3459-L3575
[full]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PresetBundle.cpp#L2472-L2795
[export]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/Snapmaker_Orca.cpp#L4761-L4765
[save]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Config.cpp#L1528-L1569
[flow]: https://github.com/Snapmaker/snapmaker-profiles/blob/655b5b7f1711d1aa64d5fd00e061ba76514b0e4c/Snapmaker/process/0.20mm%20Standard%20%40Snapmaker%20U1%20%280.4%20nozzle%29.json#L43
[normalize]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Preset.cpp#L384-L472
[options]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PrintConfig.cpp#L7585-L7644
[slots]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/Snapmaker_Orca.cpp#L2435-L2438
[expressions]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/Snapmaker_Orca.cpp#L2724-L2740
[colors]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PresetBundle.cpp#L116-L140
[project]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PresetBundle.cpp#L205-L305
[nozzle]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PrintConfig.cpp#L4216-L4227
[ignore]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PrintConfig.cpp#L7870-L7892
[speed]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/PrintConfig.cpp#L1365-L1375
[glu]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/deps_src/glu-libtess/src/tess.c#L1-L28
[shape]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/Snapmaker_Orca.cpp#L3054-L3113
[polygon]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/slic3r/GUI/PartPlate.cpp#L3104-L3224
[tess]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/libslic3r/Tesselate.cpp#L226-L235
[bed]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/slic3r/GUI/3DBed.cpp#L35-L42
[error]: https://github.com/Snapmaker/OrcaSlicer/blob/4e2cec3ab81a332c18b27d05e69ddbc63438189a/src/slic3r/GUI/PartPlate.cpp#L748-L753
