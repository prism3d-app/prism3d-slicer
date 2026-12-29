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

function namespace(scope: Scope, definitions: readonly Setting[], catalog: ProfileCatalog) {
  const rules = new Map<string, Setting>();
  const presets = new Map<string, Preset>();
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
  for (const preset of catalog.presets) {
    if (preset.scope !== scope) continue;
    if (presets.has(preset.id)) refuse("invalid-profile", preset.id);
    presets.set(preset.id, preset);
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
    let preset = presets.get(pin.id);
    if (!preset || preset.sha256 !== pin.sha256) refuse("invalid-profile", pin.id);
    const chain: Preset[] = [];
    const seen = new Set<string>();
    while (preset) {
      if (seen.has(preset.id)) refuse("invalid-profile", preset.id);
      seen.add(preset.id);
      chain.push(preset);
      if (preset.parent === undefined) break;
      const parent = presets.get(preset.parent);
      if (!parent) refuse("invalid-profile", preset.parent);
      preset = parent;
    }
    const merged = new Map(defaults);
    for (const entry of chain.reverse()) {
      for (const [key, value] of Object.entries(checked(entry.values))) merged.set(key, value);
    }
    return combine(Object.fromEntries(merged), changes);
  }
  return { checked, combine, resolve };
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
  const local = record(raw.local, "local");
  const keys = Object.keys(local).sort();
  if (keys.length && !allowLocal) refuse("unsupported-feature", "localSettings");
  const localValues = new Map<string, Values>();
  for (const key of keys) {
    if (!snapshot.ids.has(key)) refuse("invalid-setting", key);
    localValues.set(key, process.checked(local[key]));
  }
  const overrides = Object.freeze({
    distributionId: pins.distributionId,
    machine: machine.checked(raw.machine),
    process: process.checked(raw.process),
    filaments: Object.freeze(slots.map(filament.checked)),
    local: Object.freeze(Object.fromEntries(localValues)),
  });
  const plateProcess = process.resolve(pins.process, overrides.process);
  // Validate dependencies in context. Retain only sparse local deltas, not
  // a copy of the entire process profile for every instance.
  for (const object of snapshot.plate.objects) {
    const objectValues = localValues.get(object.id);
    const base = objectValues ? process.combine(plateProcess, objectValues) : plateProcess;
    for (const part of object.parts) {
      const partValues = localValues.get(part.id);
      if (partValues) process.combine(base, partValues);
    }
  }
  const settings = Object.freeze({
    machine: machine.resolve(pins.machine, overrides.machine),
    process: plateProcess,
    filaments: Object.freeze(pins.filaments.map((pin, i) => filament.resolve(pin, overrides.filaments[i]!))),
    local: overrides.local,
  });
  return { settings, overrides };
}
