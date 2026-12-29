import { createClient, SliceError, type EngineSource, type SliceEvent } from "@prism3d/slicer";
import { PlateError } from "@prism3d/slicer/protocol";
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

async function exercise() {
  const descriptions = await Promise.all([chosen.request(describe), unused.request(describe)]);
  const discovered = descriptions.map((d) => d.op === "describe" && d.description.selection.distribution.id);
  const discoveryLoads = loads.slice();
  overrides.process.quality = "unknown";
  let refusal;
  try {
    await chosen.request(validate(), options);
  } catch (error) {
    if (!(error instanceof PlateError)) throw error;
    refusal = error.reason;
  }
  overrides.process.quality = "fine";
  const checked = await chosen.request(validate(), options);
  if (checked.op !== "validate") throw Error("Expected a validated recipe");
  const validationLoads = loads.slice();
  const failures = [];
  for (const id of ["cancel-me", "failure"]) {
    const cancel = new AbortController();
    try {
      await chosen.request(slice(checked.recipe, id), {
        ...options, signal: cancel.signal,
        onEvent(event) {
          if (event.op === "progress" && id === "cancel-me") cancel.abort();
        },
      });
    } catch (error) {
      if (!(error instanceof SliceError)) throw error;
      failures.push(error.diagnostic?.code ?? error.reason);
    }
  }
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
