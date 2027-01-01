// Run from a fresh project with both tarballs installed. No checkout imports.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { createClient, SliceError } from "@prism3d/slicer";
import { openNativeOrca } from "@prism3d/slicer-orca-native";

const image = process.argv[2]!;
const mesh = new Uint8Array(await Bun.file("box.f32").arrayBuffer());
const copy = mesh.slice();
const installed = await openNativeOrca(image, AbortSignal.timeout(30_000));
const client = createClient(installed.description, installed.source);
const listed = await client.request('{"protocol":1,"id":"discover","op":"describe"}');
assert.equal(listed.op, "describe");
const selection = listed.description.selection;
assert.match(selection.build.runtime, /^linux-(amd64|arm64)-oci$/);
const plate = {
  id: "generic", units: "mm", materials: [0], layerHeights: [],
  objects: [{ id: "box", parts: [{
    id: "part", kind: "solid", material: 0, mesh: "box", paint: [],
    transform: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0],
  }] }],
};
const overrides = { distributionId: "orca", machine: {}, process: {}, filaments: [{}], local: {} };
const model = { protocol: 1, plate, overrides };
const options = { meshes: new Map([["box", mesh]]), timeoutMs: 60_000 };
const prepared = await client.request(JSON.stringify({ ...model, op: "validate", id: "validate", selection }), options);
assert.equal(prepared.op, "validate");
const slice = (id: string) => JSON.stringify({ ...model, op: "slice", id, recipe: prepared.recipe });
const containers = () => execFileSync("docker", [
  "--host", "unix:///var/run/docker.sock", "ps", "-aq", "--filter", `ancestor=${image}`, "--filter", "name=prism3d-orca-",
], { encoding: "utf8", timeout: 5_000 }).trim();

const before = containers();
await assert.rejects(client.request(slice("missing-mesh"), { ...options, meshes: new Map() }),
  { reason: "invalid-geometry" });
assert.equal(containers(), before);
const controller = new AbortController();
let started = false;
await assert.rejects(client.request(slice("stop"), {
  ...options,
  signal: controller.signal,
  onEvent(event) {
    if (event.op !== "progress" || event.percent !== 5) return;
    started = containers() !== before;
    controller.abort();
  },
}), err => err instanceof SliceError && err.reason === "cancelled");
await installed.idle();
assert.ok(started, "Cancellation must follow container creation");
assert.equal(containers(), before, "Cancelled job left a container behind");

const done = await client.request(slice("retry"), options);
assert.equal(done.op, "slice");
try {
  const bytes = Buffer.from(await done.file.download().arrayBuffer());
  assert.equal(done.result.output.bytes, bytes.length);
  assert.equal(done.result.output.sha256, createHash("sha256").update(bytes).digest("hex"));
  assert.deepEqual(done.result.recipe, prepared.recipe);
  assert.match(bytes.toString(), /^; EXECUTABLE_BLOCK_END$/m);
  assert.match(bytes.toString(), /^; total layers count = 15$/m);
  assert.deepEqual(mesh, copy);
  console.log(JSON.stringify({ runtime: selection.build.runtime, cancelled: true, retried: true,
    result: done.result.output, estimates: done.estimates }));
} finally {
  done.file.dispose();
  await installed.idle();
}
assert.equal(containers(), before, "Completed job left a container behind");
