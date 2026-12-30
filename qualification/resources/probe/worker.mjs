// Installed once after the embedded resources load, before the job. Charge
// cumulative logical growth, even for sparse writes. No credit on deletion,
// replacement or shrink; neither rename nor an open unlinked fd can reset it.
export function boundScratch(fs, limit, noSpace) {
  if (!Number.isSafeInteger(limit) || limit < 0) throw new RangeError("Bad scratch limit");
  const memfs = fs.filesystems.MEMFS;
  const stats = { scratchBytes: 0, refusedGrowth: 0, firstPassBytes: 0, postBytes: 0 };

  function reserve(node, end) {
    if (!Number.isSafeInteger(end) || end < 0) throw new RangeError("Bad file end");
    const growth = Math.max(0, end - node.usedBytes);
    if (stats.refusedGrowth || growth > limit - stats.scratchBytes) {
      stats.refusedGrowth ||= growth;
      throw new fs.ErrnoError(noSpace);
    }
    stats.scratchBytes += growth;
    if (node.name.endsWith(".gcode.tmp")) stats.firstPassBytes += growth;
    if (node.name.endsWith(".postprocess")) stats.postBytes += growth;
  }

  // This SDK caches the file operations at mount. msync calls the original
  // table directly. setattr/truncate goes through resizeFileStorage.
  const write = memfs.stream_ops.write;
  function guardedWrite(stream, buffer, offset, length, position) {
    if (length) reserve(stream.node, position + length);
    return write(stream, buffer, offset, length, position, false);
  }
  memfs.ops_table.file.stream.write = guardedWrite;
  memfs.stream_ops.write = guardedWrite;
  const resize = memfs.resizeFileStorage;
  memfs.resizeFileStorage = (node, size) => {
    if (size > node.usedBytes) reserve(node, size);
    return resize(node, size);
  };
  return stats;
}

function inspectCleanup(fs) {
  const jobs = fs.readdir("/tmp/orca-engine").filter((name) => name !== "." && name !== "..");
  const files = fs.streams.filter((stream) => stream?.path.startsWith("/tmp/orca-engine/"));
  return { remainingJobs: jobs.length, openFiles: files.length };
}

function classify(outcome, { refusedGrowth, refusedCall, remainingJobs, openFiles }) {
  if (remainingJobs || openFiles) return "cleanup-failed";
  if (refusedCall) return outcome === "failed" && !refusedGrowth ? "wall-limit" : "unexpected-refusal";
  if (!refusedGrowth) return outcome;
  return outcome === "failed" ? "scratch-limit" : "unexpected-export";
}

function configureLimits(engine, outputLimit, wallLimit, ceiling) {
  if (!Number.isSafeInteger(outputLimit) || outputLimit < 0 || outputLimit > ceiling)
    throw new RangeError("Bad output limit");
  if (wallLimit === undefined) return;
  // Both the limit and the first refused call must fit a signed Wasm i32.
  if (!Number.isInteger(wallLimit) || wallLimit <= 0 || wallLimit >= 0x7fffffff)
    throw new RangeError("Bad wall limit");
  engine._set_wall_limit(wallLimit);
}

export function probe(engine, triangles, { outputLimit, scratchLimit, fault, wallLimit, reuse }, ceiling = 512 * 1024) {
  configureLimits(engine, outputLimit, wallLimit, ceiling);
  if (reuse === true) engine._enable_reuse();
  const fs = engine.FS;
  const stats = boundScratch(fs, scratchLimit, engine._no_space());
  const result = engine._probe(triangles, outputLimit, fault === "revoke", fault === "pressure");
  const evidence = {
    ...stats, ...inspectCleanup(fs), acceptedBytes: engine._accepted_bytes(),
    blockBytes: engine._block_bytes(), pressureBytes: engine._pressure_bytes(),
  };
  if (wallLimit !== undefined) evidence.refusedCall = engine._refused_call();
  if (reuse !== undefined) {
    evidence.hits = engine._reuse_hits();
    evidence.builds = engine._diagram_builds();
  }
  const outcome = classify(engine.UTF8ToString(result), evidence);
  return { outcome, evidence, length: outcome === "returned" ? evidence.acceptedBytes : 0 };
}
