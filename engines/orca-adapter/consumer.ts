import { createClient, SliceError, type EngineSource, type SliceEvent } from "@prism3d/slicer";
import { PlateError, RecipeError, type EngineDescription } from "@prism3d/slicer/protocol";
import { sha256 } from "../../packages/protocol/wire";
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
  return { protocol: 1, id: name, plate, overrides };
}

function failure(err: unknown) {
  if (err instanceof SliceError) return err.diagnostic?.code ?? err.reason;
  if (err instanceof PlateError || err instanceof RecipeError) return err.reason;
  throw err;
}

async function host(pins: Pins, example: Example) {
  const { index, limit = defaultOutput, scratchLimit = 8 * 1024 ** 2, mode } = example;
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
      return { loaded, failure: reason, evidence: metrics };
    },
    close() {
      evidence.port1.close();
      evidence.port2.close();
    },
  };
}

const phases = new Map([[30, "process"], [85, "export"], [100, "transfer"]]);

async function attempt(pins: Pins, example: Example) {
  const { transforms, points, mode } = example;
  const { client, description, report, failed, close, scratchLimit } = await host(pins, example);
  const { selection } = description;
  const mesh = new Uint8Array(new Float32Array(points).buffer);
  const before = await sha256(mesh);
  const options = { meshes: new Map([["input", mesh]]), timeoutMs: example.bulk ? 900_000 : 60_000 };
  const budget = { outputBytes: description.maxOutputBytes, scratchBytes: scratchLimit, timeoutMs: options.timeoutMs };
  const controller = new AbortController();
  const events: SliceEvent[] = [];
  const onEvent = (event: SliceEvent) => {
    events.push(event);
    if (example.bulk && event.op === "progress") {
      const phase = phases.get(event.percent);
      if (phase) console.debug(`orca-memory:${phase}`);
    }
    if (mode === "cancel" && event.op === "progress" && event.percent >= 40) controller.abort();
  };
  try {
    const common = input(example, description);
    const checked = await client.request(JSON.stringify({ ...common, op: "validate", selection }), options);
    if (checked.op !== "validate") throw Error("Expected validation");
    if (mode === "stale") transforms[0]![3]! += 1;
    const control = JSON.stringify({ ...common, op: "slice", recipe: checked.recipe });
    const done = await client.request(control, { ...options, signal: controller.signal, onEvent });
    if (done.op !== "slice") throw Error("Expected slice");
    if (example.bulk) console.debug("orca-memory:download");
    const blob = done.file.download();
    done.file.dispose();
    const artifact = await download(blob, done.result.output, example.bulk);
    return { events, budget, ...artifact, result: done.result, estimates: done.estimates, evidence: await report };
  } catch (err) {
    return { events, budget, ...await failed(err) };
  } finally {
    close();
    if (before !== await sha256(mesh)) throw Error("Lost input");
  }
}

async function download(blob: Blob, expected: { bytes: number; sha256: string }, bulk = false) {
  if (!bulk) return { gcode: await blob.text() };
  const output = new Uint8Array(await blob.arrayBuffer());
  if (output.length !== expected.bytes || await sha256(output) !== expected.sha256) throw Error("Wrong download");
  return { output };
}

Object.assign(window, { attempt });
