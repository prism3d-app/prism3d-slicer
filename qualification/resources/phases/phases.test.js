import { expect, test } from "bun:test";
import { phaseFixtures } from "../fixtures.mjs";
import { checkProbe } from "../probe/check.mjs";
import { probe } from "../probe/worker.mjs";
import { checkWalls } from "./check.mjs";

test("the 5 mm controls change only Z from the corresponding short knurls", () => {
  const { short, one5, wide, nine5 } = phaseFixtures();
  for (const [base, raised] of [[short, one5], [wide, nine5]]) {
    expect(raised.length).toBe(base.length);
    expect(raised.every((n, i) => n === base[i] * (i % 3 === 2 ? 5 : 1))).toBe(true);
  }
});

function sample(done, layers = 700) {
  const n = Math.max(0, done);
  return {
    done, layers, progress: 15, ms: 500 + 100 * n,
    single: n * 9, multiple: Math.min(n, layers - 1) * 9,
    arachneMs: n * 85, skeletonMs: n * 40, voronoiMs: n * 18, pathsMs: n * 30,
  };
}

test("require a contiguous, timed prefix of real work, not just 15% or an inferred final layer", () => {
  const walls = [-1, 0, 1, 25, 50].map((n) => sample(n));
  const result = { walls, outcome: "deadline", progress: 15, elapsedMs: 60_000 };
  checkWalls(result, 9, 700);
  for (const change of [
    { walls: [] }, { walls: walls.slice(0, 2) }, { walls: walls.filter((s) => s.done !== 25) },
    { progress: 25 }, { outcome: "returned" }, { elapsedMs: 1 },
  ]) expect(() => checkWalls({ ...result, ...change }, 9, 700)).toThrow();
  for (const change of [
    { layers: 699 }, { single: 449 }, { multiple: 451 }, { progress: 25 }, { ms: 900 },
    { voronoiMs: 3000 }, { pathsMs: 2400 }, { arachneMs: NaN }, { skeletonMs: 999 },
  ]) {
    const bad = walls.with(-1, { ...walls.at(-1), ...change });
    expect(() => checkWalls({ ...result, walls: bad }, 9, 700)).toThrow();
  }
});

test("a completed wall loop ends with the single-inset top, even on a later export refusal", () => {
  const walls = [-1, 0, 1, 25].map((n) => sample(n, 25));
  const result = { walls, outcome: "scratch-limit", progress: 97, elapsedMs: 4000 };
  checkWalls(result, 9, 25);
  expect(() => checkWalls({ ...result, outcome: "deadline", progress: 15 }, 9, 25)).toThrow();
  walls.at(-1).multiple = 225;
  expect(() => checkWalls(result, 9, 25)).toThrow();
});

test("refuse before a wall call, not after export or on a generic failure", () => {
  const limits = { outputLimit: 100, scratchLimit: 200, wallLimit: 17 };
  const evidence = {
    refusedCall: 18, remainingJobs: 0, openFiles: 0, scratchBytes: 10,
    firstPassBytes: 0, postBytes: 0, acceptedBytes: 0, blockBytes: 0, refusedGrowth: 0, pressureBytes: 0,
  };
  const result = {
    outcome: "wall-limit", progress: 15, retained: true, initialHeapBytes: 100,
    heapBytes: 100, sliceMs: 20, outputBytes: 0, evidence,
  };
  const verify = (record) => checkProbe(record, "wall-limit", undefined, limits);
  verify(result);
  for (const change of [
    { refusedCall: 0 }, { refusedCall: 17 }, { refusedCall: 19 }, { firstPassBytes: 1 },
    { acceptedBytes: 1 }, { openFiles: 1 }, { remainingJobs: 1 }, { refusedGrowth: 1 },
  ]) expect(() => verify({ ...result, evidence: { ...evidence, ...change } })).toThrow();
  expect(() => verify({ ...result, outcome: "failed" })).toThrow();
  expect(() => verify({ ...result, outputBytes: 1 })).toThrow();
  for (const wallLimit of [0, -1, 1.5, NaN, 0x7fffffff, 2 ** 32])
    expect(() => probe({}, 1, { ...limits, wallLimit })).toThrow("Bad wall limit");
});
