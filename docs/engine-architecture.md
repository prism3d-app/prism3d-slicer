# Headless slicing engines and manufacturer forks

**Status: proposed.** This is a target architecture, not a supported-engine
list. The [stock Orca experiment](orca-wasm-smoke.md) is frozen evidence,
not the public interface. Production WASM work is paused pending an explicit
restart. One [headless platform epic](https://github.com/prism3d-app/prism3d-slicer/issues/4)
tracks the SDKs and engine extensions. Its [Beta acceptance feature](https://github.com/prism3d-app/prism3d-slicer/issues/5)
requires the same five qualified packages in a standalone consumer and both
Prism3D shells. This is one delivery goal, not one version or binary.

The [local decision records](adr/README.md) explain the
[plate contract](adr/0001-headless-plate-contract.md),
[distribution identities](adr/0002-distribution-adapters.md) and
[qualification gates](adr/0003-native-reference.md).
Compare the [test harness](https://github.com/prism3d-app/prism3d-architecture/blob/main/docs/diagrams/experiment.md)
with the [target runtime](https://github.com/prism3d-app/prism3d-architecture/blob/main/docs/diagrams/target.md).

## What counts as an engine?

Give each independently maintained slicer distribution its own stable ID.
The printer is a target, not an engine. A family tells maintainers where
they might share code; it grants no compatibility.

| Example | What changes | What to qualify |
| --- | --- | --- |
| [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer) with a Snapmaker U1 preset | Target and native settings | Stock Orca build and exact U1 profile chain |
| [Snapmaker Orca](https://github.com/Snapmaker/OrcaSlicer) on the same U1 | Distribution, source and release stream | Manufacturer build against its own matching native reference |
| A manufacturer supplies only profiles for stock Orca | Versioned data, not executable code | Explicitly compatible stock builds with that catalog |
| Threaded instead of serial WASM | Build, imports and runtime requirements | That variant on its supported browser configurations |

For example, `orca` and `snapmaker-orca` could both offer a preset named
`Snapmaker U1 (0.4 nozzle)`. Even identical release numbers or preset names
must not collide. No alias from one engine to the other, implicit profile
inheritance across distributions or automatic fallback. A vendor-branded
download alone is not evidence of a new engine or a compatible profile pack.

## One public contract, separate implementations

1. **Describe.** The headless client negotiates a versioned, language-neutral
   protocol. Report supported targets, nozzles, input features, outputs,
   resource requirements and native settings as data. Include type, units,
   scope, constraints, dependencies, defaults and provenance.
2. **Prepare.** Validate one immutable plate with units, stable object IDs,
   geometry, transforms, modifiers, painted regions, layer changes and tool
   assignments. Resolve the selected distribution's machine, process and
   filament inheritance and namespaced overrides. Return unsupported data
   explicitly. Never execute project scripts or accept host paths.
3. **Slice.** Pass bounded binary handles separately from control messages.
   Report progress, warnings, cancellation and typed failures by invocation.
   Return only a complete G-code, binary G-code or sliced 3MF artifact with
   length, digest, recipe and known estimates. Reject stale replies. Dispose
   of the job without losing the caller's model.

## Two SDKs for different callers

The **public slicing SDK** lets applications exercise the contract above.
It must run without Prism3D, the Extension Store, a UI framework,
credentials or printer access. Use a minimal automated consumer, not a
playground. Prism3D owns the editor, plate scheduling, preview, consent,
authorization, persistence and printing. See the host's
[slicing](https://github.com/prism3d-app/prism3d/blob/main/docs/adr/0034-slicing.md)
and [SDK](https://github.com/prism3d-app/prism3d/blob/main/docs/adr/0037-slicing-sdk.md)
decisions.

The **Slic3r adapter SDK** lets engine authors implement that protocol.
It provides a default sequence for validation, setup, slicing, export
and cleanup. An extension binds its upstream model, configuration, print
and export APIs. It can override compatible defaults at documented
extension points, not bypass cancellation, limits or cleanup. Preserve
native setting semantics and refuse unsupported data.

For example, Snapmaker Orca can reuse stock Orca mesh conversion while
resolving its own presets. Compile each extension against its own pinned
upstream. Loading Snapmaker Orca requires neither stock Orca nor a separate
Slic3r runtime. An unrelated engine can implement the plate protocol directly.

## Build, select and reopen

Keep these identities independent in package manifests and result recipes:

- **Protocol:** negotiated version and capability semantics.
- **Engine:** distribution ID, official source repository, upstream release
  and immutable commit. Optional lineage metadata is informational.
- **Build:** adapter revision, reviewed patches, dependencies, toolchain,
  flags, execution target, runtime requirements and exact artifact digest.
- **Profiles:** compatible distribution and build constraints, catalog
  revision and digests of resolved presets, including inherited inputs.

Bind the selection to the input digest, printer and nozzle, effective
settings, overrides and output identity. A new build or catalog makes a new
recipe. Reopening an existing recipe checks its exact pins and current
approval. If missing or revoked, keep the plate editable and explain the
problem. A deliberate switch preserves original settings, revalidates the
plate and marks old output stale. Do not infer authority from an imported
3MF's generator metadata.

Browser WASM and optional native execution are targets, not separate engine
brands. Reuse adapter logic where practical, but qualify each target.
Serial wasm32 is a candidate, not a promise. Threaded builds need verified
browser capabilities and isolation; memory64 needs separate evidence.
An independent native comparison build is a test reference, not a server
executor. A server job requires separate approval, isolation and consent.

In Prism3D, [Extensions](https://github.com/prism3d-app/prism3d-extensions/issues/7)
verifies approved immutable packages. A slicer needs a separately reviewed
runtime with host-owned glue and an explicit import allowlist. Do not widen
`serial-v1` or run package JavaScript. Bound input, memory, scratch storage,
time and output **during writes**. Stop on cancellation, timeout or loss of
access. A failed slice cannot trigger an upload or a different engine.

## Onboard a manufacturer distribution

1. Identify the manufacturer-controlled upstream and a reproducible release.
   Pin source, submodules, dependencies, toolchain and profile resources.
   Review code and preset licenses, notices and corresponding source.
   Reject opaque binaries or required proprietary services. Supporting a
   vendor's fork does not mean maintaining a Prism3D fork.
2. Compare the manufacturer's configuration, geometry, export and template
   behavior with stock. Start with the adapter SDK defaults, isolate overrides
   and run the common conformance suite. Record why each patch is needed, its
   tests and when to remove it. Exclude desktop, cloud and device code.
3. Run the same neutral fixtures through each candidate and **its own**
   same-source native reference with matching effective settings. Use an
   independent execution path and check configuration against the upstream
   release, not just a shared helper. Cross-distribution differences are
   informative, not failures by themselves.
4. Gate each build, runtime, target, nozzle, profile set and output format.
   Compare placement, extrusion, tool changes, travel, temperatures,
   warnings and estimates. Separate repeatability from semantic tolerances;
   justify every tolerance. Block unexplained differences. Measure large
   jobs, interruption and recovery in real browsers.
5. Review signed package identity, source offer and compatibility separately
   from qualification. Updates, rollback and revocation apply to the exact
   distribution and build. Test two distributions side by side, including
   offline reopen and withdrawal of just one.

Beta Ready requires five independently qualified browser packages: stock
OrcaSlicer, Bambu Studio, PrusaSlicer, Snapmaker Orca and ELEGOO Slicer.
Use the [same U1 plate](https://github.com/prism3d-app/prism3d-slicer/issues/26)
to exercise stock OrcaSlicer and Snapmaker Orca.

For [ELEGOO Slicer](https://github.com/elegooofficial/ElegooSlicer), start
with Centauri Carbon and Centauri Carbon 2. Establish [native references](https://github.com/prism3d-app/prism3d-slicer/issues/29)
for each printer and [qualify the browser package](https://github.com/prism3d-app/prism3d-slicer/issues/30)
against the matching ELEGOO release. Include bed selection, wipe positions
and Carbon 2 multicolor flushing, tool mapping and estimates. A stock Orca
preset cannot satisfy these checks. A no-go blocks the affected target;
it does not authorize substitution.

## Proposed layout

```text
packages/{protocol,sdk,runtime,profiles,testing}/
families/slic3r/                     # adapter SDK, build tools and conformance tests
engines/orca/                         # stock distribution
engines/snapmaker-orca/               # separate source, adapter and profile pins
engines/elegoo-slicer/                # ELEGOO's FDM distribution
engines/{bambu-studio,prusaslicer}/
qualification/{fixtures,native,browser,comparisons,benchmarks}/
experiments/stock-orca-wasm/          # frozen proof, not a product
```

Keep per-distribution build recipes, ordered patches, tests and source
manifests together. Put the reusable U1 plate in qualification fixtures,
not in an engine name. Today `engines/orca/` still contains the experiment.
Reconcile its Docker targets, native comparison and fine-layer digests with
[the evidence PR](https://github.com/prism3d-app/prism3d/pull/1638) before
retiring the duplicate recipes. This repository alone should own experimental
builds. The application keeps its integration tests against pinned outputs.
Preserve reproduction commands and attribution.

The [no-go](https://github.com/prism3d-app/prism3d-slicer/issues/14#issuecomment-8193476459)
concerns stock Orca 2.5.5: commands diverged on six layers at both placements,
and nine knurls timed out at both tested layer heights. Firefox preview was
unavailable in the test container. Neither the smoke test nor matching
artifact hashes resolve those findings. No manufacturer fork was tested.

## Qualification handoff

Keep the original [native comparison](https://github.com/prism3d-app/prism3d/blob/a1c0f38856f0b2040f0ad836c25cec68a84881ea/docs/development/orca-u1-comparison.md)
and [browser limits](https://github.com/prism3d-app/prism3d/blob/a1c0f38856f0b2040f0ad836c25cec68a84881ea/docs/development/orca-browser-limits.md)
reproducible. They reference the application's comparison target, fine-layer
digest and fixtures, not just this repository's smoke build. Reproduce the
failures before changing inputs. A regression check must still reject
the old result even if a new candidate passes.

| Evidence | Producer | What a consumer can conclude |
| --- | --- | --- |
| Versioned plate messages, recipe pins and a standalone test adapter | SDK | A client can validate, cancel and recover without Prism3D. No engine has been qualified. |
| Defaults, an override and an intentionally broken test extension | Slic3r adapter SDK | The shared suite checks the lifecycle without waiting for production engines. Each real extension must then pass it separately. |
| Reviewed worker contract and synthetic signed package | Extensions and host | The host can grant or refuse access, load only the chosen package and discard a failed job. This is not a test of toolpath quality. |
| Immutable candidate and independent comparison report | Distribution adapter and qualification suite | Only the exact build, runtime, profiles, printer and output combinations that passed are eligible for host testing. |
| The same candidate exercised in Workspace and Workshop | Prism3D | The real result can be previewed, downloaded and reopened without a server job. This does not select a delivery channel or authorize release. |

Attach source, patch, toolchain and artifact identities, license and source
records, effective presets, fixture digests, browser versions, measured
limits and explained differences to the candidate. Record a refusal for
each failing combination, not a family-wide pass. A changed pin requires
new evidence. Do not substitute a different distribution, silently upload a
plate or use the optional server executor to turn a failure into a pass.
