import { createClient, SliceError, type EngineSource, type SliceEvent } from "@prism3d/slicer";
import { PlateError, RecipeError, type EngineDescription } from "@prism3d/slicer/protocol";
import { fixture } from "../../../packages/sdk/browser/fixture";
import { sha256 } from "../../../packages/protocol/wire";
import { fixturePort, type Variant } from "./fixture";

async function load(variant: Variant, { selection, maxOutputBytes }: EngineDescription) {
  const response = await fetch(`/${variant}.wasm`);
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (await sha256(bytes) !== selection.build.artifactSha256) throw Error("Unexpected fixture digest");
  const module = await WebAssembly.compile(bytes);
  const imports = WebAssembly.Module.imports(module);
  if (imports.length !== 1 || imports[0]?.module !== "fixture" ||
      imports[0].kind !== "function" || imports[0].name !== "progress") throw Error("Unreviewed imports");
  const worker = new Worker("/fixture.worker.js", { type: "module" });
  worker.postMessage({ variant, limit: maxOutputBytes, module });
  return worker;
}

async function attempt(variant: Variant, mode: "normal" | "small" | "cancel" | "wrong-worker") {
  const { description, catalog } = await fixturePort(variant, mode === "small" ? 11 : 12);
  const other = variant === "default" ? "integer" : "default";
  const source: EngineSource = {
    async profiles() { return catalog; },
    async worker() {
      if (mode !== "wrong-worker") return load(variant, description);
      return load(other, (await fixturePort(other, 12)).description);
    },
  };
  const client = createClient(description, source);
  const f = fixture(description);
  const { plate, overrides } = JSON.parse(f.validate());
  plate.objects[0].parts[0].transform = [0, -2, 0, 30.25, 1, 0, 0, 4, 0, 0, 1, 0];
  overrides.process = {};
  const input = { protocol: 1, plate, overrides };
  const validation = JSON.stringify({ ...input, id: "check", op: "validate", selection: description.selection });
  const checked = await client.request(validation, f.options);
  if (checked.op !== "validate") throw Error("Invalid validation");
  const { recipe } = checked;
  const events: SliceEvent[] = [];
  const stop = new AbortController();
  const onEvent = (event: SliceEvent) => {
    events.push(event);
    if (mode === "cancel" && event.op === "progress" && event.percent === 30) stop.abort();
  };
  const control = JSON.stringify({ ...input, id: mode, op: "slice", recipe });
  try {
    const done = await client.request(control, { ...f.options, signal: stop.signal, onEvent });
    if (done.op !== "slice") throw Error("Missing artifact");
    const bytes = await done.file.download().arrayBuffer();
    done.file.dispose();
    return { events, values: Array.from(new Int32Array(bytes)), recipe: done.result.recipe };
  } catch (error) {
    if (!(error instanceof SliceError) || f.mesh.byteLength !== 36) throw error;
    return { events, failure: error.diagnostic?.code ?? error.reason };
  }
}

async function preflight(variant: Variant) {
  const { description, catalog } = await fixturePort(variant, 12);
  const sibling = await fixturePort(variant === "default" ? "integer" : "default", 12);
  const f = fixture(description);
  const source: EngineSource = {
    async profiles() { return catalog; },
    async worker() { throw Error("Preflight loaded an engine"); },
  };
  const client = createClient(description, source);
  const listed = await client.request(JSON.stringify({ protocol: 1, id: "list", op: "describe" }));
  if (listed.op !== "describe") throw Error("Expected description");
  const unsupported = JSON.parse(f.validate());
  const valid = { ...unsupported, overrides: { ...unsupported.overrides, process: {} } };
  const layers = { ...valid.plate, layerHeights: [{ z: 0, height: 0.1 }] };
  const failures = [];
  for (const [request, profiles] of [
    [{ ...valid, selection: sibling.description.selection }, catalog],
    [valid, sibling.catalog],
    [{ ...valid, plate: layers }, catalog],
    [unsupported, catalog],
  ] as const) {
    try {
      const test = createClient(description, { ...source, profiles: async () => profiles });
      await test.request(JSON.stringify(request), f.options);
      throw Error("Accepted unsupported plate");
    } catch (error) {
      if (!(error instanceof PlateError || error instanceof RecipeError)) throw error;
      failures.push(error.reason);
    }
  }
  return { features: listed.description.features, failures };
}

Object.assign(window, { attempt, preflight });
