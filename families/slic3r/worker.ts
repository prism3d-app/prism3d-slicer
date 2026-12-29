import type { SliceEvent, WorkerReply, WorkerRequest } from "@prism3d/slicer";
import { MAX_CONTROL_BYTES, prepareRecipe, type EngineDescription, type ProfileCatalog } from "@prism3d/slicer/protocol";
import { capturePlate } from "../../packages/protocol/plate";
import { resolveProfiles } from "../../packages/protocol/profiles";
import { parseControl } from "../../packages/protocol/request";
import { contentDigest, fields, identifier, list, refuse, sha256 } from "../../packages/protocol/wire";

type Job = WorkerRequest & { readMesh(handle: string): Uint8Array<ArrayBuffer> };
type Outcome =
  | { failure: "unsupported" | "limit" | "native" }
  | { bytes: Uint8Array<ArrayBuffer>; estimates: { grams: number | null; seconds: number | null } };

/** Trusted host glue, compiled with one port. Never supplied by a package. */
export interface Port {
  readonly description: EngineDescription;
  readonly catalog: ProfileCatalog;
  run(job: Job, emit: (event: SliceEvent) => void): Outcome;
}

function transfers(descriptors: unknown, buffers: unknown) {
  const inputs = list(buffers, "transfers");
  const rows = list(descriptors, "meshes");
  if (inputs.length !== rows.length) refuse("invalid-geometry", "transfers");
  const views = new Map<string, Uint8Array>();
  const expected = [];
  for (const [index, row] of rows.entries()) {
    const pin = fields(row, "descriptor", "handle", "bytes", "sha256");
    const handle = identifier(pin.handle, "handle");
    const buffer = inputs[index];
    if (!(buffer instanceof ArrayBuffer) || buffer.byteLength !== pin.bytes || views.has(handle)) {
      refuse("invalid-geometry", handle);
    }
    views.set(handle, new Uint8Array(buffer));
    expected.push({ handle, bytes: pin.bytes, sha256: pin.sha256 });
  }
  return { views, expected };
}

function outputBudget(requested: unknown, { maxOutputBytes }: EngineDescription) {
  if (!Number.isSafeInteger(maxOutputBytes) || maxOutputBytes < 1 || requested !== maxOutputBytes) {
    refuse("limit", "output");
  }
  return maxOutputBytes;
}

// Only the host SDK sends this message. It has already verified explicit
// overrides; the worker receives resolved settings, not the override source.
export async function unpack(
  raw: Record<string, unknown>, buffers: unknown, { description, catalog }: Pick<Port, "description" | "catalog">,
): Promise<Job> {
  const request = fields(raw, "job", "protocol", "id", "op", "recipe", "plate", "settings", "maxOutputBytes");
  const id = identifier(request.id, "id");
  if (request.protocol !== 1 || request.op !== "slice") refuse("protocol", id);
  const maxOutputBytes = outputBudget(request.maxOutputBytes, description);
  const recipe = prepareRecipe(request.recipe, description.selection);
  const { meshes, ...model } = fields(request.plate, "plate", "id", "units", "materials", "objects", "layerHeights", "meshes");
  const { views, expected } = transfers(meshes, buffers);
  const snapshot = capturePlate(model, description, views);
  const effective = fields(request.settings, "settings", "machine", "process", "filaments", "local");
  const { settings } = resolveProfiles(
    recipe.selection, description.settings, catalog,
    { distributionId: recipe.selection.distribution.id, ...effective }, snapshot, description.features.includes("localSettings"),
  );
  const pins = await snapshot.buffers.pins();
  if (JSON.stringify(pins) !== JSON.stringify(expected)) refuse("stale-recipe", "meshes");
  const plate = Object.freeze({ ...snapshot.plate, meshes: pins });
  if (await contentDigest(plate) !== recipe.plateSha256 || await contentDigest(settings) !== recipe.settingsSha256) {
    refuse("stale-recipe", "job");
  }
  return { protocol: 1, op: "slice", id, recipe, maxOutputBytes, plate, settings, readMesh: snapshot.buffers.readMesh };
}

function send(reply: WorkerReply, output?: ArrayBuffer) {
  const control = JSON.stringify(reply);
  if (new TextEncoder().encode(control).length > MAX_CONTROL_BYTES) refuse("limit", "reply");
  if (output) postMessage({ control, output }, { transfer: [output] });
  else postMessage({ control });
}

function invoke(port: Port, job: Job): Outcome {
  const { id, protocol } = job;
  try {
    return port.run(job, event => {
      if (event.op === "warning" || event.op === "progress") send({ ...event, protocol, id });
      else refuse("invalid-message", "event");
    });
  } catch {
    return { failure: "native" };
  }
}

/** Handle exactly one SDK dispatch in a disposable worker. */
export async function serve(port: Port, message: unknown) {
  const { control, meshes } = fields(message, "transfer", "control", "meshes");
  if (typeof control !== "string") refuse("invalid-message", "control");
  const raw = parseControl(control);
  const id = identifier(raw["id"], "id");
  const fail = (code: string) => send({ protocol: 1, id, op: "failed", code, message: "Adapter refused the plate" });
  try {
    const job = await unpack(raw, meshes, port);
    const result = invoke(port, job);
    if ("failure" in result) return fail(result.failure);
    const { bytes, estimates } = result;
    if (!bytes.byteLength || bytes.byteLength > job.maxOutputBytes) return fail("limit");
    const output = bytes.slice();
    const pin = { bytes: output.byteLength, sha256: await sha256(output) };
    send({ protocol: 1, id, op: "complete", estimates, result: { recipe: job.recipe, output: pin } }, output.buffer);
  } catch {
    fail("invalid-job");
  }
}
