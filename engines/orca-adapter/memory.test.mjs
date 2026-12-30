import { expect, test } from "bun:test";
import { EventEmitter } from "node:events";
import { profile, snapshot, timeline } from "./memory.mjs";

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
