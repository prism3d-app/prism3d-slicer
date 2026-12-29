# Prepare a plate with protocol 1

An application sends JSON control messages and supplies binary mesh handles
separately. There are no editor objects, paths, callbacks or C++ pointers on
the wire. The [public entry point](../packages/protocol/index.ts) needs
Web Crypto, not the Prism3D shell. See the [triangle adapter and fixtures](../packages/protocol/plate.test.ts)
for a complete example with two materials, paint and a modifier.

## Requests

Each request is a closed UTF-8 JSON object of at most 1 MiB. Include
`protocol: 1`, `op` and a caller-assigned invocation `id`. IDs and mesh
handles are 1–128 ASCII letters, digits, dots, underscores or hyphens,
starting with a letter or digit. Use a fresh invocation ID for each job.

| `op` | Additional fields | Effect of `prepareRequest` |
| --- | --- | --- |
| `describe` | None | Return the host's description of one resolved combination, including target, format, capabilities, tool count, byte limits and supported native settings. |
| `validate` | `selection`, `plate`, `overrides` | Check the exact [selection](recipe-identity.md), resolve profiles and return effective settings and a new recipe. |
| `slice` | `recipe`, `plate`, `overrides` | Recheck selection and all three content digests. Only on success return the adapter input and a local `readMesh(handle)` accessor. |
| `cancel` | None | Identify the invocation to stop. The client must match the ID to a live job, terminate it and discard late replies. |

The host supplies an independently resolved `EngineDescription`. Only
`validate` and `slice` need a verified `ProfileCatalog` and a map of binary
views. Descriptions and cancellation never read those inputs. For example:

```ts
import { prepareRequest } from "@prism3d/slicer/protocol";

const common = { protocol: 1, plate, overrides };
const inputs = { catalog, meshes };
const checked = await prepareRequest(JSON.stringify({
  ...common, op: "validate", id: "check-1", selection: engine.selection,
}), engine, inputs);
if (checked.op !== "validate") throw Error("Unexpected response");

// On a later explicit slice, re-resolve host access and supply current inputs.
const job = await prepareRequest(JSON.stringify({
  ...common, op: "slice", id: "slice-1", recipe: checked.recipe,
}), currentEngine, currentInputs);
if (job.op === "slice") adapter.run(job);
```

The decoder does not start a worker or grant access. The host must verify
package approval and qualification separately. Enforce `maxOutputBytes`
during export, not just on the completed artifact. The runtime owns
progress, interruption, disposal and result delivery.

## Plate

`plate` has `id`, `units: "mm"`, `materials`, `objects` and `layerHeights`.
Send empty arrays or maps for unused collections. All indices are zero-based.

- `materials[i]` is the tool number for native filament slot `i`. The
  number of entries must match the ordered filament pins. Tools can repeat.
- Each object has `id` and `parts`, including at least one solid. Object and
  part IDs are unique together within the plate. Each part has `id`, `kind`,
  `mesh`, `transform`, `material` and `paint`. A `solid` selects a material
  index. A `modifier` or `negative` volume has null material and no paint.
- `transform` is a nonsingular row-major 3×4 affine matrix from local mesh
  coordinates to plate coordinates. Entries 3, 7 and 11 are translations.
  `paint` entries `{face, material}` assign a material to a unique triangle.
  `layerHeights` entries `{z, height}` specify positive heights beginning at
  strictly increasing, nonnegative plate Z positions.
- `mesh` names a separate nonempty byte view containing unindexed triangles:
  three XYZ vertices per triangle, little-endian finite float32 (36 bytes).
  The aggregate size of distinct views by handle must fit `maxInputBytes`.
  Repeated handles reuse one snapshot. Reject missing, extra, shared-memory,
  partial and nonfinite inputs. `readMesh` gives an owned copy. Mesh repair,
  build-volume checks and printability are not implied.

## Native settings and identity

`overrides` has `distributionId`, `machine`, `process`, `filaments` (one map
per slot) and `local` (sparse process overrides by object or part ID).
The caller verifies catalog bytes and the selected preset-chain digests.
The resolver checks the distribution and catalog pin, follows parents only
within the selected namespace, and rejects duplicate, missing or cyclic
references. Precedence is adapter defaults, ancestors, child, plate
overrides, then object and part. Effective local changes stay sparse.

Only adapter-declared boolean, bounded numeric and enumerated native values
are allowed. `requires` is a same-scope equality check after overrides, not
an expression. No scripts run. The adapter must declare optional geometry
features and local settings explicitly. Failures report `PlateError.reason`
and `at` or a `RecipeError` for incompatible pins. Keep the source intact;
never retry with another engine or upload on refusal.

The recipe uses SHA-256 of compact UTF-8 JSON for the normalized plate,
effective settings and explicit overrides separately. Use the decoder's
field order and ECMAScript JSON string and number encoding. Sort dictionary
keys by UTF-16 code unit before serialization (integer keys serialize first
in ascending order). Arrays retain their order. The plate appends `meshes`
in first-use order, each `{handle, bytes, sha256}` covering the exact view.
The invocation ID is not an input pin. Identical effective values with
different explicit overrides intentionally produce different recipes.
