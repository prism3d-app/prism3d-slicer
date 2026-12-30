import { expect, test } from "bun:test";
import { checkScan, compareScan } from "./compare-scan.mjs";

// Synthetic comparator fixtures, not predictions of manufacturer paths.
const path = { role: 6, width: 0.43, height: 0.2, mm3PerMm: 0.08, points: [[1, 0], [2, 1]] };
const top = { layer: 14, paths: [path, { ...path, points: [[0, 0], [1, 1], [2, 2]] }] };
const words = [2, 6, 0.43, 0.2, 0.08, 2, 1, 0, 2, 1, 6, 0.43, 0.2, 0.08, 3, 0, 0, 1, 1, 2, 2];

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
  expect(observations[0]).toContain("1 native gap entities excluded");
  expect(calls).toEqual([0, 14].map(layer => ({ input: { scan: vertices, layer, shift }, pin: "pin" })));
});
