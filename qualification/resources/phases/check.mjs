import assert from "node:assert/strict";

const timers = ["arachneMs", "skeletonMs", "voronoiMs", "pathsMs"];

function checkSample(sample, previous, shells, layers) {
  const { done, ms, arachneMs, skeletonMs, voronoiMs, pathsMs } = sample;
  assert.equal(sample.layers, layers);
  assert.equal(sample.progress, 15);
  assert.ok(Number.isFinite(ms) && ms >= (previous?.ms ?? 0));
  // Single inset on every island, plus a multi-inset pass except at the top.
  assert.equal(sample.single, shells * Math.max(0, done));
  assert.equal(sample.multiple, shells * Math.max(0, Math.min(done, layers - 1)));
  for (const key of timers) {
    assert.ok(Number.isFinite(sample[key]) && sample[key] >= (previous?.[key] ?? 0));
    if (done <= 0) assert.equal(sample[key], 0);
  }
  assert.ok(voronoiMs <= skeletonMs && skeletonMs + pathsMs <= arachneMs);
}

export function checkWalls({ walls, outcome, elapsedMs, progress }, shells, layers) {
  const last = walls.at(-1);
  const steps = [-1, 0, 1];
  for (let n = 25; n < layers; n += 25) steps.push(n);
  steps.push(layers);
  const partial = outcome === "deadline" || outcome === "wall-limit";
  if (partial) {
    assert.equal(progress, 15);
    assert.ok(last.done >= 1 && last.done < layers);
  } else {
    assert.equal(last.done, layers);
  }
  assert.deepEqual(walls.map(({ done }) => done), steps.slice(0, walls.length));
  walls.forEach((sample, i) => checkSample(sample, walls[i - 1], shells, layers));
  assert.ok(last.ms <= elapsedMs && last.arachneMs <= last.ms - walls[1].ms);
  for (const key of timers) assert.ok(last[key] > 0);
}

export async function phaseJobs(job) {
  const limits = { outputLimit: 512 * 1024, scratchLimit: 4 * 1024 * 1024 };
  const pair = await job("pair", "returned", 5, limits);
  checkWalls(pair, 2, 5);
  const exact = { outputLimit: pair.outputBytes, scratchLimit: pair.evidence.scratchBytes, wallLimit: 18 };
  checkWalls(await job("short", "returned", 5, limits), 1, 5);
  for (const [fixture, expected, shells, layers, budget = limits] of [
    ["pair", "wall-limit", 2, 5, { ...exact, wallLimit: 17 }],
    ["wide", "output-limit", 9, 5],
    ["one5", "output-limit", 1, 25],
    ["nine5", "scratch-limit", 9, 25],
    ["nine", "wall-limit", 9, 700, { ...limits, wallLimit: 450 }],
    ["nine", "deadline", 9, 700],
  ]) {
    const result = await job(fixture, expected, undefined, budget);
    checkWalls(result, shells, layers);
    if (expected === "wall-limit" && fixture === "nine") assert.equal(result.walls.at(-1).done, 25);
    if (expected === "deadline") assert.ok(result.walls.at(-1).done > 25);
    const retry = await job("pair", "returned", 5, exact);
    checkWalls(retry, 2, 5);
    assert.equal(retry.outputBytes, exact.outputLimit);
    assert.equal(retry.evidence.scratchBytes, exact.scratchLimit);
    assert.equal(retry.initialHeapBytes, pair.initialHeapBytes);
  }
}
