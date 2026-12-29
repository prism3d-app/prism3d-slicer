export type Refusal =
  | "protocol" | "invalid-message" | "limit" | "invalid-geometry" | "unsupported-feature"
  | "invalid-material" | "invalid-profile" | "unsupported-setting" | "invalid-setting"
  | "dependency" | "stale-recipe";

export class PlateError extends Error {
  constructor(readonly reason: Refusal, readonly at: string) {
    super(`${reason}: ${at}`);
    this.name = "PlateError";
  }
}

export function refuse(reason: Refusal, at: string): never {
  throw new PlateError(reason, at);
}

export function record(value: unknown, at: string): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) refuse("invalid-message", at);
  return value as Record<string, unknown>;
}

export function fields<K extends string>(value: unknown, at: string, ...keys: K[]): Record<K, unknown> {
  const obj = record(value, at);
  for (const key of Object.keys(obj)) {
    if (!keys.some((expected) => key === expected)) refuse("invalid-message", `${at}.${key}`);
  }
  for (const key of keys) {
    if (!Object.hasOwn(obj, key)) refuse("invalid-message", `${at}.${key}`);
  }
  return obj;
}

export function list(value: unknown, at: string): readonly unknown[] {
  if (!Array.isArray(value)) refuse("invalid-message", at);
  return value;
}

export function identifier(value: unknown, at: string): string {
  if (typeof value !== "string" || !/^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/.test(value)) refuse("invalid-message", at);
  return value;
}

export function index(value: unknown, count: number, at: string): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0 || value >= count) {
    refuse("invalid-message", at);
  }
  return value;
}

export async function sha256(bytes: Uint8Array<ArrayBuffer>): Promise<string> {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return Array.from(hash, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export function contentDigest(value: unknown): Promise<string> {
  return sha256(new TextEncoder().encode(JSON.stringify(value)));
}
