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

function classify(outcome, { refusedGrowth, remainingJobs, openFiles }) {
  if (remainingJobs || openFiles) return "cleanup-failed";
  if (!refusedGrowth) return outcome;
  return outcome === "failed" ? "scratch-limit" : "unexpected-export";
}

export function probe(engine, triangles, { outputLimit, scratchLimit, fault }) {
  if (!Number.isSafeInteger(outputLimit) || outputLimit < 0 || outputLimit > 512 * 1024)
    throw new RangeError("Bad output limit");
  const fs = engine.FS;
  const stats = boundScratch(fs, scratchLimit, engine._no_space());
  const result = engine._probe(triangles, outputLimit, fault === "revoke", fault === "pressure");
  const evidence = {
    ...stats, ...inspectCleanup(fs), acceptedBytes: engine._accepted_bytes(),
    blockBytes: engine._block_bytes(), pressureBytes: engine._pressure_bytes(),
  };
  const outcome = classify(engine.UTF8ToString(result), evidence);
  return { outcome, evidence, length: outcome === "returned" ? evidence.acceptedBytes : 0 };
}
