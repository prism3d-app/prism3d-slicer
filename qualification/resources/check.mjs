import assert from "node:assert/strict";

export const deadlineMs = 60_000;
export const cancelAt = 4;

function checkInterruption(result) {
  assert.ok(result.progress < 100, "Expected an interruption while still slicing");
  assert.equal(result.outputBytes, 0);
  assert.equal(result.heapBytes, undefined);
  assert.equal(result.sliceMs, undefined);
  if (result.outcome === "deadline") {
    assert.ok(result.elapsedMs >= deadlineMs);
    assert.ok(result.closedMs >= deadlineMs, "Worker disappeared before the deadline");
  } else {
    assert.equal(result.outcome, "cancelled");
    assert.ok(result.progress >= cancelAt);
  }
}

export function check(result, expected, layers, ceiling = 512 * 1024) {
  assert.equal(result.outcome, expected);
  assert.equal(result.retained, true);
  assert.ok(result.initialHeapBytes > 0 && result.startupMs > 0 && result.loadMs > 0);
  assert.ok(Number.isInteger(result.progress) && result.progress > 0, "No progress inside _slice");
  if (expected !== "returned") return checkInterruption(result);
  assert.ok(result.outputBytes > 0 && result.outputBytes <= ceiling);
  assert.ok(result.heapBytes >= result.initialHeapBytes && result.sliceMs > 0);
  assert.equal(result.layers, layers);
  assert.equal(result.printEnd, true);
}
