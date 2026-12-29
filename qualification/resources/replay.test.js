import { expect, test } from "bun:test";
import { check, deadlineMs } from "./check.mjs";
import { fixtures } from "./fixtures.mjs";

test("the three pinned STL fixtures fit the frozen triangle interface", () => {
  const { nine, short, box } = fixtures();
  expect([nine, short, box].map((mesh) => mesh.length / 9)).toEqual([4032, 448, 12]);
  expect(nine.every((n) => Math.abs(n) <= 271)).toBe(true);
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
