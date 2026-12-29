/** A saved plate is data, not authority to run the engine it names. */
export class RecipeError extends Error {
  constructor(readonly reason: "invalid-pin" | "protocol" | "foreign-profile" | "unavailable" | "changed-selection") {
    super(reason);
    this.name = "RecipeError";
  }
}

function invalid(): never {
  throw new RecipeError("invalid-pin");
}

// Decode the closed JSON shape into a fresh snapshot. Do not drop a field
// that a different protocol version might consider part of the identity.
function fields<K extends string>(value: unknown, ...keys: K[]): Record<K, unknown> {
  if (
    value === null || typeof value !== "object" || Array.isArray(value) ||
    Object.keys(value).length !== keys.length || !keys.every((key) => Object.hasOwn(value, key))
  ) invalid();
  return value as Record<K, unknown>;
}

function text(value: unknown): string {
  if (typeof value !== "string" || !value.trim() || value.length > 1024) invalid();
  return value;
}

function id(value: unknown): string {
  if (typeof value !== "string" || !/^[a-z0-9][a-z0-9._-]{0,127}$/.test(value)) invalid();
  return value;
}

function digest(value: unknown): string {
  if (typeof value !== "string" || !/^[0-9a-f]{64}$/.test(value)) invalid();
  return value;
}

function positive(value: unknown): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value <= 0) invalid();
  return value;
}

function distribution(value: unknown) {
  const source = fields(value, "id", "repository", "release", "commit");
  if (typeof source.commit !== "string" || !/^[0-9a-f]{40}$/.test(source.commit)) invalid();
  return Object.freeze({
    id: id(source.id),
    repository: text(source.repository),
    release: text(source.release),
    commit: source.commit,
  });
}

function build(value: unknown) {
  const pin = fields(value, "packageId", "packageVersion", "manifestSha256", "adapterSha256", "artifactSha256", "runtime");
  return Object.freeze({
    packageId: id(pin.packageId),
    packageVersion: text(pin.packageVersion),
    manifestSha256: digest(pin.manifestSha256),
    adapterSha256: digest(pin.adapterSha256),
    artifactSha256: digest(pin.artifactSha256),
    runtime: id(pin.runtime),
  });
}

function preset(value: unknown) {
  const pin = fields(value, "id", "sha256");
  return Object.freeze({ id: text(pin.id), sha256: digest(pin.sha256) });
}

function profiles(value: unknown, engineId: string) {
  const set = fields(value, "distributionId", "catalogVersion", "catalogSha256", "machine", "process", "filaments");
  if (id(set.distributionId) !== engineId) throw new RecipeError("foreign-profile");
  if (!Array.isArray(set.filaments) || !set.filaments.length || set.filaments.length > 256) invalid();
  return Object.freeze({
    distributionId: engineId,
    catalogVersion: text(set.catalogVersion),
    catalogSha256: digest(set.catalogSha256),
    machine: preset(set.machine),
    process: preset(set.process),
    filaments: Object.freeze(Array.from(set.filaments, preset)),
  });
}

export function readSelection(value: unknown) {
  const pin = fields(value, "protocol", "distribution", "build", "profiles", "target", "format");
  if (pin.protocol !== 1) throw new RecipeError("protocol");
  const engine = distribution(pin.distribution);
  const target = fields(pin.target, "printer", "nozzleMicrons");
  return Object.freeze({
    protocol: pin.protocol,
    distribution: engine,
    build: build(pin.build),
    profiles: profiles(pin.profiles, engine.id),
    target: Object.freeze({ printer: text(target.printer), nozzleMicrons: positive(target.nozzleMicrons) }),
    format: id(pin.format),
  });
}

/** The host resolves this exact combination independently of the document. */
export type ResolvedSelection = ReturnType<typeof readSelection>;

function recipe(value: unknown) {
  const pins = fields(value, "selection", "plateSha256", "settingsSha256", "overridesSha256");
  return Object.freeze({
    selection: readSelection(pins.selection),
    plateSha256: digest(pins.plateSha256),
    settingsSha256: digest(pins.settingsSha256),
    overridesSha256: digest(pins.overridesSha256),
  });
}

export type SliceRecipe = ReturnType<typeof recipe>;

/** Check exact pins before loading a worker. Never substitute the current default. */
export function requireSelection(request: ResolvedSelection, available: ResolvedSelection | undefined): ResolvedSelection {
  if (!available) throw new RecipeError("unavailable");
  // Both sides were rebuilt in schema order, independent of JSON member order.
  if (JSON.stringify(request) !== JSON.stringify(readSelection(available))) {
    throw new RecipeError("changed-selection");
  }
  return request;
}

export function prepareRecipe(value: unknown, available: ResolvedSelection | undefined): SliceRecipe {
  const request = recipe(value);
  requireSelection(request.selection, available);
  return request;
}

function output(value: unknown) {
  const artifact = fields(value, "bytes", "sha256");
  return Object.freeze({ bytes: positive(artifact.bytes), sha256: digest(artifact.sha256) });
}

export interface SliceResult {
  readonly recipe: SliceRecipe;
  readonly output: ReturnType<typeof output>;
}

/** Identity only. The caller measures the actual bytes and checks current access. */
export function matchesResult(saved: unknown, prepared: SliceRecipe, measured: SliceResult["output"]): boolean {
  try {
    const result = fields(saved, "recipe", "output");
    const expected = output(result.output);
    const actual = output(measured);
    return expected.bytes === actual.bytes && expected.sha256 === actual.sha256 &&
      JSON.stringify(recipe(result.recipe)) === JSON.stringify(recipe(prepared));
  } catch (error) {
    if (error instanceof RecipeError) return false;
    throw error;
  }
}
