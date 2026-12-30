import { expect, test } from "bun:test";
import { checkBoundaries, checkEdge, checkStorage, compactLimits } from "./check.mjs";

test("require a measured vector growth and a smaller heap for the same move payload", () => {
  const moves = { count: 15_003_316, stride: 96 };
  const before = 2_029_846_528;
  const after = before + 1_610_612_736;
  const trace = { ...moves, oldSlots: 8_388_608, newSlots: 16_777_216, before, after };
  const verify = (change) => checkStorage({ moves: { ...trace, ...change }, heapBytes: after }, "trace");
  verify({});
  for (const change of [
    { count: moves.count - 1 }, { oldSlots: 0 }, { stride: 0 }, { after: before }, { before: before - 1 },
  ]) expect(() => verify(change)).toThrow();
  const compact = (heapBytes) => checkStorage({ moves, heapBytes }, "compact");
  compact(compactLimits.heapLimit);
  expect(() => compact(compactLimits.heapLimit + 1)).toThrow();
  expect(() => compact(moves.count * moves.stride - 1)).toThrow();
});

test("distinguish the entire last output block from the last MEMFS growth", () => {
  const output = 149_463_694;
  const scratch = 299_117_005;
  const verify = (outcome, change) => checkEdge({
    outcome, evidence: {
      acceptedBytes: output - 100, blockBytes: 100, scratchBytes: scratch - 100, ...change,
    },
  });
  verify("output-limit");
  verify("scratch-limit", { acceptedBytes: output, refusedGrowth: 100 });
  expect(() => verify("output-limit", { blockBytes: 101 })).toThrow();
  expect(() => verify("output-limit", { scratchBytes: scratch })).toThrow();
  expect(() => verify("scratch-limit", { refusedGrowth: 100 })).toThrow();
  expect(() => verify("scratch-limit", { acceptedBytes: output, refusedGrowth: 99 })).toThrow();
});

test("an unexpected long-job failure still attempts an exact-budget recovery", async () => {
  const jobs = [];
  await expect(checkBoundaries(async (fixture, expected, layers, limits) => {
    jobs.push({ fixture, expected, layers, limits });
    throw new Error(fixture);
  })).rejects.toThrow("pair");
  expect(jobs).toEqual([
    {
      fixture: "nine", expected: "output-limit", layers: undefined,
      limits: { outputLimit: 149_463_693, scratchLimit: 299_117_005, wallLimit: 12_591, reuse: true },
    },
    {
      fixture: "pair", expected: "returned", layers: 5,
      limits: { outputLimit: 327_329, scratchLimit: 712_667, wallLimit: 18, reuse: true },
    },
  ]);
});
