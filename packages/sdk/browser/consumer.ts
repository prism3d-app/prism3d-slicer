import { createClient, SliceError, type EngineSource, type SliceEvent } from "@prism3d/slicer";
import { PlateError, type SliceRecipe } from "@prism3d/slicer/protocol";
import { engine, fixture, profiles } from "./fixture";

const loads: string[] = [];
const source: EngineSource = {
  async profiles({ distribution }) {
    loads.push(`profiles:${distribution.id}`);
    return profiles(distribution.id);
  },
  async worker({ distribution }) {
    loads.push(`worker:${distribution.id}`);
    return new Worker("/triangle.worker.js", { type: "module" });
  },
};

const chosen = createClient(engine(), source);
const unused = createClient(engine("other"), source);
const { validate, slice, mesh, overrides, options } = fixture();
const describe = JSON.stringify({ protocol: 1, id: "list", op: "describe" });

async function unsupported() {
  overrides.process.quality = "unknown";
  try {
    await chosen.request(validate(), options);
  } catch (error) {
    if (!(error instanceof PlateError)) throw error;
    return error.reason;
  } finally {
    overrides.process.quality = "fine";
  }
  throw Error("Expected invalid quality to be refused");
}

async function interruptions(recipe: SliceRecipe) {
  const failures = [];
  for (const id of ["cancel-me", "failure", "engine-timeout", "stalled"]) {
    const cancel = new AbortController();
    const progress: number[] = [];
    try {
      await chosen.request(slice(recipe, id), {
        ...options, signal: cancel.signal, timeoutMs: id === "stalled" ? 2_000 : options.timeoutMs,
        onEvent(event) {
          if (event.op !== "progress") return;
          progress.push(event.percent);
          if (id === "cancel-me") cancel.abort();
        },
      });
      throw Error(`Unexpected slice result for ${id}`);
    } catch (error) {
      if (!(error instanceof SliceError)) throw error;
      failures.push({ reason: error.reason, code: error.diagnostic?.code ?? null, progress });
    }
  }
  return failures;
}

async function exercise() {
  const descriptions = await Promise.all([chosen.request(describe), unused.request(describe)]);
  const discovered = descriptions.map((d) => d.op === "describe" && d.description.selection.distribution.id);
  const discoveryLoads = loads.slice();
  const refusal = await unsupported();
  const checked = await chosen.request(validate(), options);
  if (checked.op !== "validate") throw Error("Expected a validated recipe");
  const validationLoads = loads.slice();
  const failures = await interruptions(checked.recipe);
  const events: SliceEvent[] = [];
  const done = await chosen.request(slice(checked.recipe), { ...options, onEvent: (event) => events.push(event) });
  if (done.op !== "slice") throw Error("Expected a complete artifact");
  const link = document.createElement("a");
  link.download = "fixture.gcode";
  link.href = URL.createObjectURL(done.file.download());
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 0);
  done.file.dispose();
  let disposed = false;
  try {
    done.file.download();
  } catch (error) {
    disposed = error instanceof SliceError && error.reason === "disposed";
  }
  return {
    discovered, discoveryLoads, validationLoads, loads, refusal, failures, events, disposed,
    inputX: new DataView(mesh.buffer).getFloat32(12, true), estimates: done.estimates,
    output: done.result.output, sameRecipe: JSON.stringify(done.result.recipe) === JSON.stringify(checked.recipe),
  };
}

Object.assign(window, { exercise });
