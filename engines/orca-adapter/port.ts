import type { SliceEvent } from "@prism3d/slicer";
import type { Port } from "../../families/slic3r/worker";
import { boundScratch } from "../../qualification/resources/probe/worker.mjs";
import { maxInput, maxOutput, maxScratch } from "./selection";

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

interface FileNode {
  name: string;
  usedBytes: number;
}

interface Operations {
  write(stream: { node: FileNode }, buffer: Uint8Array, offset: number, length: number, position: number): number;
}

interface Memfs {
  stream_ops: Operations;
  ops_table: { file: { stream: Operations } };
  resizeFileStorage(node: FileNode, size: number): void;
}

// Install outside boundScratch so an oversized final write is refused before
// charging any scratch. Orca writes .gcode.tmp first, then replaces it by
// rename from .postprocess and (with preheating enabled) .preheat. The file
// limit is per rewrite; scratch remains cumulative across every job file.
function boundOutput(
  fs: Native["FS"], limit: number, noSpace: number, stats: { refusedGrowth: number; refusedOutput: number },
) {
  const memfs: Memfs = fs.filesystems.MEMFS;
  const outputs = new WeakSet<FileNode>();
  function check(node: FileNode, end: number) {
    if (stats.refusedGrowth || stats.refusedOutput) throw new fs.ErrnoError(noSpace);
    if (node.name.endsWith(".postprocess") || node.name.endsWith(".preheat") || node.name.endsWith(".gcode")) {
      outputs.add(node);
    }
    if (outputs.has(node) && end > limit) {
      stats.refusedOutput = end;
      throw new fs.ErrnoError(noSpace);
    }
  }

  // Emscripten caches file operations at mount; msync uses stream_ops.
  const write = memfs.stream_ops.write;
  const guardedWrite: Operations["write"] = (stream, buffer, offset, length, position) => {
    if (length) check(stream.node, position + length);
    return write(stream, buffer, offset, length, position);
  };
  memfs.stream_ops.write = memfs.ops_table.file.stream.write = guardedWrite;
  const resize = memfs.resizeFileStorage;
  memfs.resizeFileStorage = (node, size) => {
    if (size > node.usedBytes) check(node, size);
    resize(node, size);
  };
}

export function openJobFiles(engine: Native) {
  return engine.FS.streams.some((stream: { path: string } | null) => stream?.path.startsWith("/tmp/orca-engine/"));
}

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

function validLimit(limit: number) {
  return Number.isSafeInteger(limit) && limit >= 1 && limit <= maxOutput;
}

export function bind(engine: Native, index: number, scratchLimit: number) {
  if (scratchLimit > maxScratch) throw Error("Invalid scratch budget");
  const noSpace = engine._no_space();
  const scratch = Object.assign(boundScratch(engine.FS, scratchLimit, noSpace), { refusedOutput: 0 });
  const run: Port["run"] = (job, emit) => {
    const limit = job.maxOutputBytes;
    if (!validLimit(limit)) return { failure: "limit" };
    const failure = stage(engine, job);
    if (failure) return { failure };
    const height = job.settings.process["layer_height"];
    if (typeof height !== "number") return { failure: "unsupported" };
    engine.report = events(emit);
    // One worker, one dispatch. Keep both guards active for the SDK's
    // conformance retries, which exercise smaller limits on the SDK writer.
    boundOutput(engine.FS, limit, noSpace, scratch);
    const size = engine._execute(index, height, limit);
    if (openJobFiles(engine)) return { failure: "native" };
    if (scratch.refusedGrowth || scratch.refusedOutput || size === -2) return { failure: "limit" };
    return result(engine, size, limit);
  };
  return { run, scratch };
}
