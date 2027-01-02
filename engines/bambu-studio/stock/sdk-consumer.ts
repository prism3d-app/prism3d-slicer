import { createClient, SliceError, type EngineSource, type JobOptions, type SliceEvent } from "@prism3d/slicer";
import { PlateError, RecipeError, prepareRecipe, type SliceRecipe } from "@prism3d/slicer/protocol";
import { digest, fixtureMesh, placedBox, select, type Candidate } from "./sdk-fixture";

const control = (op: string, id: string, fields = {}) => JSON.stringify({ protocol: 1, op, id, ...fields });
type Warning = Extract<SliceEvent, { op: "warning" }>;

function selectionKey(selection: unknown) {
  return JSON.stringify(selection, (_, value: unknown) =>
    value !== null && typeof value === "object" && !Array.isArray(value)
      ? Object.fromEntries(Object.keys(value).sort().map(key => [key, (value as Record<string, unknown>)[key]]))
      : value);
}

function sourceFor(candidate: Candidate, { catalog, description }: Awaited<ReturnType<typeof select>>) {
  const expected = selectionKey(description.selection);
  let workers = 0;
  function authorize(selection: typeof description.selection, signal: AbortSignal) {
    signal.throwIfAborted();
    if (selectionKey(selection) !== expected) throw Error("Changed Bambu selection");
  }
  const source: EngineSource = {
    async profiles(selection, signal) {
      authorize(selection, signal);
      return catalog;
    },
    async worker(selection, signal) {
      authorize(selection, signal);
      const worker = new Worker("/sdk.worker.js", { type: "module" });
      worker.postMessage(candidate);
      workers++;
      return worker;
    },
  };
  return { client: createClient(description, source), description, workers: () => workers };
}

function plateRequest(transform: readonly number[]) {
  return {
    plate: {
      id: "h3c-box", units: "mm", materials: [0], layerHeights: [],
      objects: [{ id: "box", parts: [{ id: "solid", kind: "solid", mesh: "mesh", material: 0, transform, paint: [] }] }],
    },
    overrides: { distributionId: "bambu-studio", machine: {}, process: {}, filaments: [{}], local: {} },
  };
}

type Host = ReturnType<typeof sourceFor>;

async function prepareFixture(host: Host, mesh: Uint8Array, transform = placedBox as readonly number[]) {
  const request = plateRequest(transform);
  const options: JobOptions = { meshes: new Map([["mesh", mesh]]), timeoutMs: 45_000 };
  const checked = await host.client.request(control("validate", "validate", {
    ...request, selection: host.description.selection,
  }), options);
  if (checked.op !== "validate") throw Error("Missing SDK validation");
  const recipe = prepareRecipe(JSON.parse(JSON.stringify(checked.recipe)), host.description.selection);
  const slice = (id: string, pin: SliceRecipe = recipe) => control("slice", id, { ...request, recipe: pin });
  return { recipe, slice, options };
}

async function refusal(result: Promise<unknown>) {
  try {
    await result;
  } catch (error) {
    if (error instanceof SliceError) return error.diagnostic?.code ?? error.reason;
    if (error instanceof RecipeError || error instanceof PlateError) return error.reason;
    throw error;
  }
  throw Error("Expected an SDK refusal");
}

async function exerciseRefusals(host: Host, fixture: Awaited<ReturnType<typeof prepareFixture>>) {
  const { recipe, slice, options } = fixture;
  const changed = { ...recipe, selection: { ...recipe.selection, format: "gcode" } };
  const wrongFormat = await refusal(host.client.request(slice("wrong-format", changed), options));
  if (host.workers() !== 0) throw Error("Validation or format refusal started a worker");

  const moved = await prepareFixture(host, fixtureMesh(), placedBox.map((value, index) => index === 3 ? value + 1 : value));
  const wrongPlacement = await refusal(host.client.request(moved.slice("moved"), moved.options));
  const edited = fixtureMesh();
  new DataView(edited.buffer).setFloat32(0, 7, true);
  const altered = await prepareFixture(host, edited);
  const wrongMesh = await refusal(host.client.request(altered.slice("edited"), altered.options));

  const abort = new AbortController();
  const cancelled = await refusal(host.client.request(slice("cancel"), {
    ...options, signal: abort.signal,
    onEvent(event) { if (event.op === "progress") abort.abort(); },
  }));
  return { wrongFormat, wrongPlacement, wrongMesh, cancelled };
}

async function exercise(candidate: Candidate) {
  const host = sourceFor(candidate, await select(candidate));
  const { client } = host;
  const listed = await client.request(control("describe", "describe"));
  if (listed.op !== "describe" || listed.description.selection.format !== "3mf")
    throw Error("Missing Bambu 3MF description");
  const fixture = await prepareFixture(host, fixtureMesh());
  const refused = await exerciseRefusals(host, fixture);
  const warnings: Warning[] = [];
  const done = await client.request(fixture.slice("retry"), {
    ...fixture.options, onEvent(event) { if (event.op === "warning") warnings.push(event); },
  });
  if (done.op !== "slice" || JSON.stringify(done.result.recipe) !== JSON.stringify(fixture.recipe))
    throw Error("Bambu returned a different SDK recipe");
  const file = done.file.download();
  done.file.dispose();
  const bytes = new Uint8Array(await file.arrayBuffer());
  return {
    ...refused, workers: host.workers(), warnings, result: done.result,
    archive: bytes.toBase64(), bytes: bytes.byteLength, sha256: await digest(bytes), transform: placedBox,
  };
}

Object.assign(globalThis, { exercise });
