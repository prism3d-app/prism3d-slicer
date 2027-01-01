import type { WorkerRequest } from "@prism3d/slicer";
import { serve, type Port } from "../worker";
import { fixturePort, type Edition, type Variant } from "./fixture";

interface Start {
  variant: Variant;
  edition: Edition;
  module: WebAssembly.Module;
  limit: number;
}

// This shape belongs to these test ports only, not to the adapter SDK.
interface Native {
  memory: WebAssembly.Memory;
  _initialize(): void;
  mesh(): number;
  placement(): number;
  measure_bounds(spacing: number, limit: number): number;
  output(): number;
}

function onlyPart({ objects }: WorkerRequest["plate"]) {
  if (objects.length !== 1 || objects[0]?.parts.length !== 1) return;
  return objects[0].parts[0];
}

function bind(module: WebAssembly.Module): Port["run"] {
  return (job, emit) => {
    const part = onlyPart(job.plate);
    const spacing = job.settings.process["spacing"];
    if (!part || typeof spacing !== "number" || !Number.isInteger(spacing)) return { failure: "unsupported" };
    const mesh = job.readMesh(part.mesh);
    if (mesh.byteLength !== 36) return { failure: "unsupported" };
    const progress = (percent: number) => emit({ op: "progress", percent });
    const native = new WebAssembly.Instance(module, { fixture: { progress } }).exports as unknown as Native;
    native._initialize();
    const memory = native.memory.buffer;
    new Uint8Array(memory, native.mesh(), mesh.length).set(mesh);
    new Float64Array(memory, native.placement(), 12).set(part.transform);
    const size = native.measure_bounds(spacing, job.maxOutputBytes);
    if (size !== 12) return { failure: size === -2 ? "limit" : "native" };
    emit({ op: "warning", code: "bounds", message: "Test bounds only; not printable" });
    return { bytes: new Uint8Array(memory, native.output(), size), estimates: { grams: null, seconds: null } };
  };
}

// The trusted fixture host posts a verified module first, then hands
// ownership of this worker to the unmodified SDK.
globalThis.onmessage = ({ data: { variant, edition, module, limit } }: MessageEvent<Start>) => {
  const ready = fixturePort(variant, limit, edition);
  globalThis.onmessage = async ({ data }: MessageEvent<unknown>) => {
    globalThis.onmessage = null;
    await serve({ ...await ready, run: bind(module) }, data);
  };
};
