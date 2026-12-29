import type { capturePlate } from "./plate";
import type { ResolvedSelection } from "./recipe";
import { fields, list, record, refuse } from "./wire";

type Scope = "machine" | "process" | "filament";
type Scalar = number | boolean | string;
type Values = Readonly<Record<string, Scalar>>;

/** An allowlist from the adapter, never definitions supplied by an imported project. */
export type Setting = {
  readonly scope: Scope;
  readonly key: string;
  readonly default?: Scalar;
  readonly requires?: { readonly key: string; readonly equals: Scalar };
} & (
  | { readonly type: "number"; readonly min: number; readonly max: number; readonly unit: string }
  | { readonly type: "boolean" }
  | { readonly type: "choice"; readonly choices: readonly string[] }
);

interface Preset {
  readonly scope: Scope;
  readonly id: string;
  readonly sha256: string;
  readonly parent?: string;
  readonly values: Values;
}

/** Supplied after the host verifies the catalog and its resolved preset pins. */
export interface ProfileCatalog {
  readonly distributionId: string;
  readonly catalogSha256: string;
  readonly presets: readonly Preset[];
}

function accepts(rule: Setting, value: unknown): value is Scalar {
  switch (rule.type) {
    case "number":
      return typeof value === "number" && Number.isFinite(value) && value >= rule.min && value <= rule.max;
    case "boolean":
      return typeof value === "boolean";
    case "choice":
      return typeof value === "string" && rule.choices.includes(value);
    default:
      return false;
  }
}

function presetIndex(scope: Scope, catalog: ProfileCatalog) {
  const presets = new Map<string, Preset>();
  for (const preset of catalog.presets) {
    if (preset.scope !== scope) continue;
    if (presets.has(preset.id)) refuse("invalid-profile", preset.id);
    presets.set(preset.id, preset);
  }
  return presets;
}

function ancestors(leaf: Preset, presets: ReadonlyMap<string, Preset>) {
  const chain = [leaf];
  const seen = new Set([leaf.id]);
  let current = leaf;
  while (current.parent !== undefined) {
    const parent = presets.get(current.parent);
    if (!parent || seen.has(parent.id)) refuse("invalid-profile", current.parent);
    seen.add(parent.id);
    chain.push(parent);
    current = parent;
  }
  return chain.reverse();
}

function namespace(scope: Scope, definitions: readonly Setting[], catalog: ProfileCatalog) {
  const rules = new Map<string, Setting>();
  const presets = presetIndex(scope, catalog);
  const defaults = new Map<string, Scalar>();
  for (const rule of definitions) {
    if (rule.scope !== scope) continue;
    if (rules.has(rule.key)) refuse("invalid-setting", rule.key);
    rules.set(rule.key, rule);
    if (rule.default !== undefined) {
      if (!accepts(rule, rule.default)) refuse("invalid-setting", rule.key);
      defaults.set(rule.key, rule.default);
    }
  }
  function checked(value: unknown): Values {
    const values = record(value, scope);
    const entries = Object.keys(values).sort().map((key) => {
      const rule = rules.get(key);
      if (!rule) refuse("unsupported-setting", `${scope}.${key}`);
      const setting = values[key];
      if (!accepts(rule, setting)) refuse("invalid-setting", `${scope}.${key}`);
      return [key, setting] as const;
    });
    return Object.freeze(Object.fromEntries(entries));
  }

  function combine(base: Values, changes: Values): Values {
    const result = { ...base, ...changes };
    for (const key of Object.keys(result)) {
      const condition = rules.get(key)?.requires;
      if (condition && (!Object.hasOwn(result, condition.key) || result[condition.key] !== condition.equals)) {
        refuse("dependency", `${scope}.${key} requires ${condition.key}`);
      }
    }
    return checked(result);
  }

  function resolve(pin: { readonly id: string; readonly sha256: string }, changes: Values) {
    const preset = presets.get(pin.id);
    if (!preset || preset.sha256 !== pin.sha256) refuse("invalid-profile", pin.id);
    const merged = new Map(defaults);
    for (const entry of ancestors(preset, presets)) {
      for (const [key, value] of Object.entries(checked(entry.values))) merged.set(key, value);
    }
    return combine(Object.fromEntries(merged), changes);
  }
  return { checked, combine, resolve };
}

// Validate dependencies in context. Retain only sparse local deltas, not
// a copy of the entire process profile for every instance.
function localSettings(
  raw: unknown, snapshot: ReturnType<typeof capturePlate>, process: ReturnType<typeof namespace>,
  plateProcess: Values, allowLocal: boolean,
) {
  const local = record(raw, "local");
  const keys = Object.keys(local).sort();
  if (keys.length && !allowLocal) refuse("unsupported-feature", "localSettings");
  const values = new Map<string, Values>();
  for (const key of keys) {
    if (!snapshot.ids.has(key)) refuse("invalid-setting", key);
    values.set(key, process.checked(local[key]));
  }
  for (const object of snapshot.plate.objects) {
    const objectValues = values.get(object.id);
    const base = objectValues ? process.combine(plateProcess, objectValues) : plateProcess;
    for (const part of object.parts) {
      const partValues = values.get(part.id);
      if (partValues) process.combine(base, partValues);
    }
  }
  return Object.freeze(Object.fromEntries(values));
}

export function resolveProfiles(
  selection: ResolvedSelection,
  definitions: readonly Setting[],
  catalog: ProfileCatalog,
  value: unknown,
  snapshot: ReturnType<typeof capturePlate>,
  allowLocal: boolean,
) {
  const pins = selection.profiles;
  const raw = fields(value, "overrides", "distributionId", "machine", "process", "filaments", "local");
  if (catalog.distributionId !== pins.distributionId || raw.distributionId !== pins.distributionId ||
      catalog.catalogSha256 !== pins.catalogSha256) refuse("invalid-profile", "catalog");
  const slots = list(raw.filaments, "filaments");
  if (slots.length !== pins.filaments.length || slots.length !== snapshot.plate.materials.length) {
    refuse("invalid-material", "filaments");
  }
  const machine = namespace("machine", definitions, catalog);
  const process = namespace("process", definitions, catalog);
  const filament = namespace("filament", definitions, catalog);
  const processChanges = process.checked(raw.process);
  const plateProcess = process.resolve(pins.process, processChanges);
  const overrides = Object.freeze({
    distributionId: pins.distributionId,
    machine: machine.checked(raw.machine),
    process: processChanges,
    filaments: Object.freeze(slots.map(filament.checked)),
    local: localSettings(raw.local, snapshot, process, plateProcess, allowLocal),
  });
  const settings = Object.freeze({
    machine: machine.resolve(pins.machine, overrides.machine),
    process: plateProcess,
    filaments: Object.freeze(pins.filaments.map((pin, i) => filament.resolve(pin, overrides.filaments[i]!))),
    local: overrides.local,
  });
  return { settings, overrides };
}
