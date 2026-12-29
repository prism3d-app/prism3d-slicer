import assert from "node:assert/strict";

// Fixed ceilings, not limits inferred from the failed job. Only the pair
// supplies a successful control for exact-budget retries.
export async function scaleJobs(job) {
  const limits = { outputLimit: 512 * 1024, scratchLimit: 4 * 1024 * 1024 };
  const control = await job("pair", "returned", 5, limits);
  const exact = { outputLimit: control.outputBytes, scratchLimit: control.evidence.scratchBytes };
  for (const [fixture, expected, change] of [
    ["pair", "allocation-failed", { fault: "pressure" }],
    ["pair", "access-denied", { fault: "revoke" }],
    ["wide", "scratch-limit", { scratchLimit: 1024 * 1024 }],
    ["wide", "output-limit"],
    ["tall", "output-limit"],
    ["nine", "cancelled"],
    ["nine", "deadline"],
  ]) {
    const result = await job(fixture, expected, undefined, { ...limits, ...change });
    if (expected === "scratch-limit") assert.equal(result.evidence.postBytes, 0);
    if (change?.fault) {
      const { acceptedBytes, blockBytes } = result.evidence;
      assert.ok(blockBytes > 0 && acceptedBytes + blockBytes < exact.outputLimit);
    }
    const retry = await job("pair", "returned", 5, exact);
    assert.equal(retry.outputBytes, exact.outputLimit);
    assert.equal(retry.evidence.scratchBytes, exact.scratchLimit);
    assert.equal(retry.initialHeapBytes, control.initialHeapBytes);
  }
}
