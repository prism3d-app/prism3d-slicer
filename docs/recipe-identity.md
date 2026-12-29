# Reopen one plate without changing its engine

`prepareRecipe` and `matchesResult` check identity only. They do not load an
engine, select a default, resolve presets, verify signatures or authorize a
job. Use the [plate protocol](plate-protocol.md) to resolve native settings
and bind them to the actual geometry.
The [U1 fixture](orca-wasm-smoke.md) is not an approved engine.

```ts
import { matchesResult, prepareRecipe } from "@prism3d/slicer/protocol";

// Resolve independently from current host policy and verified catalogs.
// Pass undefined if the exact selection is not available.
const prepared = prepareRecipe(savedRecipe, availableSelection);
const sameResult = matchesResult(savedResult, prepared, measuredOutput);
```

## Protocol 1

The [wire fields](../packages/protocol/recipe.ts) are closed JSON objects.
Use positive safe integers for byte counts and nozzle size in micrometres.
Digests are lowercase hex SHA-256; the upstream commit is a full 40-character
Git revision. Compare strings exactly. Object member order does not matter;
the order of filament slots does.

| Pin | Contents |
| --- | --- |
| `selection.distribution` | Stable ID, official repository, release and commit. Family and display labels are descriptive metadata outside the recipe. |
| `selection.build` | Independent package ID and version, manifest digest, adapter and artifact digests, runtime variant. The manifest binds the build inputs. |
| `selection.profiles` | Owning distribution, catalog version and digest, native machine, process and ordered filament IDs with digests covering their complete inheritance chains. |
| `selection.target` and `selection.format` | Printer target, nozzle size and requested output format. A printer name never identifies the engine. |
| `plateSha256`, `settingsSha256`, `overridesSha256` | Content references to the immutable plate, resolved native settings and explicit overrides. Retain the exact bytes alongside the recipe, including an explicit empty override set. |
| `output` | Byte count and digest of the complete output, stored alongside `recipe` in a `SliceResult`, never part of the pre-execution request. |

Before calling `prepareRecipe`, independently resolve a compatible selection
for the requested target and check the referenced input bytes. Never use the
document itself as `availableSelection`. A `RecipeError` indicates a missing
or malformed pin, unsupported protocol, foreign profile, unavailable package
or changed selection. Preserve the editable plate on refusal.

`matchesResult` compares the saved recipe to the prepared snapshot and the
saved output identity to the caller's measurement of the actual bytes. A
match does not establish provenance, current permission or printer safety.

## Explicit switch

Keep the old recipe and native settings under their original distribution.
If the user picks another engine, resolve that engine's own profiles and
revalidate the plate and overrides. Create a **new** recipe and mark the
old result stale for that selection; never relabel old presets or overwrite
the previous result. The [collision tests](../packages/protocol/recipe.test.ts)
use two distributions with the same U1 names and release to exercise this
case. Neither a refusal nor a switch sends the plate to a server.
