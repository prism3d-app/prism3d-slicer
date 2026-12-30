import { expect, test } from "bun:test";
import { scanReport, requireOrdered, compareScan } from "./compare-scan.mjs";

// Synthetic comparator fixtures, not predictions of manufacturer paths.
const path = { role: 6, width: 0.43, height: 0.2, mm3PerMm: 0.08, points: [[1, 0], [2, 1]] };
const top = { layer: 14, paths: [path, { ...path, points: [[0, 0], [1, 1], [2, 2]] }] };
const words = [2, 6, 0.43, 0.2, 0.08, 2, 1, 0, 2, 1, 6, 0.43, 0.2, 0.08, 3, 0, 0, 1, 1, 2, 2];
const checkScan = (stream, surface) => requireOrdered([scanReport(stream, surface, "original")]);

test("match every ordered point, path boundary and flow attribute of exterior infill", () => {
  for (const i of words.keys()) {
    const changed = words.slice();
    changed[i] += 1;
    expect(() => checkScan(changed, top)).toThrow();
  }
  for (const invalid of [[], [0], words.slice(0, -1), [...words, 0], [2, ...words.slice(10), ...words.slice(1, 10)]])
    expect(() => checkScan(invalid, top)).toThrow();
  expect(() => checkScan(words, { ...top, layer: 0 })).toThrow();
  expect(() => checkScan([0], { layer: 14, paths: [] })).toThrow();
  checkScan(words, top);
});

test("reject changed project or placement before passing only surface inputs to the worker", async () => {
  const settings = {
    bottom_surface_pattern: "monotonic", top_surface_pattern: "monotonicline",
    bottom_surface_density: "100%", top_surface_density: "100%", solid_infill_direction: "45",
    solid_infill_rotate_template: "", top_surface_line_width: "0.42", enable_arc_fitting: "0",
  };
  const shift = [68000000, 31000000];
  const vertices = [[0, 0], [2, 0], [2, 2], [0, 2]];
  const bottom = { layer: 0, paths: [{ ...path, role: 7 }], vertices, gapEntities: 1 };
  const record = { shift, surfaces: [bottom, { ...top, vertices, gapEntities: 0 }] };
  const calls = [];
  const run = async (input, pin) => {
    calls.push({ input, pin });
    return { words: input.layer === 0 ? [1, 7, ...words.slice(2, 10)] : words, diagnostic: "" };
  };
  const compare = (name, values) => compareScan(run, "pin", name, record, values);
  await expect(compare("original", settings)).rejects.toThrow();
  await expect(compare("moved", { ...settings, top_surface_pattern: "grid" })).rejects.toThrow();
  expect(calls).toEqual([]);
  const observations = await compare("moved", settings);
  expect(observations[0].gapEntities).toBe(1);
  requireOrdered(observations);
  expect(calls).toEqual([0, 14].map(layer => ({ input: { scan: vertices, layer, shift }, pin: "pin" })));

  // A valid but different bottom must not hide the top or become a pass.
  const mismatch = async (...args) => {
    const result = await run(...args);
    if (args[0].layer === 0) result.words[6] += 1;
    return result;
  };
  const both = await compareScan(mismatch, "pin", "moved", record, settings);
  expect(both.map(report => report.ordered)).toEqual([false, true]);
  expect(() => requireOrdered([...observations, ...both])).toThrow(/moved layer 0/);
});

test("distinguish swapped endpoints, reversed spans, translation and changed geometry", () => {
  const report = points => scanReport([1, 6, 0.43, 0.2, 0.08, points.length, ...points.flat()],
    { layer: 14, paths: [top.paths[1]] }, "original");
  const reverse = report([[2, 2], [1, 1], [0, 0]]);
  expect(reverse.paths.counts).toEqual({ reversed: 1 });
  expect(reverse.swappedPathEnds).toBe(1);
  expect(reverse.sharedUndirectedSpans).toBe(2);
  const swap = report([[2, 2], [1, 0], [0, 0]]);
  expect(swap.swappedPathEnds).toBe(1);
  expect(swap.paths.counts).toEqual({ different: 1 });
  expect(swap.sharedUndirectedSpans).toBe(0);
  const offset = report([[7, -1], [8, 0], [9, 1]]);
  expect(offset.paths.counts).toEqual({ translated: 1 });
  expect(offset.firstDifference.deltaNm).toEqual([7, -1]);
  const translatedReverse = report([[9, 1], [8, 0], [7, -1]]);
  expect(translatedReverse.paths.first.kind).toBe("translatedReverse");
  expect(translatedReverse.paths.first.offsetNm).toEqual([7, -1]);
  const changed = report([[0, 0], [1, 1], [2, 3]]);
  expect(changed.spans.counts).toEqual({ ordered: 1, different: 1 });
  expect(changed.firstDifference.vertex).toBe(2);
  const repeated = report([[0, 0], [1, 1], [0, 0]]);
  expect(repeated.sharedUndirectedSpans).toBe(1);
  const reordered = scanReport([2, ...words.slice(10), ...words.slice(1, 10)], top, "original");
  expect(reordered.sharedUndirectedSpans).toBe(3);
  for (const difference of [reverse, swap, offset, translatedReverse, changed, repeated, reordered])
    expect(() => requireOrdered([difference])).toThrow();
});

test("name the first missing path or attribute even when all shared spans match", () => {
  const fewer = scanReport([1, ...words.slice(1, 10)], top, "original");
  expect(fewer.firstDifference).toEqual({ path: 1, missing: "browser" });
  const extra = scanReport(words, { layer: 14, paths: [path] }, "moved");
  expect(extra.firstDifference).toEqual({ path: 1, missing: "native" });
  const flow = words.slice();
  flow[13] = 0.081;
  const report = scanReport(flow, top, "original");
  expect(report.sharedUndirectedSpans).toBe(3);
  expect(report.attributesMatch).toBe(false);
  expect(report.firstDifference.browser.mm3PerMm).toBe(0.081);
  expect(() => requireOrdered([report])).toThrow();
});

test("direction and path breaks remain material even when undirected geometry agrees", () => {
  const reversed = scanReport([1, 6, 0.43, 0.2, 0.08, 2, 2, 1, 1, 0],
    { layer: 14, paths: [path] }, "moved");
  expect(reversed.spans.counts).toEqual({ reversed: 1 });
  const split = scanReport([2, 6, 0.43, 0.2, 0.08, 2, 0, 0, 1, 1,
    6, 0.43, 0.2, 0.08, 2, 1, 1, 2, 2], { layer: 14, paths: [top.paths[1]] }, "original");
  expect(split.spans.counts).toEqual({ ordered: 2 });
  expect(split.sharedUndirectedSpans).toBe(2);
  expect(() => requireOrdered([reversed, split])).toThrow(/moved layer 14, original layer 14/);
});
