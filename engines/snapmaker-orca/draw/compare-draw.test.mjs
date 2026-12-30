import { expect, test } from "bun:test";
import { inspectDraw } from "./compare-draw.mjs";
import { requireOrdered, scanReport } from "../scan/compare-scan.mjs";

// Synthetic observations for the report and refusal controls, not a
// generator or predictions of native path coordinates.
const input = { scan: [[0, 0], [1, 0], [0, 1]], layer: 0, shift: [68000000, 31000000] };
const path = { role: 7, width: 0.5, height: 0.25, mm3PerMm: 0.11, points: [[1, 1], [2, 2]] };
const surface = { layer: 0, paths: [path], gapEntities: 0 };
const locked = [1, 7, 0.5, 0.25, 0.11, 2, 2, 2, 1, 1];
const matching = [1, 7, 0.5, 0.25, 0.11, 2, 1, 1, 2, 2];
const browser = [1, 0, 0, 0xffffffff, 0xffffffff, 0, 1, 1, 0, 1, 0, 0, 1, 0, 1];
const native = browser.with(2, 1).with(7, 0).with(14, 0);
const advanced = native.with(2, 0).with(13, 1);

function inspect({ rows = native, trace = browser, trial = advanced, baseline = locked, changed = matching } = {}) {
  const run = async (job, pin) => {
    expect(pin).toBe("pin");
    expect(job).toEqual({ ...input, advance: expect.any(Boolean) });
    return { diagnostic: "", words: job.advance ? changed : baseline, trace: job.advance ? trial : trace };
  };
  return inspectDraw("pin", { 0: rows }, scanReport)(run, "moved", input, surface, locked);
}

test("a successful intervention cannot replace the rejected locked paths", async () => {
  const report = scanReport(locked, surface, "moved");
  report.draw = await inspect();
  expect(report.draw.browser.preview).toEqual(["18446744073709551615", "1"]);
  expect(report.draw.interventionOrdered).toBe(true);
  expect(report.draw.interventionDifference).toBeNull();
  expect(() => requireOrdered([report])).toThrow(/moved layer 0/);
  const different = await inspect({ changed: locked });
  expect(different.interventionOrdered).toBe(false);
  expect(different.interventionDifference.vertex).toBe(0);
});

test("reject non-singletons, unaccounted draws, tracing drift and inconsistent interventions", async () => {
  for (const options of [
    { rows: native.slice(1) }, { rows: native.with(0, 2) }, { rows: native.with(9, 2) },
    { rows: native.with(4, -1) }, { rows: native.with(6, 2) }, { rows: native.with(7, 1) },
    { rows: native.with(12, 2) }, { trace: browser.with(14, 0) },
    { trace: browser.with(2, -1) }, { trace: browser.with(13, 1) }, { trace: native },
    { trial: advanced.with(13, 0) }, { trial: advanced.with(10, 1) },
    { baseline: matching },
  ]) await expect(inspect(options)).rejects.toThrow();
});

test("different first directions can converge on a cheaper selected orientation", async () => {
  const rows = native.with(10, 0.125).with(12, 2).with(14, 1);
  const trial = advanced.with(10, 0.125).with(12, 2).with(13, 2).with(14, 1);
  const report = await inspect({ rows, trace: browser.with(10, 0.125), trial, baseline: locked, changed: locked });
  expect(report.browser.first).not.toBe(report.native.first);
  expect(report.browser.selected).toBe(report.native.selected);
  expect(report.intervention.advanced).toBe(2);
});
