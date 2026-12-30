import { bind as bindPlate, type Native } from "./port";

export type { Native };

const large = 1024 * 1024;

interface FileNode {
  name: string;
  usedBytes: number;
  contents: Uint8Array<ArrayBuffer>;
}

interface ScratchFS {
  filesystems: { MEMFS: { expandFileStorage(node: FileNode, end: number): void } };
  streams: ({ node: FileNode } | null)[];
}

// Emscripten 6.0.10 calls expandFileStorage from write *after* boundScratch
// charged the entire logical growth. Leave writes, usedBytes and truncate to
// MEMFS. Only replace the geometric allocate-and-copy step for large exports.
function growExports(fs: ScratchFS, limit: number) {
  const memfs = fs.filesystems.MEMFS;
  const expand = memfs.expandFileStorage;
  const stores = new Set<ArrayBuffer>();
  memfs.expandFileStorage = (node, end) => {
    if (end < large || !(node.name.endsWith(".gcode.tmp") || node.name.endsWith(".postprocess"))) {
      return expand(node, end);
    }
    const previous = node.contents;
    if (stores.has(previous.buffer)) {
      if (end > previous.length) previous.buffer.resize(end);
      return;
    }
    if (stores.size === 2) throw Error("Unexpected additional export scratch");
    // A small-file doubling may already have crossed the threshold.
    const storage = new ArrayBuffer(Math.max(end, node.usedBytes), { maxByteLength: limit });
    if (!storage.resizable) throw Error("Resizable export storage required");
    const view = new Uint8Array(storage);
    view.set(previous.subarray(0, node.usedBytes));
    stores.add(storage);
    node.contents = view;
  };

  return () => {
    memfs.expandFileStorage = expand;
    // A successful _execute already checked the job directory is empty.
    // Never invalidate an open, unlinked file or touch the WASM output.
    if (fs.streams.some(stream => stream && stores.has(stream.node.contents?.buffer))) {
      throw Error("Export scratch still open");
    }
    let released = 0;
    for (const store of stores) {
      released += store.byteLength;
      store.resize(0);
    }
    return released;
  };
}

export function bind(engine: Native, index: number, scratchLimit: number) {
  const { run, scratch } = bindPlate(engine, index, scratchLimit);
  const metrics = Object.assign(scratch, { releasedBytes: 0 });
  const withExtents: typeof run = (job, emit) => {
    const release = growExports(engine.FS, scratchLimit);
    const result = run(job, emit);
    if ("failure" in result) return result; // Disposable worker, no handoff.
    metrics.releasedBytes = release();
    // Both large passes must exercise the candidate, not silently run the
    // stock allocator if the pinned MEMFS call site changes.
    const expected = [scratch.firstPassBytes, scratch.postBytes].filter(n => n >= large);
    if (metrics.releasedBytes !== expected.reduce((a, b) => a + b, 0)) return { failure: "native" };
    return result;
  };
  return { run: withExtents, scratch: metrics };
}
