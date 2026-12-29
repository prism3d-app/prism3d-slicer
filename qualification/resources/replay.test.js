import { expect, test } from "bun:test";
import { check, deadlineMs } from "./check.mjs";
import { fixtures, scaleFixtures } from "./fixtures.mjs";
import { checkProbe } from "./probe/check.mjs";

test("the three pinned STL fixtures fit the frozen triangle interface", () => {
  const { nine, short, box } = fixtures();
  expect([nine, short, box].map((mesh) => mesh.length / 9)).toEqual([4032, 448, 12]);
  expect(nine.every((n) => Math.abs(n) <= 271)).toBe(true);
});

test("vary shell count and height independently under the same input guards", () => {
  const { pair, wide, tall, nine } = scaleFixtures();
  for (const [mesh, count, height] of [[pair, 2, 1], [wide, 9, 1], [tall, 1, 20], [nine, 9, 140]]) {
    expect(mesh.length / 9).toBe(448 * count);
    expect(mesh.every((n) => Math.abs(n) <= 271)).toBe(true);
    expect(new Set(mesh.filter((_, i) => i % 3 === 2))).toEqual(new Set([0, height]));
  }
  expect(wide.every((n, i) => i % 3 === 2 || n === nine[i])).toBe(true);
});

const interrupted = {
  outcome: "deadline",
  progress: 15,
  elapsedMs: deadlineMs,
  closedMs: deadlineMs + 1,
  outputBytes: 0,
  initialHeapBytes: 256 * 1024 * 1024,
  loadMs: 100,
  startupMs: 150,
  retained: true,
};

test("only an active slice reaching the real deadline reproduces the refusal", () => {
  check(interrupted, "deadline");
  for (const change of [
    { outcome: "failed" }, { outcome: "cancelled" }, { progress: 0 },
    { elapsedMs: 100 }, { closedMs: 100 }, { outputBytes: 1 }, { retained: false },
    { sliceMs: 100 }, { heapBytes: interrupted.initialHeapBytes },
  ]) {
    expect(() => check({ ...interrupted, ...change }, "deadline")).toThrow();
  }
});

test("a terminated diagnostic cannot supply final counters or substitute a startup failure", () => {
  checkProbe(interrupted, "deadline");
  for (const change of [
    { evidence: {} }, { outcome: "unavailable" }, { outcome: "allocation-failed" },
    { outcome: "worker-error" }, { progress: 0 }, { outputBytes: 1 },
  ]) {
    expect(() => checkProbe({ ...interrupted, ...change }, "deadline")).toThrow();
  }
});

test("cancellation requires no output and leaves the input intact", () => {
  const cancelled = { ...interrupted, outcome: "cancelled", elapsedMs: 200, closedMs: 201 };
  check(cancelled, "cancelled");
  expect(() => check({ ...cancelled, progress: 1 }, "cancelled")).toThrow();
  expect(() => check({ ...cancelled, outputBytes: 1 }, "cancelled")).toThrow();
  expect(() => check({ ...cancelled, retained: false }, "cancelled")).toThrow();
});

test("recovery needs output from the right workload and variant", () => {
  const box = {
    ...interrupted, outcome: "returned", heapBytes: interrupted.initialHeapBytes,
    sliceMs: 250, outputBytes: 84063, printEnd: true, layers: 15,
  };
  check(box, "returned", 15);
  expect(() => check(box, "returned", 28)).toThrow();
  expect(() => check({ ...box, outputBytes: 0 }, "returned", 15)).toThrow();
  expect(() => check({ ...box, printEnd: false }, "returned", 15)).toThrow();
});
