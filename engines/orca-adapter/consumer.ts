import { createClient, SliceError, type EngineSource, type JobOptions, type SliceEvent } from "@prism3d/slicer";
import {
  matchesResult, PlateError, RecipeError, type EngineDescription, type SliceRecipe, type SliceResult,
} from "@prism3d/slicer/protocol";
import { defaultOutput, select, type Pins } from "./selection";

interface Example {
  name: string;
  index: number;
  points: number[];
  transforms: number[][];
  layer?: number;
  limit?: number;
  scratchLimit?: number;
  bulk?: boolean;
  mode?: "cancel" | "conformance" | "wrong-worker" | "unsupported" | "wrong-tool" | "stale" | "paint";
}

type PreparedInput = { plate: unknown; overrides: unknown };
type HostOptions = Pick<Example, "index" | "limit" | "scratchLimit" | "mode">;

// Measure the caller's bytes independently of the SDK's internal result checks.
async function sha256(bytes: Uint8Array<ArrayBuffer>) {
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return new Uint8Array(hash).toHex();
}

async function verified(path: string, digest: string) {
  const bytes = await (await fetch(path)).arrayBuffer();
  if (await sha256(new Uint8Array(bytes)) !== digest) throw Error("Changed adapter input");
  return bytes;
}

// Keep one verified host copy, never re-fetch a full module per test job.
let moduleBytes: { pin: string; bytes: ArrayBuffer } | undefined;
async function load(pin: string) {
  if (moduleBytes?.pin !== pin) moduleBytes = { pin, bytes: await verified("/plate.wasm", pin) };
  return moduleBytes.bytes.slice(0);
}

function input(example: Example, { selection }: EngineDescription) {
  const { name, transforms, mode } = example;
  const materials = selection.profiles.filaments.map((_, slot) => slot);
  const objects = transforms.map((transform, i) => ({
    id: i ? `box${i}.stl` : "box.stl",
    parts: [{
      id: `part${i}`, kind: "solid", material: i % materials.length, transform, mesh: "input",
      paint: mode === "paint" ? [{ face: 0, material: 0 }] : [],
    }],
  }));
  if (mode === "wrong-tool") materials[0] = 1;
  const plate = { id: name, units: "mm", materials, layerHeights: [], objects };
  const overrides = {
    distributionId: selection.distribution.id, machine: {}, filaments: materials.map(() => ({})), local: {},
    process: mode === "unsupported" ? { post_process: "refuse" } : example.layer !== undefined ? { layer_height: example.layer } : {},
  };
  return { plate, overrides };
}

function failure(err: unknown) {
  if (err instanceof SliceError) return err.diagnostic?.code ?? err.reason;
  if (err instanceof PlateError || err instanceof RecipeError) return err.reason;
  throw err;
}

async function host(pins: Pins, options: HostOptions) {
  const { index, limit = defaultOutput, scratchLimit = 8 * 1024 ** 2, mode } = options;
  const catalogBytes = await verified("/catalog.json", pins.catalog);
  const selected = await select(pins, catalogBytes, index, limit);
  const evidence = new MessageChannel();
  const report = new Promise(resolve => { evidence.port1.onmessage = ({ data }) => resolve(data); });
  let loaded = false;
  const source: EngineSource = {
    async profiles() { return selected.catalog; },
    async worker(_, signal) {
      const wasm = await load(pins.wasm);
      signal.throwIfAborted();
      const worker = new Worker("/test.worker.js", { type: "module" });
      loaded = true;
      worker.postMessage({
        pins, wasm, catalog: catalogBytes, limit, scratchLimit, index: mode === "wrong-worker" ? index + 1 : index,
        conformance: mode === "conformance", evidence: evidence.port2,
      }, [wasm, evidence.port2]);
      return worker;
    },
  };
  const client = createClient(selected.description, source);
  return {
    client, description: selected.description, report, scratchLimit,
    async failed(err: unknown) {
      const reason = failure(err);
      const metrics = loaded && reason === "limit" ? await report : undefined;
      // Engine diagnostic codes are not SDK termination reasons.
      const sdkReason = err instanceof SliceError ? err.reason : undefined;
      return { loaded, failure: reason, sdkReason, evidence: metrics };
    },
    close() {
      evidence.port1.close();
      evidence.port2.close();
    },
  };
}

async function prepare(
  client: ReturnType<typeof createClient>,
  options: JobOptions,
  prepared: (description: EngineDescription) => PreparedInput,
  afterValidate?: () => void,
) {
  const listed = await client.request(JSON.stringify({ protocol: 1, id: "list", op: "describe" }));
  if (listed.op !== "describe") throw Error("Expected description");
  const common = { protocol: 1, ...prepared(listed.description) };
  const selection = listed.description.selection;
  const validate = JSON.stringify({ ...common, id: "check", op: "validate", selection });
  const checked = await client.request(validate, options);
  if (checked.op !== "validate") throw Error("Expected validation");
  afterValidate?.();
  const control = JSON.stringify({ ...common, id: "slice", op: "slice", recipe: checked.recipe });
  return { control, recipe: checked.recipe };
}

async function slice(
  client: ReturnType<typeof createClient>,
  options: JobOptions,
  prepared: (description: EngineDescription) => PreparedInput,
  example?: Example,
) {
  const { control, recipe } = await prepare(client, options, prepared, () => {
    if (example?.mode === "stale") example.transforms[0]![3]! += 1;
  });
  const done = await client.request(control, options);
  if (done.op !== "slice") throw Error("Expected slice");
  if (example?.bulk) console.debug("orca-memory:download");
  let blob: Blob;
  try {
    blob = done.file.download();
  } finally {
    done.file.dispose();
  }
  const artifact = await download(blob, recipe, done.result, example?.bulk);
  return { ...artifact, result: done.result, estimates: done.estimates };
}

const phases = new Map([[30, "process"], [85, "export"], [100, "transfer"]]);

async function attempt(pins: Pins, example: Example) {
  // Use one caller clock for the complete attempt, including host preparation.
  const start = performance.now();
  let firstProgressMs: number | undefined;
  const { points, mode } = example;
  const { client, description, report, failed, close, scratchLimit } = await host(pins, example);
  const mesh = new Uint8Array(new Float32Array(points).buffer);
  const before = await sha256(mesh);
  const options = { meshes: new Map([["input", mesh]]), timeoutMs: example.bulk ? 900_000 : 60_000 };
  const budget = { outputBytes: description.maxOutputBytes, scratchBytes: scratchLimit, timeoutMs: options.timeoutMs };
  const controller = new AbortController();
  const events: SliceEvent[] = [];
  const onEvent = (event: SliceEvent) => {
    events.push(event);
    if (event.op === "progress") firstProgressMs ??= performance.now() - start;
    if (example.bulk && event.op === "progress") {
      const phase = phases.get(event.percent);
      if (phase) console.debug(`orca-memory:${phase}`);
    }
    if (mode === "cancel" && event.op === "progress" && event.percent >= 40) controller.abort();
  };
  try {
    const row = await slice(client, { ...options, signal: controller.signal, onEvent },
      description => input(example, description), example);
    const timing = { firstProgressMs, downloadMs: performance.now() - start };
    return { events, budget, timing, ...row, evidence: await report };
  } catch (err) {
    return { events, budget, ...await failed(err) };
  } finally {
    close();
    if (before !== await sha256(mesh)) throw Error("Lost input");
  }
}

// Standalone caller path. Neither the host selection nor the resource caps
// come from the prepared plate. Meshes use the SDK's separate binary handles.
async function slicePrepared(pins: Pins, index: number, prepared: PreparedInput, meshes: NonNullable<JobOptions["meshes"]>) {
  const { client, close } = await host(pins, { index });
  const events: SliceEvent[] = [];
  const options = { meshes, timeoutMs: 60_000, onEvent: (event: SliceEvent) => events.push(event) };
  try {
    const row = await slice(client, options, () => ({
      plate: prepared.plate, overrides: prepared.overrides,
    }));
    return { ...row, events };
  } catch (err) {
    return { failure: failure(err), sdkReason: err instanceof SliceError ? err.reason : undefined, events };
  } finally {
    close();
  }
}

async function download(blob: Blob, recipe: SliceRecipe, result: SliceResult, bulk = false) {
  const output = new Uint8Array(await blob.arrayBuffer());
  const measured = { bytes: output.byteLength, sha256: await sha256(output) };
  if (!matchesResult(result, recipe, measured)) throw Error("Wrong recipe or download");
  return bulk ? { output } : { gcode: new TextDecoder("utf-8", { fatal: true }).decode(output) };
}

Object.assign(window, { attempt, slicePrepared });
