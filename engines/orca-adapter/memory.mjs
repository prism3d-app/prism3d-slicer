import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = key => readFileSync(`/sys/fs/cgroup/memory.${key}`, "utf8");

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
