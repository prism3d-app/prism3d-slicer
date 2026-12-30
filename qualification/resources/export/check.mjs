import assert from "node:assert/strict";
import { checkCapacity, fullLimits, pairLimits, recover, reference } from "../full/check.mjs";
import { checkWalls } from "../phases/check.mjs";
import { checkDiagrams, control } from "../reuse/check.mjs";

export const compactLimits = { ...fullLimits, heapLimit: 2560 * 1024 ** 2 };
const plate = { outputLimit: 149_463_694, scratchLimit: 299_117_005, wallLimit: 12_591, reuse: true };

export function checkStorage({ moves, heapBytes }, target) {
  assert.equal(moves.stride, 96);
  assert.equal(moves.count, 15_003_316);
  if (target === "trace") {
    assert.equal(moves.oldSlots, 8_388_608);
    assert.equal(moves.newSlots, 16_777_216);
    assert.ok(moves.before > 0 && moves.after <= heapBytes);
    assert.equal(moves.after - moves.before, moves.newSlots * moves.stride);
  } else {
    assert.equal(target, "compact");
    assert.ok(heapBytes >= moves.count * moves.stride && heapBytes <= compactLimits.heapLimit);
  }
}

export function checkEdge({ outcome, evidence }) {
  const { acceptedBytes, blockBytes, scratchBytes, refusedGrowth } = evidence;
  if (outcome === "output-limit") {
    assert.equal(acceptedBytes + blockBytes, plate.outputLimit);
    assert.equal(scratchBytes + blockBytes, plate.scratchLimit);
  } else {
    assert.equal(outcome, "scratch-limit");
    assert.equal(acceptedBytes, plate.outputLimit);
    assert.equal(scratchBytes + refusedGrowth, plate.scratchLimit);
  }
}

function checkPlate(result, target) {
  checkCapacity(result);
  checkWalls(result, 9, 700);
  checkDiagrams(result, true);
  checkStorage(result, target);
  assert.equal(result.evidence.firstPassBytes, 149_437_282);
}

export async function exportJobs(job, target) {
  const native = await reference();
  assert.equal(native.bytes, plate.outputLimit);
  try {
    const result = await job("nine", "returned", 700, plate);
    checkPlate(result, target);
    assert.equal(result.digest, native.digest);
    assert.equal(result.outputBytes, native.bytes);
    assert.equal(result.evidence.scratchBytes, plate.scratchLimit);
  } finally {
    await recover(job, plate);
  }
  if (target === "compact") await checkBoundaries(job);
}

export async function checkBoundaries(job) {
  for (const [expected, change] of [
    ["output-limit", { outputLimit: plate.outputLimit - 1 }],
    ["scratch-limit", { scratchLimit: plate.scratchLimit - 1 }],
  ]) {
    try {
      const result = await job("nine", expected, undefined, { ...plate, ...change });
      checkPlate(result, "compact");
      checkEdge(result);
    } finally {
      checkCapacity(await control(job, "pair", pairLimits(true)));
    }
  }
}
