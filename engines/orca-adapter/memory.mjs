import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = key => readFileSync(`/sys/fs/cgroup/memory.${key}`, "utf8");

function refusedFirstPass({ scratchBytes, firstPassBytes, postBytes, refusedGrowth }, limit) {
  return [scratchBytes, firstPassBytes, refusedGrowth, limit].every(Number.isSafeInteger)
    && postBytes === 0 && firstPassBytes > 0 && firstPassBytes <= scratchBytes
    && scratchBytes <= limit && refusedGrowth > limit - scratchBytes;
}

// Emit counters before the watchdog assertion: a faster worker can reach
// export before the timer. Never print the worker's settings or file data.
export function nineAttempt(row) {
  const lastProgress = row.events.findLast(event => event.op === "progress")?.percent;
  const metrics = row.evidence ?? {};
  const { scratchBytes, firstPassBytes, postBytes, refusedGrowth, capacity } = metrics;
  const scratchLimit = row.budget.scratchBytes;
  const firstPassScratchRefused = row.failure === "limit" && lastProgress >= 85 && lastProgress < 100
    && refusedFirstPass(metrics, scratchLimit);
  return {
    failure: row.failure, elapsedMs: row.elapsedMs, lastProgress, capacity, firstPassScratchRefused,
    scratchBytes, scratchLimit, firstPassBytes, postBytes, refusedGrowth,
    outputLimit: row.budget.outputBytes, timeoutMs: row.budget.timeoutMs,
  };
}

// Keep the standard byte limits, but isolate scratch from the 60 s timer.
// This separate observation cannot satisfy the watchdog.
export function checkScratchProbe(row, first) {
  const attempt = nineAttempt(row);
  assert.equal(row.loaded, true);
  assert.equal(row.result, undefined);
  assert.equal(row.gcode, undefined);
  assert.deepEqual(row.budget, { outputBytes: 512 * 1024, scratchBytes: 8 * 1024 ** 2, timeoutMs: 900_000 });
  assert.equal(attempt.firstPassScratchRefused, true);
  assert.ok(attempt.firstPassBytes < first.evidence.firstPassBytes);
  assert.ok(first.evidence.sections);
  assert.deepEqual(row.evidence.sections, first.evidence.sections);
  return attempt;
}

// memory.peak is cumulative, even across disposable workers. Keep a separate
// sampled high-water mark and its nearby breakdown for each observed phase.
export function snapshot(source = read) {
  const current = Number(source("current"));
  const peak = Number(source("peak"));
  const fields = Object.fromEntries(source("stat").trim().split("\n").map(line => line.split(" ")));
  const stat = { anon: Number(fields.anon), file: Number(fields.file), shmem: Number(fields.shmem) };
  assert.ok(current > 0 && peak > 0);
  for (const n of [current, peak, ...Object.values(stat)]) assert.ok(Number.isSafeInteger(n) && n >= 0);
  return { current, peak, ...stat };
}

export function timeline(sample = snapshot) {
  const phases = {};
  const start = performance.now();
  let phase;
  function record() {
    const point = sample();
    if (point.current > phase.high.current) phase.high = point;
    phase.endMs = performance.now() - start;
    phase.endCurrent = point.current;
    phase.endPeak = point.peak;
  }
  function enter(name) {
    if (phase) record();
    assert.ok(!Object.hasOwn(phases, name));
    phase = { high: sample() };
    phases[name] = phase;
  }
  enter("startup");
  return { phases, enter, record };
}

export async function profile(page, run, sample = snapshot) {
  const trace = timeline(sample);
  const marker = message => {
    const match = /^orca-memory:(process|export|transfer|download)$/.exec(message.text());
    if (message.type() === "debug" && match) trace.enter(match[1]);
  };
  page.on("console", marker);
  const timer = setInterval(trace.record, 50);
  try {
    const row = await run(trace.enter);
    trace.record();
    assert.deepEqual(Object.keys(trace.phases), ["startup", "process", "export", "transfer", "download", "inspect"]);
    return { ...row, memory: trace.phases };
  } finally {
    clearInterval(timer);
    page.off("console", marker);
  }
}
