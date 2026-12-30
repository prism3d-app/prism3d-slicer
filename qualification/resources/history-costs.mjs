import assert from "node:assert/strict";

// cpu.stat is cumulative for the entire container. Match by name: kernels
// can add counters, and throttled time is not a subset of CPU usage.
export function cpuDelta(before, after) {
  function counters(text) {
    const values = {};
    for (const [, name, value] of text.matchAll(/^(\w+)[ \t]+(\d+)$/gm)) values[name] = Number(value);
    return values;
  }
  const start = counters(before);
  const end = counters(after);
  function delta(name) {
    const a = start[name];
    const b = end[name];
    assert.ok(Number.isSafeInteger(a) && Number.isSafeInteger(b) && b >= a && a >= 0,
      `Missing or invalid cpu.stat counter: ${name}`);
    return b - a;
  }
  return {
    usageMs: delta("usage_usec") / 1000,
    throttledMs: delta("throttled_usec") / 1000,
    throttledPeriods: delta("nr_throttled"),
  };
}

// Only after the full plate and its recovery checks pass. Both checkpoint
// streams use worker time since ready; sliceMs starts *after* sending ready.
export function historyCosts({ memory, walls, sliceMs, elapsedMs, cpu }) {
  assert.ok(cpu, "Missing history CPU measurement");
  function milestone(percent) {
    const sample = memory.find(({ progress }) => progress === percent);
    assert.ok(sample && Number.isFinite(sample.ms), `Missing history milestone: ${percent}%`);
    return sample.ms;
  }
  const load = milestone(1);
  const generate = milestone(80);
  const lastLayer = milestone(97);
  const collect = milestone(98);
  const start = walls[1].ms; // done = 0, not the earlier 15% notification
  const { ms, arachneMs, skeletonMs, voronoiMs, pathsMs } = walls.at(-1);
  const exclusiveMs = {
    loadToLoop: start - load,
    voronoi: voronoiMs,
    otherSkeleton: skeletonMs - voronoiMs,
    paths: pathsMs,
    otherArachne: arachneMs - (skeletonMs + pathsMs),
    otherLoop: ms - start - arachneMs,
    loopToGenerate: generate - ms,
    generateToLastLayer: lastLayer - generate,
    lastLayerToCollect: collect - lastLayer,
    outsideMilestones: sliceMs - (collect - load),
  };
  for (const [name, duration] of Object.entries(exclusiveMs))
    assert.ok(Number.isFinite(duration) && duration >= 0, `Inconsistent history interval: ${name}`);
  return { elapsedMs, sliceMs, exclusiveMs, cpu };
}
