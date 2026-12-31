import { expect, test } from "bun:test";
import { EventEmitter } from "node:events";
import { checkScratchProbe, nineAttempt, profile, snapshot, timeline } from "./memory.mjs";

test("keep file and overlapping shmem separate; require cgroup counters", () => {
  const values = { current: "50\n", peak: "93\n", stat: "anon 21\nfile 25\nkernel 4\nshmem 7\n" };
  expect(snapshot(key => values[key])).toEqual({ current: 50, peak: 93, anon: 21, file: 25, shmem: 7 });
  for (const stat of ["anon 1\nfile 2", "anon -1\nfile 2\nshmem 1"]) {
    expect(() => snapshot(key => key === "stat" ? stat : values[key])).toThrow();
  }
});

test("a previous run's kernel peak is not a sampled phase maximum", () => {
  let current = 5;
  const trace = timeline(() => ({ current, peak: 90, anon: current - 1 }));
  current = 36;
  trace.record();
  current = 10;
  trace.enter("process");
  current = 12;
  trace.record();
  expect(trace.phases.startup.high).toEqual({ current: 36, peak: 90, anon: 35 });
  expect(trace.phases.startup.endCurrent).toBe(10);
  expect(trace.phases.process.high.current).toBe(12);
  expect(trace.phases.process.endPeak).toBe(90);
});

test("nine-knurl evidence distinguishes a refused first-pass growth from other limits", () => {
  const row = {
    failure: "limit", elapsedMs: 59_480, loaded: true,
    events: [{ op: "progress", percent: 85 }, { op: "warning", message: "private" }],
    budget: { outputBytes: 524288, scratchBytes: 8388608, timeoutMs: 60_000 },
    evidence: {
      firstPassBytes: 8126000, postBytes: 0, scratchBytes: 8388000, refusedGrowth: 1024,
      capacity: 123456, settings: "private",
    },
  };
  const observed = nineAttempt(row);
  expect(observed).toMatchObject({
    failure: "limit", lastProgress: 85, elapsedMs: 59_480, firstPassScratchRefused: true,
    scratchBytes: 8388000, refusedGrowth: 1024, scratchLimit: 8388608, postBytes: 0,
  });
  expect(JSON.stringify(observed)).not.toContain("private");
  for (const delta of [
    { refusedGrowth: 0 }, { refusedGrowth: 608 }, { scratchBytes: 8388609 },
    { firstPassBytes: 0 }, { postBytes: 1 }, { firstPassBytes: 8388001 },
  ]) {
    expect(nineAttempt({ ...row, evidence: { ...row.evidence, ...delta } }).firstPassScratchRefused).toBe(false);
  }
  const timeout = { ...row, failure: "timeout", elapsedMs: 60_100, evidence: undefined };
  expect(nineAttempt(timeout)).toMatchObject({ failure: "timeout", firstPassScratchRefused: false });
  expect(nineAttempt({ ...row, events: [{ op: "progress", percent: 40 }] }).firstPassScratchRefused).toBe(false);
});

test("a scratch-only probe needs a real refusal after the same section work, never a returned file", () => {
  const sections = { calls: 12591, checks: 126, hits: 12276 };
  const first = { evidence: { firstPassBytes: 149433950, sections } };
  const row = {
    loaded: true, failure: "limit", events: [{ op: "progress", percent: 92 }],
    budget: { outputBytes: 524288, scratchBytes: 8388608, timeoutMs: 900_000 },
    evidence: { firstPassBytes: 8126000, postBytes: 0, scratchBytes: 8388000, refusedGrowth: 1024, sections },
  };
  expect(checkScratchProbe(row, first).firstPassScratchRefused).toBe(true);
  for (const change of [
    { failure: "timeout" }, { result: {} }, { gcode: "partial" }, { loaded: false },
    { budget: { ...row.budget, timeoutMs: 60_000 } }, { evidence: { ...row.evidence, sections: {} } },
  ]) expect(() => checkScratchProbe({ ...row, ...change }, first)).toThrow();
});

test("require ordered download markers and stop listening even on failure", async () => {
  const page = new EventEmitter();
  const sample = () => ({ current: 2, peak: 7 });
  const mark = name => page.emit("console", { type: () => "debug", text: () => `orca-memory:${name}` });
  const result = await profile(page, async enter => {
    for (const label of ["process", "export", "transfer", "download"]) mark(label);
    enter("inspect");
    return { layers: 700 };
  }, sample);
  expect(result.layers).toBe(700);
  expect(result.memory.inspect.endPeak).toBe(7);
  await expect(profile(page, async () => mark("download"), sample)).rejects.toThrow();
  expect(page.listenerCount("console")).toBe(0);
});
