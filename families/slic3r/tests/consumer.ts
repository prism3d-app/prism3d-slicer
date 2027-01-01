import { createClient, SliceError, type EngineSource, type SliceEvent } from "@prism3d/slicer";
import { PlateError, RecipeError, type EngineDescription, type ResolvedSelection, type SliceRecipe } from "@prism3d/slicer/protocol";
import { requireSelection } from "../../../packages/protocol/recipe";
import { fixture } from "../../../packages/sdk/browser/fixture";
import { sha256 } from "../../../packages/protocol/wire";
import { fixturePort, type FixturePort, type Variant } from "./fixture";

async function load({ variant, edition, description: { selection, maxOutputBytes } }: FixturePort, signal: AbortSignal) {
  const response = await fetch(`/${variant}.wasm`, { signal });
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (await sha256(bytes) !== selection.build.artifactSha256) throw Error("Unexpected fixture digest");
  const module = await WebAssembly.compile(bytes);
  const imports = WebAssembly.Module.imports(module);
  if (imports.length !== 1 || imports[0]?.module !== "fixture" ||
      imports[0].kind !== "function" || imports[0].name !== "progress") throw Error("Unreviewed imports");
  signal.throwIfAborted();
  const worker = new Worker("/fixture.worker.js", { type: "module" });
  worker.postMessage({ variant, edition, limit: maxOutputBytes, module });
  return worker;
}

function plateInput(description: EngineDescription) {
  const f = fixture(description);
  const { plate, overrides } = JSON.parse(f.validate());
  plate.objects[0].parts[0].transform = [0, -2, 0, 30.25, 1, 0, 0, 4, 0, 0, 1, 0];
  overrides.process = {};
  const input = { protocol: 1, plate, overrides };
  return {
    ...f,
    validate: () => JSON.stringify({ ...input, id: "check", op: "validate", selection: description.selection }),
    slice: (recipe: SliceRecipe, id: string) => JSON.stringify({ ...input, id, op: "slice", recipe }),
  };
}

async function download(file: { download(): Blob; dispose(): void }) {
  try {
    const bytes = await file.download().arrayBuffer();
    return Array.from(new Int32Array(bytes));
  } finally {
    file.dispose();
  }
}

async function attempt(variant: Variant, mode: "normal" | "small" | "cancel" | "wrong-worker") {
  const port = await fixturePort(variant, mode === "small" ? 11 : 12);
  const { description, catalog } = port;
  const other = variant === "default" ? "integer" : "default";
  const source: EngineSource = {
    async profiles() { return catalog; },
    async worker(_, signal) {
      return load(mode === "wrong-worker" ? await fixturePort(other, 12) : port, signal);
    },
  };
  const client = createClient(description, source);
  const f = plateInput(description);
  const checked = await client.request(f.validate(), f.options);
  if (checked.op !== "validate") throw Error("Invalid validation");
  const { recipe } = checked;
  const events: SliceEvent[] = [];
  const stop = new AbortController();
  const onEvent = (event: SliceEvent) => {
    events.push(event);
    if (mode === "cancel" && event.op === "progress" && event.percent === 30) stop.abort();
  };
  const control = f.slice(recipe, mode);
  try {
    const done = await client.request(control, { ...f.options, signal: stop.signal, onEvent });
    if (done.op !== "slice") throw Error("Missing artifact");
    return { events, values: await download(done.file), recipe: done.result.recipe };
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

async function identity() {
  const [original, sibling, rebuilt, updated] = await Promise.all([
    fixturePort("default", 12), fixturePort("integer", 12),
    fixturePort("rebuilt", 12), fixturePort("rebuilt", 12, "updated"),
  ]);
  const id = (port: FixturePort) => port.description.selection.distribution.id;
  // Disposable asset slots, not a registry. Every request uses the full pins.
  const assets = new Map([[id(original), original], [id(sibling), sibling]]);
  const reads: string[] = [];
  function exact(selection: ResolvedSelection) {
    const port = assets.get(selection.distribution.id);
    if (!port) throw new RecipeError("unavailable");
    requireSelection(selection, port.description.selection);
    return port;
  }
  const source: EngineSource = {
    async profiles(selection, signal) {
      reads.push(`profiles:${selection.distribution.id}`);
      signal.throwIfAborted();
      return exact(selection).catalog;
    },
    async worker(selection, signal) {
      reads.push(`worker:${selection.distribution.id}`);
      return load(exact(selection), signal);
    },
  };
  async function run(port: FixturePort, saved?: SliceRecipe, provider = source) {
    // Fresh client and plate inputs on every reopen, with no previous validation state.
    const f = plateInput(port.description);
    const client = createClient(port.description, provider);
    if (!saved) {
      const checked = await client.request(f.validate(), f.options);
      if (checked.op !== "validate") throw Error("Expected validation");
      saved = checked.recipe;
    }
    const done = await client.request(f.slice(saved, "slice"), f.options);
    if (done.op !== "slice") throw Error("Expected an artifact");
    return { result: done.result, values: await download(done.file) };
  }
  async function refuse(port: FixturePort, saved: SliceRecipe, provider = source) {
    const from = reads.length;
    try {
      await run(port, saved, provider);
    } catch (error) {
      if (!(error instanceof RecipeError || error instanceof PlateError)) throw error;
      return { reason: error.reason, reads: reads.slice(from) };
    }
    throw Error("An inexact recipe unexpectedly ran");
  }

  const first = await run(original);
  const second = await run(sibling);
  const saved = JSON.parse(JSON.stringify(first.result)).recipe as SliceRecipe;
  const savedSibling = JSON.parse(JSON.stringify(second.result)).recipe as SliceRecipe;
  const reopened = await run(original, saved);
  const differentDistribution = await refuse(sibling, saved);
  const foreignCatalog = await refuse(original, saved, {
    ...source,
    async profiles() {
      reads.push(`foreign-profiles:${id(sibling)}`);
      return sibling.catalog;
    },
  });

  assets.delete(id(original));
  const unavailable = await refuse(original, saved);
  const siblingAlone = await run(assets.get(id(sibling))!, savedSibling);

  assets.set(id(original), rebuilt);
  const differentBuild = await refuse(rebuilt, saved);
  const newBuild = await run(rebuilt);

  assets.set(id(original), updated);
  const differentCatalog = await refuse(updated, newBuild.result.recipe);
  const newCatalog = await run(updated);
  const siblingAfter = await run(assets.get(id(sibling))!, savedSibling);
  return {
    displayNames: [original.displayName, sibling.displayName],
    first, second, reopened, siblingAlone, newBuild, newCatalog, siblingAfter,
    differentDistribution, foreignCatalog, unavailable, differentBuild, differentCatalog,
  };
}

Object.assign(window, { attempt, preflight, identity });
