import assert from "node:assert/strict";
import control from "./scan-control.json" with { type: "json" };
import { compareScan, requireOrdered } from "./compare-scan.mjs";

export function compareCandidate(run, pins, name, reference, solid) {
  const pin = pins.get("/singleton.wasm");
  assert.ok(pin, "missing singleton digest");
  assert.notEqual(pin, pins.get("/scan.wasm"), "candidate cannot be the scan control");
  const submit = (input, digest) => run(input, digest, true);
  return compareScan(submit, pin, name, reference, solid);
}

// The historical summaries are for the *old* module only. The candidate
// must match the newly observed native paths, not the diagnostic intervention.
export function requireComparison(reports, candidates) {
  assert.deepEqual(reports, control, "original scan no longer reproduces the four-surface control");
  const identity = ({ name, layer }) => [name, layer];
  assert.deepEqual(candidates.map(identity), control.map(identity), "missing or swapped candidate surface");
  requireOrdered(candidates);
}
