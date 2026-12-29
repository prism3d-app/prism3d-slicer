import { expect, test } from "bun:test";
import { prepareRequest } from "@prism3d/slicer/protocol";
import { engine, fixture, profiles } from "../../../packages/sdk/browser/fixture";
import { serve, unpack } from "../worker";

async function dispatch() {
  const description = engine();
  const { validate, slice, options } = fixture(description);
  const catalog = profiles("triangle");
  const inputs = { meshes: options.meshes, catalog };
  const checked = await prepareRequest(validate(), description, inputs);
  if (checked.op !== "validate") throw Error("Expected validation");
  const job = await prepareRequest(slice(checked.recipe), description, inputs);
  if (job.op !== "slice") throw Error("Expected prepared plate");
  const { readMesh, ...control } = job;
  const buffers = control.plate.meshes.map(pin => readMesh(pin.handle).buffer);
  return { request: JSON.parse(JSON.stringify(control)), buffers, port: { description, catalog } };
}

test("the adapter owns validated geometry and receives resolved settings, not overrides", async () => {
  const { request, buffers, port } = await dispatch();
  const expected = buffers[0]!.slice(0);
  const pending = unpack(request, buffers, port);
  new Uint8Array(buffers[0]!).fill(0);
  const checked = await pending;
  expect(checked.readMesh("triangle").buffer).toEqual(expected);
  expect(checked.settings.process["quality"]).toBe("fine");
  expect(checked.recipe).toEqual(request.recipe);
});

test("preflight refuses altered control fields, settings, placement and worker identity", async () => {
  const { request, buffers, port } = await dispatch();
  for (const change of [
    { protocol: 2 }, { op: "validate" }, { id: "" }, { path: "/foo" },
    { maxOutputBytes: request.maxOutputBytes + 1 },
    { settings: { ...request.settings, process: { quality: "draft" } } },
    { settings: { ...request.settings, process: { hook: "blocked" } } },
    { plate: { ...request.plate, materials: [100] } },
    { plate: { ...request.plate, id: "changed" } },
  ]) {
    await expect(unpack({ ...request, ...change }, buffers, port)).rejects.toThrow();
  }
  await expect(unpack(request, buffers, { ...port, description: engine("sibling") })).rejects.toThrow("changed-selection");
  await expect(unpack(request, buffers, { ...port, catalog: profiles("sibling") })).rejects.toThrow("invalid-profile");
});

test("preflight refuses missing, extra, changed, aliased and mislabelled mesh transfers", async () => {
  const { request, buffers, port } = await dispatch();
  const original = buffers[0]!;
  const changed = original.slice(0);
  new DataView(changed).setFloat32(0, 0.5, true);
  for (const bad of [[], [original, original], [changed], [original.slice(1)], [new SharedArrayBuffer(36)]]) {
    await expect(unpack(request, bad, port)).rejects.toThrow();
  }
  const [pin] = request.plate.meshes;
  for (const meshes of [[pin, pin], [{ ...pin, handle: "unexpected" }], [{ ...pin, sha256: "0".repeat(64) }]]) {
    const plate = { ...request.plate, meshes };
    await expect(unpack({ ...request, plate }, meshes.map(() => original), port)).rejects.toThrow();
  }
});

test("a faulty binding cannot publish empty, oversized or exceptional output", async () => {
  const { request, buffers, port } = await dispatch();
  const message = { control: JSON.stringify(request), meshes: buffers };
  const messages: unknown[] = [];
  const original = Object.getOwnPropertyDescriptor(globalThis, "postMessage");
  Object.defineProperty(globalThis, "postMessage", {
    configurable: true, value: (reply: unknown) => messages.push(reply),
  });
  try {
    for (const length of [0, 129, -1]) {
      const run = () => ({ bytes: new Uint8Array(length), estimates: { grams: null, seconds: null } });
      await serve({ ...port, run }, message);
      expect(messages.splice(0)).toEqual([{
        control: JSON.stringify({
          protocol: 1, id: request.id, op: "failed", code: length < 0 ? "native" : "limit",
          message: "Adapter refused the plate",
        }),
      }]);
    }
  } finally {
    if (original) Object.defineProperty(globalThis, "postMessage", original);
    else Reflect.deleteProperty(globalThis, "postMessage");
  }
});
