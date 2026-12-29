import { expect, test } from "bun:test";
import {
  MAX_CONTROL_BYTES, PlateError, prepareRequest, RecipeError,
  type EngineDescription, type PlateInputs, type PreparedRequest, type ProfileCatalog, type SliceRecipe,
} from "@prism3d/slicer/protocol";

const hash = "a".repeat(64);
const leaf = { id: "leaf", sha256: hash };
const engine: EngineDescription = {
  selection: {
    protocol: 1,
    distribution: { id: "triangle", repository: "https://example.org/triangle", release: "1", commit: "b".repeat(40) },
    build: {
      packageId: "triangle", packageVersion: "2", runtime: "test",
      manifestSha256: hash, adapterSha256: hash, artifactSha256: hash,
    },
    profiles: {
      distributionId: "triangle", catalogVersion: "3", catalogSha256: hash,
      machine: leaf, process: leaf, filaments: [leaf, { id: "second", sha256: hash }],
    },
    target: { printer: "Test machine", nozzleMicrons: 400 },
    format: "summary",
  },
  features: ["modifier", "negative", "paint", "layerHeights", "multiMaterial", "localSettings"],
  tools: 2,
  maxInputBytes: 36,
  maxOutputBytes: 128,
  settings: [
    { scope: "machine", key: "bed", type: "choice", choices: ["A", "B"] },
    { scope: "process", key: "fine", type: "boolean", default: false },
    { scope: "process", key: "speed", type: "number", min: 10, max: 100, unit: "mm/s" },
    { scope: "process", key: "height", type: "number", min: 0.1, max: 0.3, unit: "mm",
      requires: { key: "fine", equals: true } },
    { scope: "filament", key: "speed", type: "number", min: 1, max: 50, unit: "mm/s" },
  ],
};

// Preset names collide across scopes; the second material inherits through two ancestors.
const catalog: ProfileCatalog = {
  distributionId: "triangle", catalogSha256: hash,
  presets: [
    { scope: "machine", id: "root", sha256: hash, values: { bed: "A" } },
    { scope: "machine", ...leaf, parent: "root", values: {} },
    { scope: "process", id: "root", sha256: hash, values: { speed: 50 } },
    { scope: "process", ...leaf, parent: "root", values: { speed: 40 } },
    { scope: "filament", id: "root", sha256: hash, values: { speed: 15 } },
    { scope: "filament", ...leaf, parent: "root", values: {} },
    { scope: "filament", id: "second", sha256: hash, parent: "leaf", values: {} },
  ],
};

function fixture() {
  const transform = [1, 0, 0, 30, 0, 1, 0, 0, 0, 0, 1, 0];
  const solid = { id: "part", kind: "solid", transform, material: 0, mesh: "triangle", paint: [{ face: 0, material: 1 }] };
  const modifier = { id: "zone", kind: "modifier", transform, material: null, mesh: "triangle", paint: [] };
  const plate = {
    id: "plate", units: "mm", materials: [1, 0], layerHeights: [{ z: 1, height: 0.15 }],
    objects: [{ id: "model", parts: [solid, modifier] }],
  };
  const overrides = {
    distributionId: "triangle", machine: { bed: "B" }, process: { fine: true, height: 0.2 },
    filaments: [{ speed: 20 }, {}], local: { model: { speed: 60 }, zone: { height: 0.1 } },
  };
  const bytes = new Uint8Array(42);
  new DataView(bytes.buffer).setFloat32(3 + 12, 1, true);
  new DataView(bytes.buffer).setFloat32(3 + 28, 1, true);
  const meshes = new Map([["triangle", bytes.subarray(3, 39)]]);
  const validate = { protocol: 1, id: "job", op: "validate", selection: engine.selection, plate, overrides };
  const slice = (recipe: SliceRecipe) => JSON.stringify({ protocol: 1, id: "job", op: "slice", recipe, plate, overrides });
  return { validate, slice, plate, overrides, solid, modifier, inputs: { meshes, catalog } };
}

// An unrelated adapter can consume the public surface without a Slic3r implementation.
function triangleSummary(request: Extract<PreparedRequest, { op: "slice" }>) {
  const part = request.plate.objects[0]!.parts[0]!;
  const mesh = request.readMesh(part.mesh);
  const x = new DataView(mesh.buffer).getFloat32(12, true);
  return { x: x + part.transform[3]!, tool: request.plate.materials[part.paint[0]!.material], speed: request.settings.process["speed"] };
}

async function validatePlate(f: ReturnType<typeof fixture>) {
  const result = await prepareRequest(JSON.stringify(f.validate), engine, f.inputs);
  if (result.op !== "validate") throw Error("wrong response");
  return result;
}

test("describe and cancel use only bounded control data, not profile or mesh inputs", async () => {
  const control = { protocol: 1, id: "job" } as const;
  const result = await prepareRequest(JSON.stringify({ ...control, op: "describe" }), engine);
  if (result.op !== "describe") throw Error("wrong response");
  expect(result.description).toEqual(engine);
  expect(result.description.settings).not.toBe(engine.settings);
  const cancel = { ...control, op: "cancel" } as const;
  expect(await prepareRequest(JSON.stringify(cancel), engine)).toEqual(cancel);
});

test("inheritance, scoped overrides and one shared triangle reach a non-Slic3r adapter", async () => {
  const f = fixture();
  const original = structuredClone(f.validate);
  const validated = await validatePlate(f);
  expect(validated.settings).toEqual({
    machine: { bed: "B" }, process: { speed: 40, fine: true, height: 0.2 },
    filaments: [{ speed: 20 }, { speed: 15 }], local: f.overrides.local,
  });
  const pending = prepareRequest(f.slice(validated.recipe), engine, f.inputs);
  f.inputs.meshes.get("triangle")!.fill(0);
  const result = await pending;
  if (result.op !== "slice") throw Error("wrong response");
  expect(result.recipe).toEqual(validated.recipe);
  expect(result.plate.meshes).toHaveLength(1);
  expect(result.plate.meshes[0]!.bytes).toBe(36);
  expect(result.plate.objects[0]!.parts[1]!.kind).toBe("modifier");
  expect(Object.isFrozen(result.plate.objects[0]!.parts[0]!.transform)).toBe(true);
  expect(Object.isFrozen(result.settings.local["model"])).toBe(true);
  expect(() => result.readMesh("missing")).toThrow(PlateError);
  result.readMesh("triangle").fill(0);
  expect(triangleSummary(result)).toEqual({ x: 31, tool: 0, speed: 40 });
  expect(f.validate).toEqual(original);
});

test("slice rechecks the exact selection, geometry, effective settings and explicit overrides", async () => {
  const { recipe } = await validatePlate(fixture());
  const f = fixture();
  await expect(prepareRequest(f.slice(recipe), { ...engine, selection: { ...engine.selection, format: "other" } }, f.inputs))
    .rejects.toThrow(RecipeError);
  for (const change of [
    (f: ReturnType<typeof fixture>) => { f.solid.transform[3] = 31; },
    (f: ReturnType<typeof fixture>) => { f.inputs.meshes.get("triangle")![0] = 1; },
    (f: ReturnType<typeof fixture>) => { f.overrides.local.model.speed = 70; },
    (f: ReturnType<typeof fixture>) => { Object.assign(f.overrides.process, { speed: 40 }); },
    (f: ReturnType<typeof fixture>) => { f.plate.materials.reverse(); },
  ]) {
    const edited = fixture();
    change(edited);
    await expect(prepareRequest(edited.slice(recipe), engine, edited.inputs)).rejects.toThrow("stale-recipe");
  }
  const changed = { ...catalog, presets: catalog.presets.map((p) =>
    p.scope === "process" && p.id === "leaf" ? { ...p, values: { speed: 70 } } : p) };
  await expect(prepareRequest(f.slice(recipe), engine, { ...f.inputs, catalog: changed })).rejects.toThrow("stale-recipe");
});

test("equivalent JSON and catalog field orders produce identical recipe pins", async () => {
  const f = fixture();
  const { recipe } = await validatePlate(f);
  f.overrides.process = { height: 0.2, fine: true };
  const reordered = { ...engine, settings: [...engine.settings].reverse() };
  const prepared = await prepareRequest(f.slice(recipe), reordered, f.inputs);
  expect(prepared.op).toBe("slice");
});

test("control bounds count UTF-8 bytes independently of mesh size and reject skew or extra fields", async () => {
  for (const json of ["{", "null", '{"protocol":2}', '{"protocol":1,"id":"job","op":"upload"}',
    '{"protocol":1,"id":"job","op":"cancel","plate":{}}', '{"protocol":1,"op":"describe"}']) {
    await expect(prepareRequest(json, engine)).rejects.toThrow(PlateError);
  }
  await expect(prepareRequest("é".repeat(MAX_CONTROL_BYTES / 2 + 1), engine)).rejects.toThrow("limit");
  await expect(prepareRequest(JSON.stringify(fixture().validate), engine)).rejects.toThrow("inputs");
});

test("refuse malformed, missing, excessive and unused binary views", async () => {
  const f = fixture();
  const check = (meshes: PlateInputs["meshes"]) => prepareRequest(JSON.stringify(f.validate), engine, { ...f.inputs, meshes });
  const bad = new Uint8Array(36);
  new DataView(bad.buffer).setFloat32(0, NaN, true);
  for (const view of [new Uint8Array(0), new Uint8Array(35), new Uint8Array(72), new Uint8Array(new SharedArrayBuffer(36)), bad]) {
    await expect(check(new Map([["triangle", view]]))).rejects.toThrow(PlateError);
  }
  await expect(check(new Map())).rejects.toThrow(PlateError);
  f.inputs.meshes.set("unused", bad);
  await expect(check(f.inputs.meshes)).rejects.toThrow("unused mesh");
  f.modifier.mesh = "unused";
  await expect(check(f.inputs.meshes)).rejects.toThrow("limit");
});

test("invalid host limits and ambiguous setting declarations fail closed", async () => {
  const f = fixture();
  const check = (caps: Partial<EngineDescription>) =>
    prepareRequest(JSON.stringify(f.validate), { ...engine, ...caps }, f.inputs);
  await expect(check({ tools: 0 })).rejects.toThrow("tools");
  await expect(check({ maxInputBytes: Infinity })).rejects.toThrow("maxInputBytes");
  await expect(check({ maxOutputBytes: 0 })).rejects.toThrow("maxOutputBytes");
  await expect(check({ settings: [...engine.settings, engine.settings[0]!] })).rejects.toThrow("invalid-setting");
  await expect(check({ settings: [
    ...engine.settings, { scope: "machine", key: "bad", type: "boolean", default: 1 },
  ] })).rejects.toThrow("invalid-setting");
});

test.each(engine.features)("refuse missing capability %s without editing the source", async (missing) => {
  const f = fixture();
  if (missing === "negative") f.modifier.kind = "negative";
  const original = structuredClone(f.validate);
  const caps = { ...engine, features: engine.features.filter((feature) => feature !== missing) };
  await expect(prepareRequest(JSON.stringify(f.validate), caps, f.inputs)).rejects.toThrow(`unsupported-feature: ${missing}`);
  expect(f.validate).toEqual(original);
});

test("reject ambiguous geometry, face references and invalid tool or material assignments", async () => {
  const edits: Array<(f: ReturnType<typeof fixture>) => void> = [
    (f) => { f.plate.units = "inch"; }, (f) => { f.plate.objects = []; },
    (f) => { f.solid.id = "model"; }, (f) => { f.solid.kind = "script"; },
    (f) => { f.solid.transform = [1]; }, (f) => { f.solid.transform[0] = 0; },
    (f) => { f.solid.transform[2] = NaN; }, (f) => { f.solid.paint[0]!.face = 1; },
    (f) => { f.solid.paint.push({ face: 0, material: 0 }); }, (f) => { f.plate.materials[1] = 2; },
    (f) => { f.solid.material = -1; }, (f) => { f.plate.layerHeights.push({ z: 0, height: 1 }); },
    (f) => { f.plate.objects[0]!.parts.shift(); }, (f) => { f.plate.materials.pop(); },
  ];
  for (const edit of edits) {
    const f = fixture();
    edit(f);
    await expect(validatePlate(f)).rejects.toThrow(PlateError);
  }
});

test("settings are data: reject foreign, unknown, unsafe, out of range and unsatisfied values", async () => {
  const f = fixture();
  const check = (overrides: unknown) => prepareRequest(JSON.stringify({ ...f.validate, overrides }), engine, f.inputs);
  const base = f.overrides;
  await expect(check({ ...base, distributionId: "other" })).rejects.toThrow("invalid-profile");
  await expect(check({ ...base, process: { post_process: "print()" } })).rejects.toThrow("unsupported-setting: process.post_process");
  await expect(check({ ...base, process: { speed: 101 } })).rejects.toThrow("invalid-setting: process.speed");
  await expect(check({ ...base, machine: { bed: "C" } })).rejects.toThrow("invalid-setting: machine.bed");
  await expect(check({ ...base, process: { height: 0.2 } })).rejects.toThrow("dependency");
  await expect(check({ ...base, local: { part: { fine: false } } })).rejects.toThrow("dependency");
  await expect(check({ ...base, local: { ghost: {} } })).rejects.toThrow("invalid-setting: ghost");
  await expect(check({ ...base, filaments: [] })).rejects.toThrow("invalid-material");
  await expect(check({ ...base, script: "ignored?" })).rejects.toThrow("invalid-message");
});

test("catalog resolution rejects wrong pins, duplicate IDs, missing parents and cycles", async () => {
  const f = fixture();
  const check = (catalog: ProfileCatalog) => prepareRequest(JSON.stringify(f.validate), engine, { ...f.inputs, catalog });
  const root = catalog.presets[0]!;
  for (const bad of [
    { ...catalog, distributionId: "fork" }, { ...catalog, catalogSha256: "b".repeat(64) },
    { ...catalog, presets: [...catalog.presets, root] },
    { ...catalog, presets: catalog.presets.slice(1) },
    { ...catalog, presets: [{ ...root, parent: "leaf" }, ...catalog.presets.slice(1)] },
    { ...catalog, presets: catalog.presets.map((p) => ({ ...p, sha256: "0".repeat(64) })) },
  ]) await expect(check(bad)).rejects.toThrow("invalid-profile");
});
