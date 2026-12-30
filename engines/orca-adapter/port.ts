import type { SliceEvent } from "@prism3d/slicer";
import type { Port } from "../../families/slic3r/worker";
import { boundScratch } from "../../qualification/resources/probe/worker.mjs";
import { maxInput, maxScratch } from "./selection";

export interface Native {
  HEAPU8: Uint8Array<ArrayBuffer>;
  FS: Parameters<typeof boundScratch>[0];
  UTF8ToString(ptr: number): string;
  report(percent: number, code: string, message: string): void;
  _mesh(): number;
  _object_id(): number;
  _transform(): number;
  _add(floats: number, material: number): number;
  _execute(index: number, layer: number, limit: number): number;
  _no_space(): number;
  _gcode(): number;
  _grams(): number;
  _seconds(): number;
  _settings(): number;
  _conformance(): number;
}

type Job = Parameters<Port["run"]>[0];
type Failure = "limit" | "unsupported";

function solid({ parts }: Job["plate"]["objects"][number]) {
  const part = parts[0];
  return parts.length === 1 && part?.kind === "solid" ? part : undefined;
}

function stage(engine: Native, job: Job): Failure | undefined {
  const { objects, materials } = job.plate;
  if (materials.some((tool, slot) => slot !== tool)) return "unsupported";
  if (objects.length > 16) return "limit";
  let remaining = maxInput;
  for (const object of objects) {
    const part = solid(object);
    if (!part || part.material === null) return "unsupported";
    const mesh = job.readMesh(part.mesh);
    if (mesh.length > remaining) return "limit";
    remaining -= mesh.length;
    // All IDs were restricted to 128 ASCII bytes by the protocol decoder.
    engine.HEAPU8.set(new TextEncoder().encode(object.id + "\0"), engine._object_id());
    new Float64Array(engine.HEAPU8.buffer, engine._transform(), 12).set(part.transform);
    engine.HEAPU8.set(mesh, engine._mesh());
    if (!engine._add(mesh.byteLength / 4, part.material)) return "limit";
  }
  return undefined;
}

function result(engine: Native, size: number, limit: number): ReturnType<Port["run"]> {
  if (size === -1) return { failure: "unsupported" };
  // Wasm i32 pointers above 2 GiB are negative when returned to JS.
  const start = engine._gcode() >>> 0;
  if (size <= 0 || size > limit || !start || start + size > engine.HEAPU8.byteLength) {
    return { failure: "native" };
  }
  const estimate = (n: number) => n < 0 ? null : n;
  return {
    bytes: engine.HEAPU8.subarray(start, start + size),
    estimates: { grams: estimate(engine._grams()), seconds: estimate(engine._seconds()) },
  };
}

function events(emit: (event: SliceEvent) => void) {
  return (percent: number, code: string, message: string) => {
    if (percent < 0) emit({ op: "warning", code: `orca.${code}`, message });
    else emit({ op: "progress", percent });
  };
}

export function bind(engine: Native, index: number, scratchLimit: number) {
  if (scratchLimit > maxScratch) throw Error("Invalid scratch budget");
  const scratch = boundScratch(engine.FS, scratchLimit, engine._no_space());
  const run: Port["run"] = (job, emit) => {
    const failure = stage(engine, job);
    if (failure) return { failure };
    const height = job.settings.process["layer_height"];
    if (typeof height !== "number") return { failure: "unsupported" };
    engine.report = events(emit);
    const size = engine._execute(index, height, job.maxOutputBytes);
    if (scratch.refusedGrowth || size === -2) return { failure: "limit" };
    return result(engine, size, job.maxOutputBytes);
  };
  return { run, scratch };
}
