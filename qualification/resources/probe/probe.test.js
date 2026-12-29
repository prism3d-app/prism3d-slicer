import { expect, test } from "bun:test";
import { boundScratch, probe } from "./worker.mjs";
import { checkProbe, probeJobs } from "./check.mjs";
import { scaleJobs } from "./scale.mjs";

function filesystem() {
  const stream = {
    write({ node }, _buffer, _offset, length, position) {
      node.usedBytes = Math.max(node.usedBytes, position + length);
      return length;
    },
  };
  const memfs = {
    ops_table: { file: { stream: { ...stream } } },
    stream_ops: stream,
    resizeFileStorage(node, size) { node.usedBytes = size; },
  };
  return { filesystems: { MEMFS: memfs }, ErrnoError: Error, streams: [] };
}

test("charge both write paths, holes and resize before growth, across files", () => {
  const fs = filesystem();
  const stats = boundScratch(fs, 12, 51);
  const memfs = fs.filesystems.MEMFS;
  const first = { name: "plate.gcode.tmp", usedBytes: 0 };
  const post = { name: "plate.gcode.tmp.postprocess", usedBytes: 0 };
  const stream = memfs.ops_table.file.stream;
  stream.write({ node: first }, null, 0, 2, 4);
  stream.write({ node: first }, null, 0, 3, 0); // overwrite
  memfs.resizeFileStorage(first, 1); // no refund
  memfs.resizeFileStorage(first, 3);
  memfs.stream_ops.write({ node: post }, null, 0, 4, 0);
  expect(stats).toEqual({ firstPassBytes: 8, postBytes: 4, scratchBytes: 12, refusedGrowth: 0 });
  expect(() => stream.write({ node: post }, null, 0, 5, 4)).toThrow("51");
  expect(post.usedBytes).toBe(4);
  expect(() => stream.write({ node: first }, null, 0, 1, 0)).toThrow("51");
  expect(stats.refusedGrowth).toBe(5);
  expect(stats.scratchBytes).toBe(12);
});

test("invalid budgets and unsafe file ends fail before allocation", () => {
  for (const invalid of [-1, NaN, 0.5, Infinity]) {
    expect(() => boundScratch(filesystem(), invalid, 51)).toThrow();
    expect(() => probe({}, 1, { outputLimit: invalid })).toThrow("Bad output limit");
  }
  const fs = filesystem();
  boundScratch(fs, 0, 51);
  const memfs = fs.filesystems.MEMFS;
  const node = { name: "in.stl", usedBytes: 0 };
  expect(() => memfs.stream_ops.write({ node }, null, 0, 1, Number.MAX_SAFE_INTEGER)).toThrow("Bad file end");
  expect(() => memfs.resizeFileStorage(node, 1)).toThrow("51");
  expect(node.usedBytes).toBe(0);
});

test("even a faulty exporter claiming success after ENOSPC or failed cleanup cannot hand off output", () => {
  const fs = filesystem();
  const engine = {
    FS: { ...fs, readdir: () => [".", ".."] },
    _no_space: () => 51,
    _probe() {
      const node = { name: "in.stl", usedBytes: 0 };
      expect(() => fs.filesystems.MEMFS.resizeFileStorage(node, 10)).toThrow("51");
      return 1;
    },
    UTF8ToString: () => "returned",
    _accepted_bytes: () => 8, _block_bytes: () => 8, _pressure_bytes: () => 0,
  };
  const limits = { scratchLimit: 8, outputLimit: 8 };
  expect(probe(engine, 1, limits)).toMatchObject({ length: 0, outcome: "unexpected-export" });
  engine.FS = { ...filesystem(), readdir: () => ["slice-1"] };
  engine._probe = () => 1;
  expect(probe(engine, 1, limits)).toMatchObject({ length: 0, outcome: "cleanup-failed" });
  engine.FS = { ...filesystem(), readdir: () => [], streams: [{ path: "/tmp/orca-engine/slice-1/stale" }] };
  expect(probe(engine, 1, limits)).toMatchObject({ length: 0, outcome: "cleanup-failed" });
});

test("a wall refusal needs both a failed slice and the counter, never masking cleanup or handing off bytes", () => {
  function run(status, refused, jobs = []) {
    const engine = {
      FS: { ...filesystem(), readdir: () => jobs },
      _set_wall_limit: (calls) => expect(calls).toBe(17),
      _refused_call: () => refused,
      _no_space: () => 51, _probe: () => 1, UTF8ToString: () => status,
      _accepted_bytes: () => 0, _block_bytes: () => 0, _pressure_bytes: () => 0,
    };
    return probe(engine, 1, { wallLimit: 17, outputLimit: 100, scratchLimit: 200 });
  }
  expect(run("failed", 18)).toMatchObject({ length: 0, outcome: "wall-limit" });
  expect(run("failed", 0)).toMatchObject({ length: 0, outcome: "failed" });
  expect(run("returned", 18)).toMatchObject({ length: 0, outcome: "unexpected-refusal" });
  expect(run("failed", 18, ["stale"])).toMatchObject({ length: 0, outcome: "cleanup-failed" });
});

test("refusal evidence must distinguish a rejected final block from a late file-size check", () => {
  const limits = { outputLimit: 9, scratchLimit: 24 };
  const evidence = {
    remainingJobs: 0, openFiles: 0, scratchBytes: 20, firstPassBytes: 9, postBytes: 6,
    acceptedBytes: 6, blockBytes: 4, refusedGrowth: 0, pressureBytes: 0,
  };
  const result = {
    outcome: "output-limit", retained: true, progress: 97, sliceMs: 300,
    initialHeapBytes: 100, heapBytes: 100, outputBytes: 0, evidence,
  };
  const verify = (record) => checkProbe(record, "output-limit", 15, limits);
  verify(result);
  verify({ ...result, evidence: { ...evidence, blockBytes: 8 } }); // not just a one-byte overrun
  for (const change of [
    { postBytes: 10 }, { blockBytes: 3 }, { acceptedBytes: 0 }, { remainingJobs: 1 },
    { scratchBytes: 25 }, { refusedGrowth: 1 }, { pressureBytes: 1 },
  ]) {
    expect(() => verify({ ...result, evidence: { ...evidence, ...change } })).toThrow();
  }
  expect(() => verify({ ...result, outputBytes: 6 })).toThrow();
  expect(() => verify({ ...result, retained: false })).toThrow();
});

test("the original box probe still requires a one-byte boundary crossing", async () => {
  const simulate = (drift) => probeJobs(async (_fixture, expected, _layers, limits) => {
    if (expected === "returned") return { outputBytes: 10, evidence: { scratchBytes: 30, postBytes: 10 } };
    const extra = expected === drift ? 1 : 0;
    if (expected !== "scratch-limit") return { evidence: { acceptedBytes: 6, blockBytes: 4 + extra } };
    const postBytes = limits.scratchLimit < 20 ? 0 : 6;
    return { evidence: { scratchBytes: limits.scratchLimit - 3, refusedGrowth: 4 + extra, postBytes } };
  });
  await simulate();
  await expect(simulate("output-limit")).rejects.toThrow();
  await expect(simulate("scratch-limit")).rejects.toThrow();
});

test("a fixed scratch cap must block actual growth before post-processing", () => {
  const evidence = {
    remainingJobs: 0, openFiles: 0, scratchBytes: 20, firstPassBytes: 15, postBytes: 0,
    acceptedBytes: 0, blockBytes: 0, refusedGrowth: 8, pressureBytes: 0,
  };
  const verify = (change) => checkProbe({
    outcome: "scratch-limit", retained: true, progress: 97, sliceMs: 300,
    initialHeapBytes: 100, heapBytes: 100, outputBytes: 0, evidence: { ...evidence, ...change },
  }, "scratch-limit", undefined, { outputLimit: 12, scratchLimit: 24 });
  verify({});
  for (const change of [
    { refusedGrowth: 4 }, { scratchBytes: 25 }, { acceptedBytes: 1 },
    { openFiles: 1 }, { remainingJobs: 1 }, { pressureBytes: 1 },
  ]) expect(() => verify(change)).toThrow();
});

test("each interruption gets an exact-budget pair retry with a fresh heap", async () => {
  const control = { initialHeapBytes: 100, outputBytes: 12, evidence: { scratchBytes: 30 } };
  const jobs = [];
  await scaleJobs(async (fixture, expected, layers, limits) => {
    jobs.push({ fixture, expected, layers, limits });
    if (expected === "returned") return control;
    return { evidence: { acceptedBytes: 4, blockBytes: 5, postBytes: 0 } };
  });
  expect(jobs).toHaveLength(15);
  for (let i = 2; i < jobs.length; i += 2) {
    expect(jobs[i - 1].expected).not.toBe("returned");
    expect(jobs[i]).toEqual({
      fixture: "pair", expected: "returned", layers: 5,
      limits: { outputLimit: 12, scratchLimit: 30 },
    });
  }
  for (const change of [{ initialHeapBytes: 150 }, { outputBytes: 11 }, { evidence: { scratchBytes: 29 } }]) {
    await expect(scaleJobs(async (_fixture, expected, _layers, limits) => {
      if (expected !== "returned") return { evidence: { acceptedBytes: 4, blockBytes: 5 } };
      return limits.outputLimit === 12 ? { ...control, ...change } : control;
    })).rejects.toThrow();
  }
});

test("pressure evidence needs growth and a refused allocation, not just a failed slice", () => {
  const result = {
    outcome: "allocation-failed", retained: true, progress: 97, sliceMs: 300,
    initialHeapBytes: 100, heapBytes: 150, outputBytes: 0,
    evidence: {
      remainingJobs: 0, openFiles: 0, scratchBytes: 20, firstPassBytes: 9, postBytes: 6,
      acceptedBytes: 6, blockBytes: 4, refusedGrowth: 0, pressureBytes: 100,
    },
  };
  const verify = (record) => checkProbe(record, "allocation-failed", 15, { outputLimit: 10, scratchLimit: 24 });
  verify(result);
  expect(() => verify({ ...result, heapBytes: 100 })).toThrow();
  expect(() => verify({ ...result, outcome: "failed" })).toThrow();
  expect(() => verify({ ...result, evidence: { ...result.evidence, pressureBytes: 0 } })).toThrow();
});
