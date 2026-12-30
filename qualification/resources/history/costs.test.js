import { expect, test } from "bun:test";
import { cpuDelta, historyCosts } from "../history-costs.mjs";

const before = "usage_usec 8000\nnr_throttled 2\nthrottled_usec 4500\n";

test("CPU counts are per job, not container lifetime or wall time lost", () => {
  const after = "nr_throttled 5\nuser_usec 9970\nusage_usec 11001\nthrottled_usec 11000\n";
  expect(cpuDelta(before, after)).toEqual({ usageMs: 3.001, throttledMs: 6.5, throttledPeriods: 3 });
  expect(cpuDelta(before, before)).toEqual({ usageMs: 0, throttledMs: 0, throttledPeriods: 0 });
  for (const bad of [
    before.replace("8000", "7999"), before.replace("8000", "NaN"),
    before.replace("nr_throttled", "nr_periods"), before.replace("4500", "1.5"),
    before.replace("4500", "9007199254740992"),
  ]) expect(() => cpuDelta(before, bad)).toThrow("cpu.stat");
});

// The ready message took 5 ms before the slice clock started. The nested
// wall timers and milestones all come from the worker, not the page.
const plate = {
  sliceMs: 1000, elapsedMs: 1300, cpu: { usageMs: 1400, throttledMs: 0, throttledPeriods: 0 },
  memory: [
    { progress: 1, ms: 10 }, { progress: 15, ms: 20 },
    { progress: 80, ms: 800 }, { progress: 97, ms: 920 }, { progress: 98, ms: 995 },
  ],
  walls: [
    { done: -1, ms: 20 }, { done: 0, ms: 30 },
    { done: 700, ms: 730, arachneMs: 620, skeletonMs: 300, voronoiMs: 100, pathsMs: 260 },
  ],
};

test("the full slice reconciles without double counting Voronoi, startup or postprocessing", () => {
  const { exclusiveMs } = historyCosts(plate);
  expect(exclusiveMs).toEqual({
    loadToLoop: 20, voronoi: 100, otherSkeleton: 200, paths: 260, otherArachne: 60,
    otherLoop: 80, loopToGenerate: 70, generateToLastLayer: 120, lastLayerToCollect: 75,
    outsideMilestones: 15,
  });
  expect(Object.values(exclusiveMs).reduce((a, b) => a + b)).toBe(plate.sliceMs);
});

test("no costs for a missing milestone, inconsistent clocks or impossible nesting", () => {
  expect(() => historyCosts({ ...plate, cpu: undefined })).toThrow("CPU");
  for (const percent of [1, 80, 97, 98]) {
    const memory = plate.memory.filter(({ progress }) => progress !== percent);
    expect(() => historyCosts({ ...plate, memory })).toThrow(`${percent}%`);
  }
  for (const change of [
    { ms: 801 }, { ms: 620 }, { arachneMs: Infinity }, { pathsMs: 321 }, { voronoiMs: 301 },
  ]) {
    const walls = plate.walls.with(-1, { ...plate.walls.at(-1), ...change });
    expect(() => historyCosts({ ...plate, walls })).toThrow("Inconsistent history interval");
  }
  expect(() => historyCosts({ ...plate, sliceMs: 984 })).toThrow("outsideMilestones");
});
