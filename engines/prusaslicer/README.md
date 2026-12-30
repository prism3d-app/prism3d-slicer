# PrusaSlicer 2.9.8 — native adapter experiment

This is a Linux ARM64 test port for [#24](https://github.com/prism3d-app/prism3d-slicer/issues/24),
not a qualified package, a desktop launcher, a server executor or an independent
reference. Do not offer these results to a printer. There is **no browser
candidate** here. Keep both shells disabled pending [#7](https://github.com/prism3d-app/prism3d-slicer/issues/7)
and [#13](https://github.com/prism3d-app/prism3d-slicer/issues/13).
See [SLC-0001](../../docs/adr/0001-headless-plate-contract.md),
[SLC-0002](../../docs/adr/0002-distribution-adapters.md) and
[SLC-0003](../../docs/adr/0003-native-reference.md).

## Reproduce

From the repository root with Python 3.11+, curl and native Linux ARM64
Docker with BuildKit:

```sh
python3 -B -m unittest tools.ci.tests.prusa_selection_test
sh engines/prusaslicer/verify.sh
```

The fast tests use a synthetic INI and check selection refusals without
an engine. Only the second command builds and runs **real** PrusaSlicer.
Acquisition fetches public source archives and signed Debian packages.
Never run an upstream installer. Source builds run offline with at most
two compiler jobs. The test image contains the linked harness, runtime
libraries, a toolchain inventory and one profile INI. It runs unprivileged
without network, host mounts, capabilities or writable root, with one CPU,
1 GiB RAM, 32 MiB disposable `/tmp`, 32 PIDs and a 360 s harness timeout.
Check [candidate pins](candidate.sha256) before execution; `build.sha256`
also covers the staged libraries and profile. Reject drift, don't regenerate
the pins without a new build review.
Only hashes, estimates and test diagnostics leave the container. The
temporary tag is removed, not the shared BuildKit cache.

## Binding

Use `prism3d::prusa::slice(plate, maxOutputBytes, host)` from
[binding.hpp](binding.hpp) in a single translation unit. The private
[plate view](selection.hpp) represents a prepared millimetre mesh, not
an imported project. It borrows XYZ storage for the invocation. Admit
one solid part touching the bed, up to 100,000 triangles, one PLA slot,
tool 0, 400 µm, no painting, modifiers, layer changes or user overrides.
The eventual worker must refuse unrepresentable input **before** projection
into this view. There is no path, arbitrary settings or script parameter.

| Native printer | Stock print | Prusament PLA | Bed / nozzle °C |
| --- | --- | --- | --- |
| Prusa CORE One L HF0.4 nozzle | 0.20mm SPEED @COREONEL HF0.4 | @COREONE HF0.4 | 60 / 230 |
| Original Prusa MK4S HF0.4 nozzle | 0.20mm SPEED @MK4S HF0.4 | @MK4S HF0.4 | 60 / 230 |
| Original Prusa MINI & MINI+ Input Shaper | 0.20mm SPEED @MINIIS 0.4 | @MINIIS | 60 / 220 |

The MK4S INI names `Prusament PLA @HF0.4` as its default, but the
parent's compatibility condition excludes MK4S. The native test refuses
that pair. Select its explicit MK4S child above, never auto-substitute.

- `supports` matches entire rows, not families, aliases or a cross-product.
  `setup` loads the system bundle without substitutions. Prusa's
  `PresetBundle` flattens each kind independently, including ordered
  multiple inheritance. Require exact system names after selection (the
  native method can fall back), native compatibility, one extruder and
  validated `full_config_secure()`. Set only `binary_gcode` according to
  `Format::gcode` or `Format::bgcode`. No Orca translation, arrangement,
  post-processing scripts or ASCII-to-binary conversion.
- [Shared lifecycle](../../families/slic3r/README.md) and default millimetre
  placement, no coordinate override. `begin_part` detects reflection;
  `triangle` preserves face order and reverses winding if needed. Reject
  degenerate, non-positive volume, open or out-of-bed input. Build one
  native model instance and call `Print::apply`, `validate`, `process`
  and `export_gcode`. Native status polls the same sticky stop as the
  shared job. Run serially in an isolated process, not concurrently.
- The sole local [patch](output.patch) changes the final stream open in
  `GCodeProcessor::post_process`. [The Linux stream](output.hpp) passes
  both text and LibBGCode writes through the bounded writer **before**
  mirroring accepted bytes for Prusa's BGCODE reread. Check close and
  export success. Prusa's intermediate ASCII `.tmp` is private scratch
  bounded separately by tmpfs, not the final artifact budget. Remove
  this hook when upstream offers a bounded final stream with reread.
  glibc `fopencookie` is **not** a WASM implementation.
- Return bytes, selected native IDs and format, normal-mode seconds,
  grams, validation and current print/object warnings, or only a typed
  refusal. No thumbnail renderer or preview. Cooperative stop checks are
  not a hard time limit. A production worker still needs independent
  authorization, catalog and module verification, exact recipe pins,
  limits, termination and safe diagnostic handling.

## Inputs and review

Official [release](https://github.com/prusa3d/PrusaSlicer/releases/tag/version_2.9.8)
[`9d6d12461f0ac466fa3f923a266a6ba818ef464a`](https://github.com/prusa3d/PrusaSlicer/tree/9d6d12461f0ac466fa3f923a266a6ba818ef464a),
no gitlinks. [Archive hashes](inputs.sha256) include Prusa's own pins
for LibBGCode, heatshrink and NanoSVG. [Dockerfile](Dockerfile) pins
the Debian base, signed package indexes and build options. The trixie
index is from the live mirror: if it rotates use the identical signed
snapshot from `20261228T000000Z`, not a refreshed checksum. Only the
security snapshot disables index expiry, not signature or hash checks.
Ordered zero-fuzz patches from Debian `slic3r-prusa_2.9.8+dfsg-1` adapt
CGAL property maps and locate Z3; remove when supported upstream. The
CGAL patch also touches GUI/test files that aren't built. Then apply the
stream hook. Build `libslic3r`, not the upstream executable; GUI, desktop
integration, STEP and upstream tests off. No proof of WASM import safety.

Catalog `resources/profiles/PrusaResearch.ini`, version `2.4.14`, SHA-256
`a6155d92471d3b0ae11bed051bb04a4c1157fd6b05fef22416eafd12bce9c839`.
No live index or updates. [Independent input audit](profiles.py) follows
the printer defaults (with the explicit MK4S choice above) through each
kind's ordered parents and probes stock values. Its hashes cover compact
sorted-key JSON of parent-first
`[section, raw options]` lists including repeated ancestors. These are
input pins, not normalized configuration hashes or an independent slice.

Retain upstream [AGPLv3 license](https://github.com/prusa3d/PrusaSlicer/blob/9d6d12461f0ac466fa3f923a266a6ba818ef464a/LICENSE),
Prusa and Slic3r credits, and modification notices. Review Debian
`debian/copyright`, bundled headers, linked libraries, per-header CGAL
terms, LibBGCode and compressor notices and separate preset/template
rights before any redistribution. No source offer, relinking review,
trademark permission or release approval inferred.

## Evidence boundary

[check.cpp](check.cpp) places a 10 × 8 × 3 mm box at (33, 27, 0).
It calls the reusable suite with the real binding for each selection,
using the first slice's exact length to exercise zero, half, one-byte-short
and exact limits. It checks cleanup, revocation, cancellation at all five
milestones and successful retry. The test reads real text or verifies
checksums and decodes actual BGCODE with pinned LibBGCode. This is not an
independent decoder. Timestamps vary; per-run output hashes are evidence,
not a repeatability guarantee.

Observed stock box exports, not limits or promised results. Both formats
gave the same estimates for each target. No warning was observed on these
fixtures; this does not validate delivery of a nonempty warning.

| Printer | G-code bytes | BGCODE bytes | Seconds | Grams |
| --- | ---: | ---: | ---: | ---: |
| COREONEL | 49,850 | 13,214 | 113.261 | 0.282868 |
| MK4S | 48,143 | 12,995 | 106.724 | 0.288833 |
| MINIIS | 46,797 | 12,065 | 168.958 | 0.297333 |

Still needed: independently built same-source reference and effective
configuration comparison, a bounded browser port and trusted protocol
worker, fixture and stress matrix, measured cancellation and recovery,
multi-material decisions, warning and preview tests and both-shell
acceptance on the same approved bytes. No release or host enablement.
