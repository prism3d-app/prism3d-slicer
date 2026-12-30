import { expect, test } from "bun:test";
import control from "./scan-control.json" with { type: "json" };
import { compareCandidate, requireComparison } from "./compare-singleton.mjs";
import { requireOrdered, scanReport } from "./compare-scan.mjs";

// Synthetic streams exercise the host gate, not the sampler or Print.
const path = { role: 7, width: 0.5, height: 0.25, mm3PerMm: 0.11, points: [[1, 1], [2, 2]] };
const bottom = [1, 7, 0.5, 0.25, 0.11, 2, 1, 1, 2, 2];
const vertices = [[0, 0], [3, 0], [3, 3], [0, 3]];
const surfaces = [
  { layer: 0, vertices, paths: [path], gapEntities: 0 },
  { layer: 14, vertices, paths: [{ ...path, role: 6 }], gapEntities: 0 },
];
const solid = {
  bottom_surface_pattern: "monotonic", top_surface_pattern: "monotonicline",
  bottom_surface_density: "100%", top_surface_density: "100%", solid_infill_direction: "45",
  solid_infill_rotate_template: "", top_surface_line_width: "0.42", enable_arc_fitting: "0",
};
const pins = new Map([["/scan.wasm", "control"], ["/singleton.wasm", "candidate"]]);

test("candidate gate needs four ordered native matches and the distinct historical failures", () => {
  const matches = ["original", "moved"].flatMap(name => surfaces.map(surface =>
    scanReport(bottom.with(1, surface.paths[0].role), surface, name)));
  expect(() => requireOrdered(control)).toThrow(/original layer 0, moved layer 0/);
  requireComparison(control, matches);
  for (const index of matches.keys()) {
    const changed = structuredClone(control);
    changed[index].ordered = !changed[index].ordered;
    expect(() => requireComparison(changed, matches)).toThrow();
    const failed = matches.with(index, { ...matches[index], ordered: false });
    expect(() => requireComparison(control, failed)).toThrow(/ordered solid infill mismatch/);
  }
  const differentFailure = structuredClone(control);
  differentFailure[2].firstDifference.browser[0]++;
  expect(() => requireComparison(differentFailure, matches)).toThrow();
  expect(() => requireComparison(control, matches.slice(1))).toThrow();
  expect(() => requireComparison(control, matches.toReversed())).toThrow();
  expect(() => requireComparison(control, control)).toThrow();
});

test("candidate shares only surface inputs, rechecks refusals and never retries with the control", async () => {
  const shift = [38000000, 31000000];
  const reference = { shift, surfaces };
  const calls = [];
  const submit = async (input, digest, singleton) => {
    calls.push({ input, digest, singleton });
    if (digest !== "candidate") return "digest";
    if (input.layer === 1 || input.scan[0][1] !== 0) throw Error("scan refused");
    return { words: bottom.with(1, input.layer === 0 ? 7 : 6), diagnostic: "" };
  };
  const compare = (run, locks) => compareCandidate(run, locks, "original", reference, solid);
  const alias = new Map(pins).set("/singleton.wasm", "control");
  expect(() => compare(submit, alias)).toThrow();
  expect(() => compare(submit, new Map())).toThrow();
  expect(calls).toEqual([]);
  const reports = await compare(submit, pins);
  requireOrdered(reports);
  expect(calls).toHaveLength(5);
  expect(calls.every(call => call.singleton)).toBe(true);
  expect(calls.slice(3)).toEqual([0, 14].map(layer => ({
    input: { scan: vertices, layer, shift }, digest: "candidate", singleton: true,
  })));
  const fail = async (...args) => {
    if (args[0].layer === 14) throw Error("candidate failed");
    return submit(...args);
  };
  await expect(compare(fail, pins)).rejects.toThrow(/candidate failed/);
});
