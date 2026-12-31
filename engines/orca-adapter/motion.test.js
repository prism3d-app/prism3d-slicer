import { expect, test } from "bun:test";
import { compareMotion, copyDownload } from "./motion.mjs";

const file = (...layers) => Buffer.from(["; private header", ...layers].join("\n;LAYER_CHANGE\n") + "\n");
const start = "G1 X57.643 Y77.523 E.0063";
const arm = `${start}\nG1 X56.827 Y77.373 E.02755\nG1 X56.533 Y77.302 E.01003`;
const amd = `${start}\nG1 X56.533 Y77.302 E.03757`;

test("the offline transfer copies exactly one bounded buffer including its last partial chunk", async () => {
  const output = Uint8Array.from({ length: 1024 ** 2 + 11 }, (_, i) => i % 251);
  const handle = { evaluate: (read, args) => read({ output }, args) };
  expect((await copyDownload(handle)).equals(output)).toBe(true);
  await expect(copyDownload({ evaluate: () => 160 * 1024 ** 2 + 1 })).rejects.toThrow("invalid");
  await expect(copyDownload({ evaluate: (_, args) => args ? "QQ==" : 3 })).rejects.toThrow("incomplete");
});

test("identical winding paths have exactly zero separation despite floating point lengths", () => {
  const data = file(("G1 X131.237 Y101.583 E.12345\nG1 X101.333 Y56.048 E.02342\n").repeat(3800));
  expect(compareMotion(data, data)).toMatchObject({ maxDistanceMm: 0, maxDistanceLayer: null });
});

test("measure the #199 split at equal path progress, without comparing shifted ordinals", () => {
  const result = compareMotion(file(arm), file(amd));
  expect(result).toMatchObject({
    layers: 1, controlPoints: 3, nativePoints: 2, unequalCounts: 1,
    maxDistanceLayer: 1, maxLayerEChange: 0.00001,
  });
  expect(result.maxDistanceMm).toBeCloseTo(0.012225, 5);
  expect(result.maxLengthChangeMm).toBeCloseTo(0.00033723, 7);
  expect(compareMotion(file(amd), file(arm)).maxDistanceMm).toBe(result.maxDistanceMm);
});

test("compare both sets of corners, including duplicate endpoints and stationary layers", () => {
  const first = "G1 X0 Y0\nG1 X2 Y0";
  const second = "G1 X0 Y0\nG1 X1 Y1\nG1 X1 Y1\nG1 X2 Y0";
  const a = file(start, first, start);
  const b = file(start, second, `${start}\n${start}`);
  expect(compareMotion(a, b)).toMatchObject({ layers: 3, maxDistanceLayer: 2, maxDistanceMm: 1 });
  expect(compareMotion(b, a).maxDistanceMm).toBe(1);
  expect(compareMotion(a, a).maxDistanceMm).toBe(0);
  expect(compareMotion(file(start), file(first)).maxDistanceMm).toBeCloseTo(Math.hypot(57.643, 77.523));
});

test("separate progress placement, feed, signed E totals and other command changes", () => {
  const left = file(`M73 P1\nG1 F9741.909\n${start}\nG1 E-.03794\nG1 E-.14859\nT0`);
  const right = file(`G1 F9741.91\nM73 P1\n${start}\nG1 E-.03793\nG1 E-.1486\nT1`);
  const result = compareMotion(left, right);
  expect(result).toMatchObject({
    maxDistanceMm: 0, maxLayerEChange: 0, maxFeedChange: 0.001,
    otherCommandLayers: 1, progressPayloadLayers: 0, unequalFeedCounts: 0,
  });
  expect(JSON.stringify(result)).not.toContain("private");
  expect(compareMotion(left, file(start))).toMatchObject({ unequalFeedCounts: 1, progressPayloadLayers: 1 });
});

test("one-axis travel and wipes retain the other coordinate through E resets and layer changes", () => {
  const partial = file("G1 X10 Y30\nG1 X12 E.1\nG92 E0\nG1 Z.4", "G1 Y31\nG1 F100\nG1 X8 E-.5");
  const full = file("G1 X10 Y30\nG1 X12 Y30 E.1\nG92 E0\nG1 Z.4", "G1 X12 Y31\nG1 F100\nG1 X8 Y31 E-.5");
  expect(compareMotion(full, partial)).toMatchObject({
    maxDistanceMm: 0, maxLengthChangeMm: 0, controlPoints: 4, nativePoints: 4, maxLayerEChange: 0,
  });
  const shifted = file("G1 X10 Y30\nG1 X12 E.1", "G1 Y32\nG1 X8 E-.5");
  expect(compareMotion(partial, shifted)).toMatchObject({ maxDistanceMm: 1, maxDistanceLayer: 2 });
});

test("U1 startup seeds position but not layer lengths, feed or extrusion", () => {
  const primed = Buffer.from("G28 X Y\nG90\nG0 X5 Y17 Z.2 F100\nG1 X7 E.4\nG90\n;LAYER_CHANGE\nG1 Y16\nG1 X2\n");
  expect(compareMotion(primed, file("G1 X7 Y16\nG1 X2 Y16"))).toMatchObject({
    maxDistanceMm: 0, maxLengthChangeMm: 0, maxLayerEChange: 0, unequalFeedCounts: 0, controlPoints: 2,
  });
});

test("relative XY starts from the previous position and G90 restores absolute positioning", () => {
  const partial = file("G1 X.1 Y10\nG91\nG1 X.2", "G1 X-.1 Y-2 Z1\nG90\nG1 Y1");
  const full = file("G1 X.1 Y10\nG1 X.3 Y10", "G1 X.2 Y8 Z1\nG1 X.2 Y1");
  expect(compareMotion(partial, full)).toMatchObject({ maxDistanceMm: 0, maxLengthChangeMm: 0 });
});

test("only the homed axes need a fresh absolute position", () => {
  const actual = file("G1 X2 Y8\nG28 Z\nG1 Y6\nG28 X\nG1 X3");
  const expected = file("G1 X2 Y8\nG1 X2 Y6\nG1 X3 Y6");
  expect(compareMotion(actual, expected).maxDistanceMm).toBe(0);
  expect(() => compareMotion(expected, file("G1 X2 Y8\nG28 X\nG1 Y6"))).toThrow(
    "motion layer 1, line 3: unknown XY coordinate",
  );
});

test("unknown coordinates cannot be borrowed from the other export or guessed after homing", () => {
  for (const bad of ["G1 X1", "G1 Y1", "G91\nG1 X1 Y2", `${start}\nG28\nG1 X1`, `${start}\nG92 X1\nG1 Y2`]) {
    expect(() => compareMotion(file(start), file(bad))).toThrow();
  }
});

test("reject incomplete paths and unsupported moves rather than underreporting displacement", () => {
  for (const bad of ["G1 X1 Ybad", "G2 X1 Y2", "G1 X1 X2 Y3", "G1 E1e2", "G1 E.000001"]) {
    expect(() => compareMotion(file(start), file(`${start}\n${bad}`))).toThrow();
  }
  for (const bad of [file(start, start), file("M73 P1"), Buffer.from("no layers")]) {
    expect(() => compareMotion(file(start), bad)).toThrow();
  }
});
