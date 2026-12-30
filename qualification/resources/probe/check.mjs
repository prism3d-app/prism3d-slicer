import assert from "node:assert/strict";
import { check } from "../check.mjs";

export async function probeJobs(job) {
  // Test thresholds only. Derive the exact edges from this run, not a
  // product policy or a byte count from a different build.
  const control = { outputLimit: 512 * 1024, scratchLimit: 1024 * 1024 };
  const box = (expected, limits) => job("box", expected, 15, limits);
  const { outputBytes, evidence } = await box("returned", control);
  const exact = { outputLimit: outputBytes, scratchLimit: evidence.scratchBytes };
  const beforePost = evidence.scratchBytes - evidence.postBytes;
  for (const [expected, change] of [
    ["output-limit", { outputLimit: outputBytes - 1 }],
    ["scratch-limit", { scratchLimit: beforePost - 1 }],
    ["scratch-limit", { scratchLimit: evidence.scratchBytes - 1 }],
    ["access-denied", { fault: "revoke" }],
    ["allocation-failed", { fault: "pressure" }],
  ]) {
    const refusal = await box(expected, { ...exact, ...change });
    if (expected === "scratch-limit") {
      assert.equal(refusal.evidence.postBytes === 0, change.scratchLimit < beforePost);
      assert.equal(refusal.evidence.scratchBytes + refusal.evidence.refusedGrowth, change.scratchLimit + 1);
    } else {
      assert.equal(refusal.evidence.acceptedBytes + refusal.evidence.blockBytes, outputBytes);
    }
    const retry = await box("returned", exact);
    assert.equal(retry.outputBytes, outputBytes);
    assert.equal(retry.evidence.scratchBytes, evidence.scratchBytes);
  }
  await job("short", "returned", 5, control);
}

function checkMemory(result, heapLimit = 512 * 1024 * 1024) {
  assert.ok(result.heapBytes >= result.initialHeapBytes);
  assert.ok(result.heapBytes <= heapLimit);
  if (result.outcome === "allocation-failed") {
    assert.equal(result.evidence.pressureBytes, result.initialHeapBytes);
    assert.ok(result.heapBytes > result.initialHeapBytes);
  } else {
    assert.equal(result.evidence.pressureBytes, 0);
  }
}

function checkFiles(stats, expected, limits) {
  assert.equal(stats.remainingJobs, 0);
  assert.equal(stats.openFiles, 0);
  assert.ok(stats.scratchBytes <= limits.scratchLimit);
  if (expected === "wall-limit") {
    assert.equal(stats.refusedCall, limits.wallLimit + 1);
    assert.ok(stats.scratchBytes > 0);
    for (const key of ["firstPassBytes", "postBytes", "acceptedBytes", "blockBytes", "refusedGrowth"])
      assert.equal(stats[key], 0);
    return;
  }
  if (limits.wallLimit !== undefined) assert.equal(stats.refusedCall, 0);
  assert.ok(stats.firstPassBytes > 0);
  assert.ok(stats.scratchBytes > stats.firstPassBytes + stats.postBytes);
  assert.ok(stats.acceptedBytes <= limits.outputLimit);
  if (expected === "scratch-limit") {
    assert.ok(stats.scratchBytes + stats.refusedGrowth > limits.scratchLimit);
    if (!stats.postBytes) assert.equal(stats.acceptedBytes, 0);
    else assert.equal(stats.postBytes + stats.refusedGrowth, stats.acceptedBytes);
    return;
  }
  assert.equal(stats.refusedGrowth, 0);
  assert.ok(stats.acceptedBytes > 0);
  assert.equal(stats.postBytes, stats.acceptedBytes);
  if (expected === "output-limit") {
    assert.ok(stats.acceptedBytes + stats.blockBytes > limits.outputLimit);
  }
}

export function checkProbe(result, expected, layers, limits, ceilings) {
  if (expected === "deadline" || expected === "cancelled") {
    assert.equal(result.evidence, undefined);
    return check(result, expected, layers);
  }
  assert.equal(result.outcome, expected);
  assert.equal(result.retained, true);
  assert.ok(result.progress > 0 && result.sliceMs > 0);
  checkMemory(result, ceilings?.heapLimit);
  checkFiles(result.evidence, expected, limits);
  if (expected === "returned") {
    check(result, expected, layers, ceilings?.outputLimit);
    assert.equal(result.outputBytes, result.evidence.acceptedBytes);
  } else {
    assert.equal(result.outputBytes, 0);
  }
}
