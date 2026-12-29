import { capturePlate, type PlateCapabilities } from "./plate";
import { resolveProfiles, type ProfileCatalog, type Setting } from "./profiles";
import { prepareRecipe, readSelection, requireSelection, type ResolvedSelection, type SliceRecipe } from "./recipe";
import { contentDigest, fields, identifier, record, refuse } from "./wire";

export { prepareRecipe, matchesResult, RecipeError, type ResolvedSelection, type SliceRecipe, type SliceResult } from "./recipe";
export { PlateError, type Refusal } from "./wire";
export type { PlateCapabilities, PlateFeature } from "./plate";
export type { ProfileCatalog, Setting } from "./profiles";

export interface EngineDescription extends PlateCapabilities {
  /** One independently resolved combination, not a list of interchangeable builds. */
  readonly selection: ResolvedSelection;
  readonly settings: readonly Setting[];
  readonly maxOutputBytes: number;
}

export interface PlateInputs {
  readonly catalog: ProfileCatalog;
  readonly meshes: ReadonlyMap<string, Uint8Array>;
}

export const MAX_CONTROL_BYTES = 1024 * 1024;

function parseControl(json: string) {
  if (typeof json !== "string") refuse("invalid-message", "control");
  if (json.length > MAX_CONTROL_BYTES || new TextEncoder().encode(json).length > MAX_CONTROL_BYTES) {
    refuse("limit", "control");
  }
  let value: unknown;
  try {
    value = JSON.parse(json);
  } catch {
    refuse("invalid-message", "JSON");
  }
  return record(value, "control");
}

function envelope(json: string, available: ResolvedSelection) {
  const raw = parseControl(json);
  if (raw["protocol"] !== 1) refuse("protocol", "protocol");
  const id = identifier(raw["id"], "id");
  const op = raw["op"];
  if (op === "validate") {
    const { selection, plate, overrides } = fields(raw, "control", "protocol", "id", "op", "selection", "plate", "overrides");
    const selected = requireSelection(readSelection(selection), available);
    return { id, op, selected, saved: undefined, plate, overrides } as const;
  }
  if (op === "slice") {
    const { recipe, plate, overrides } = fields(raw, "control", "protocol", "id", "op", "recipe", "plate", "overrides");
    const saved = prepareRecipe(recipe, available);
    return { id, op, selected: saved.selection, saved, plate, overrides } as const;
  }
  fields(raw, "control", "protocol", "id", "op");
  if (op === "describe") return { id, op } as const;
  if (op === "cancel") return { id, op } as const;
  refuse("invalid-message", "op");
}

function checkDigests(saved: SliceRecipe, actual: SliceRecipe) {
  if (saved.plateSha256 !== actual.plateSha256) refuse("stale-recipe", "plate");
  if (saved.settingsSha256 !== actual.settingsSha256) refuse("stale-recipe", "settings");
  if (saved.overridesSha256 !== actual.overridesSha256) refuse("stale-recipe", "overrides");
}

/** Decode one protocol-1 control message. No worker, storage or network access. */
export async function prepareRequest(json: string, engine: EngineDescription, inputs?: PlateInputs) {
  const request = envelope(json, engine.selection);
  const { id, op } = request;
  if (op === "cancel") return Object.freeze({ protocol: 1, id, op });
  const { maxOutputBytes } = engine;
  if (!Number.isSafeInteger(maxOutputBytes) || maxOutputBytes <= 0) refuse("limit", "maxOutputBytes");
  if (op === "describe") {
    const { features, tools, maxInputBytes, settings } = engine;
    const description = structuredClone({
      selection: readSelection(engine.selection), features, tools, maxInputBytes, maxOutputBytes, settings,
    });
    return Object.freeze({ protocol: 1, id, op, description });
  }
  if (!inputs) refuse("invalid-message", "inputs");
  const { selected, saved } = request;

  // Snapshot all caller-owned inputs before yielding to the digest operations.
  const snapshot = capturePlate(request.plate, engine, inputs.meshes);
  const { settings, overrides } = resolveProfiles(
    selected, engine.settings, inputs.catalog, request.overrides, snapshot, engine.features.includes("localSettings"),
  );
  const meshes = await snapshot.buffers.pins();
  const plate = Object.freeze({ ...snapshot.plate, meshes });
  const [plateSha256, settingsSha256, overridesSha256] = await Promise.all([
    contentDigest(plate), contentDigest(settings), contentDigest(overrides),
  ]);
  const recipe = Object.freeze({ selection: selected, plateSha256, settingsSha256, overridesSha256 });
  if (saved) checkDigests(saved, recipe);
  if (op === "validate") return Object.freeze({ protocol: 1, id, op, recipe, settings });
  return Object.freeze({ protocol: 1, id, op, recipe, settings, plate, maxOutputBytes, readMesh: snapshot.buffers.readMesh });
}

export type PreparedRequest = Awaited<ReturnType<typeof prepareRequest>>;
