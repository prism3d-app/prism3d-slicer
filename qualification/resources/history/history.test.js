import { expect, test } from "bun:test";
import { checkEdge, checkStorage, exportLimits } from "../export/check.mjs";
import { checkProbe } from "../probe/check.mjs";

test("the same timed vertices must fit the worker's own linked maximum", () => {
  const verify = (target, stride, heapMax) => {
    const moves = { count: 15_003_316, stride, heapMax, timingCrc: 668_586_106 };
    const check = (change, heapBytes = heapMax) =>
      checkStorage({ moves: { ...moves, ...change }, heapBytes }, target);
    check({});
    for (const change of [
      { count: moves.count - 1 }, { stride: stride === 72 ? 96 : 72 },
      { heapMax: 2 * 1024 ** 3 }, { timingCrc: undefined }, { timingCrc: moves.timingCrc + 1 },
    ]) expect(() => check(change)).toThrow();
    expect(() => check({}, heapMax + 1)).toThrow();
    expect(() => check({}, moves.count * stride - 1)).toThrow();
  };
  verify("history-control", 96, 2560 * 1024 ** 2);
  verify("history", 72, 2047 * 1024 ** 2);
  verify("paths", 72, 2047 * 1024 ** 2);
  expect(() => exportLimits("other")).toThrow();
});

test("history requires the full last block to be refused at the intended write boundary", () => {
  const outputLimit = 149_463_694;
  const scratchLimit = 299_117_005;
  for (const outcome of ["output-limit", "scratch-limit"]) {
    const output = outcome === "output-limit";
    const verify = (blockBytes, changes = {}) => {
      const acceptedBytes = outputLimit - (output ? blockBytes : 0);
      const scratchBytes = scratchLimit - blockBytes;
      const evidence = {
        acceptedBytes, scratchBytes, blockBytes, refusedGrowth: output ? 0 : blockBytes,
        firstPassBytes: 149_437_282, postBytes: outputLimit - blockBytes,
        pressureBytes: 0, remainingJobs: 0, openFiles: 0, refusedCall: 0,
      };
      const result = {
        outcome, progress: 97, sliceMs: 90_000, retained: true, outputBytes: 0,
        initialHeapBytes: 256 * 1024 ** 2, heapBytes: 2_000_000_000,
        evidence: { ...evidence, ...changes },
      };
      checkProbe(result, outcome, undefined, {
        wallLimit: 12_591,
        outputLimit: outputLimit - (output ? 1 : 0),
        scratchLimit: scratchLimit - (output ? 0 : 1),
      }, exportLimits("history"));
      checkEdge(result, "history");
      checkEdge(result, "paths");
    };
    verify(11_155);
    expect(() => verify(11_154)).toThrow();
    expect(() => verify(11_155, { remainingJobs: 1 })).toThrow();
    expect(() => verify(11_155, { openFiles: 1 })).toThrow();
  }
});
