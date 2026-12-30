import { createClient, SliceError, type EngineSource, type SliceEvent } from "@prism3d/slicer";
import { PlateError, RecipeError, type EngineDescription } from "@prism3d/slicer/protocol";
import { sha256 } from "../../packages/protocol/wire";
import { maxOutput, select, type Pins } from "./selection";

interface Example {
  name: string;
  index: number;
  points: number[];
  transforms: number[][];
  layer?: number;
  limit?: number;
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

async function attempt(pins: Pins, example: Example) {
  const { index, transforms, points, limit = maxOutput, mode } = example;
  const catalogBytes = await verified("/catalog.json", pins.catalog);
  const selected = await select(pins, catalogBytes, index, limit);
  const { selection } = selected.description;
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
        pins, wasm, catalog: catalogBytes, limit, index: mode === "wrong-worker" ? index + 1 : index,
        conformance: mode === "conformance", evidence: evidence.port2,
      }, [wasm, evidence.port2]);
      return worker;
    },
  };
  const client = createClient(selected.description, source);
  const mesh = new Uint8Array(new Float32Array(points).buffer);
  const before = await sha256(mesh);
  const options = { meshes: new Map([["input", mesh]]), timeoutMs: 60_000 };
  const controller = new AbortController();
  const events: SliceEvent[] = [];
  const onEvent = (event: SliceEvent) => {
    events.push(event);
    if (mode === "cancel" && event.op === "progress" && event.percent >= 40) controller.abort();
  };
  try {
    const common = input(example, selected.description);
    const checked = await client.request(JSON.stringify({ ...common, op: "validate", selection }), options);
    if (checked.op !== "validate") throw Error("Expected validation");
    if (mode === "stale") transforms[0]![3]! += 1;
    const control = JSON.stringify({ ...common, op: "slice", recipe: checked.recipe });
    const done = await client.request(control, { ...options, signal: controller.signal, onEvent });
    if (done.op !== "slice") throw Error("Expected slice");
    const gcode = await done.file.download().text();
    done.file.dispose();
    return { events, gcode, result: done.result, estimates: done.estimates, evidence: await report };
  } catch (err) {
    return { events, loaded, failure: failure(err) };
  } finally {
    evidence.port1.close();
    evidence.port2.close();
    if (before !== await sha256(mesh)) throw Error("Lost input");
  }
}

Object.assign(window, { attempt });
