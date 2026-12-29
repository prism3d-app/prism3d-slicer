import { fields, identifier, index, list, refuse, sha256 } from "./wire";

export type PlateFeature = "modifier" | "negative" | "paint" | "layerHeights" | "multiMaterial" | "localSettings";

export interface PlateCapabilities {
  readonly features: readonly PlateFeature[];
  readonly tools: number;
  readonly maxInputBytes: number;
}

const triangleBytes = 3 * 3 * 4;

function coordinate(value: unknown, at: string): number {
  if (typeof value !== "number" || !Number.isFinite(value)) refuse("invalid-geometry", at);
  return value;
}

function transform(value: unknown, at: string) {
  const matrix = list(value, at);
  if (matrix.length !== 12) refuse("invalid-geometry", at);
  const m = matrix.map((n) => coordinate(n, at));
  // Row-major affine 3x4. Reflection is legal; collapsing an axis is not.
  const det = m[0]! * (m[5]! * m[10]! - m[6]! * m[9]!)
    - m[1]! * (m[4]! * m[10]! - m[6]! * m[8]!)
    + m[2]! * (m[4]! * m[9]! - m[5]! * m[8]!);
  if (!Number.isFinite(det) || det === 0) refuse("invalid-geometry", at);
  return Object.freeze(m);
}

function layers(value: unknown, features: readonly PlateFeature[]) {
  const rows = list(value, "layerHeights");
  if (rows.length && !features.includes("layerHeights")) refuse("unsupported-feature", "layerHeights");
  let previous = -1;
  return Object.freeze(rows.map((row) => {
    const change = fields(row, "layerHeights", "z", "height");
    const z = coordinate(change.z, "z");
    const height = coordinate(change.height, "height");
    if (z < 0 || z <= previous || height <= 0) refuse("invalid-geometry", "layerHeights");
    previous = z;
    return Object.freeze({ z, height });
  }));
}

function paint(value: unknown, faces: number, materials: number, features: readonly PlateFeature[]) {
  const rows = list(value, "paint");
  if (rows.length && !features.includes("paint")) refuse("unsupported-feature", "paint");
  const seen = new Set<number>();
  return Object.freeze(rows.map((row) => {
    const pin = fields(row, "paint", "face", "material");
    const face = index(pin.face, faces, "paint.face");
    if (seen.has(face)) refuse("invalid-geometry", "paint.face");
    seen.add(face);
    return Object.freeze({ face, material: index(pin.material, materials, "paint.material") });
  }));
}

function copyTriangles(source: Uint8Array | undefined, key: string, remaining: number) {
  if (!(source instanceof Uint8Array) || !source.byteLength || source.byteLength % triangleBytes) {
    refuse("invalid-geometry", key);
  }
  if (source.byteLength > remaining) refuse("limit", key);
  if (!(source.buffer instanceof ArrayBuffer)) refuse("invalid-geometry", key);
  const copy = new Uint8Array(source);
  const view = new DataView(copy.buffer);
  for (let i = 0; i < view.byteLength; i += 4) {
    if (!Number.isFinite(view.getFloat32(i, true))) refuse("invalid-geometry", key);
  }
  return copy;
}

/** Capture only the referenced views. A handle may be shared by multiple instances. */
function captureMeshes(inputs: ReadonlyMap<string, Uint8Array>, limit: number) {
  if (!Number.isSafeInteger(limit) || limit <= 0) refuse("limit", "maxInputBytes");
  const copies = new Map<string, Uint8Array<ArrayBuffer>>();
  let remaining = limit;
  function capture(value: unknown) {
    const key = identifier(value, "mesh");
    const prior = copies.get(key);
    if (prior) return { key, faces: prior.byteLength / triangleBytes };
    const copy = copyTriangles(inputs.get(key), key, remaining);
    remaining -= copy.byteLength;
    copies.set(key, copy);
    return { key, faces: copy.byteLength / triangleBytes };
  }
  function finish() {
    if (inputs.size !== copies.size) refuse("invalid-geometry", "unused mesh");
    return meshSnapshot(copies);
  }
  return { capture, finish };
}

function meshSnapshot(copies: ReadonlyMap<string, Uint8Array<ArrayBuffer>>) {
  function readMesh(key: string) {
    const bytes = copies.get(key);
    if (!bytes) refuse("invalid-geometry", key);
    return bytes.slice();
  }
  async function pins() {
    const pins = [];
    for (const [handle, bytes] of copies) {
      pins.push(Object.freeze({ handle, bytes: bytes.byteLength, sha256: await sha256(bytes) }));
    }
    return Object.freeze(pins);
  }
  return { readMesh, pins };
}

function partKind(kind: unknown, partId: string, features: readonly PlateFeature[]) {
  if (kind === "solid") return kind;
  if (kind !== "modifier" && kind !== "negative") refuse("unsupported-feature", `${partId}.kind`);
  if (!features.includes(kind)) refuse("unsupported-feature", kind);
  return kind;
}

export function capturePlate(value: unknown, caps: PlateCapabilities, inputs: ReadonlyMap<string, Uint8Array>) {
  const raw = fields(value, "plate", "id", "units", "materials", "objects", "layerHeights");
  const id = identifier(raw.id, "plate.id");
  if (raw.units !== "mm") refuse("unsupported-feature", "units");
  if (!Number.isSafeInteger(caps.tools) || caps.tools < 1) refuse("invalid-material", "tools");
  const materials = list(raw.materials, "materials").map((tool) => index(tool, caps.tools, "tool"));
  if (materials.length > 1 && !caps.features.includes("multiMaterial")) refuse("unsupported-feature", "multiMaterial");

  const ids = new Set<string>();
  function unique(value: unknown) {
    const key = identifier(value, "object or part ID");
    if (ids.has(key)) refuse("invalid-geometry", key);
    ids.add(key);
    return key;
  }
  const buffers = captureMeshes(inputs, caps.maxInputBytes);
  function part(value: unknown) {
    const p = fields(value, "part", "id", "kind", "mesh", "transform", "material", "paint");
    const partId = unique(p.id);
    const kind = partKind(p.kind, partId, caps.features);
    const mesh = buffers.capture(p.mesh);
    const faces = paint(p.paint, mesh.faces, materials.length, caps.features);
    if (kind !== "solid" && (p.material !== null || faces.length)) refuse("invalid-material", partId);
    return Object.freeze({
      id: partId, kind, mesh: mesh.key, transform: transform(p.transform, `${partId}.transform`),
      material: kind === "solid" ? index(p.material, materials.length, `${partId}.material`) : null,
      paint: faces,
    });
  }
  const objects = list(raw.objects, "objects").map((row) => {
    const obj = fields(row, "object", "id", "parts");
    const objectId = unique(obj.id);
    const parts = list(obj.parts, "parts").map(part);
    if (!parts.some((part) => part.kind === "solid")) refuse("invalid-geometry", objectId);
    return Object.freeze({ id: objectId, parts: Object.freeze(parts) });
  });
  if (!objects.length) refuse("invalid-geometry", "objects");
  const plate = Object.freeze({
    id, units: "mm", materials: Object.freeze(materials), objects: Object.freeze(objects),
    layerHeights: layers(raw.layerHeights, caps.features),
  });
  return { plate, ids, buffers: buffers.finish() };
}
