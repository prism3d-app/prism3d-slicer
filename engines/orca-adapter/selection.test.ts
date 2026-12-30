import { expect, test } from "bun:test";
import { prepareRequest } from "@prism3d/slicer/protocol";
import { sha256 } from "../../packages/protocol/wire";
import { defaultOutput, maxInput, maxOutput, select } from "./selection";

// Synthetic rows exercise the SDK projection. The release checks use only
// generated, pinned catalog bytes and actual upstream presets.
const pin = (id: string) => ({ id, sha256: "a".repeat(64), path: "not supplied to the application" });
const base = {
  printer: "test", machine: pin("machine"), process: pin("standard"), filaments: [pin("one")],
  nozzleMicrons: 400, tools: 2, bed: "bed A", layerHeight: 0.18,
};
const targets = [base, { ...base, filaments: [pin("one"), pin("two")] }];
const bytes = new TextEncoder().encode(JSON.stringify({ version: "test", targets }));
const pins = { wasm: "1".repeat(64), worker: "2".repeat(64), catalog: await sha256(bytes) };

test("only the verified, independently chosen row can supply the selection", async () => {
  const { description } = await select(pins, bytes.buffer, 1);
  expect(description.features).toEqual(["multiMaterial"]);
  expect(description.selection.profiles.filaments.map(p => p.id)).toEqual(["one", "two"]);
  expect(description.selection.profiles.machine).not.toHaveProperty("path");
  await expect(select(pins, bytes.slice(1).buffer, 1)).rejects.toThrow("Unexpected catalog");
  await expect(select(pins, bytes.buffer, 2)).rejects.toThrow("Invalid host selection");
  await expect(select(pins, bytes.buffer, 0, maxOutput + 1)).rejects.toThrow("Invalid host selection");
});

test("only the host can opt in to a larger output budget, without changing the recipe", async () => {
  const small = await select(pins, bytes.buffer, 0);
  const large = await select(pins, bytes.buffer, 0, maxOutput);
  expect(small.description.maxOutputBytes).toBe(defaultOutput);
  expect(large.description.maxOutputBytes).toBe(160 * 1024 ** 2);
  expect(small.description.maxInputBytes).toBe(maxInput);
  expect(large.description.selection).toEqual(small.description.selection);
  expect(maxInput).toBe(4096 * 36);
  for (const limit of [0, -1, 1.5, Infinity, NaN]) {
    await expect(select(pins, bytes.buffer, 0, limit)).rejects.toThrow("Invalid host selection");
  }
});

test("layer override is typed and changes the recipe, never the target or placement", async () => {
  const { description, catalog } = await select(pins, bytes.buffer, 0);
  const part = {
    id: "part", mesh: "mesh", kind: "solid", material: 0, paint: [],
    transform: [1,0,0,10, 0,1,0,20, 0,0,1,0],
  };
  const plate = {
    id: "plate", units: "mm", materials: [0], objects: [{ id: "obj", parts: [part] }], layerHeights: [],
  };
  const inputs = { catalog, meshes: new Map([["mesh", new Uint8Array(36)]]) };
  async function validate(process: object, machine: object = {}) {
    const overrides = { distributionId: "orca", machine, process, filaments: [{}], local: {} };
    const message = { protocol: 1, op: "validate", id: "test", selection: description.selection, plate, overrides };
    const job = await prepareRequest(JSON.stringify(message), description, inputs);
    if (job.op !== "validate") throw Error("expected validation");
    return job;
  }
  const original = await validate({});
  const changed = await validate({ layer_height: 0.1 });
  expect(original.settings.process["layer_height"]).toBe(0.18);
  expect(changed.settings.process["layer_height"]).toBe(0.1);
  expect(changed.recipe.settingsSha256).not.toBe(original.recipe.settingsSha256);
  expect(changed.recipe.plateSha256).toBe(original.recipe.plateSha256);
  expect(changed.recipe.selection).toEqual(original.recipe.selection);
  await expect(validate({ layer_height: "0.2" })).rejects.toThrow("invalid-setting");
  await expect(validate({}, { curr_bed_type: "bed B" })).rejects.toThrow("invalid-setting");
  await expect(validate({ post_process: "rejected" })).rejects.toThrow("unsupported-setting");
});
