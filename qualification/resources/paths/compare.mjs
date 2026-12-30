import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Both containers already checked each export against the independent
// native oracle and completed their recovery suites. Compare the first
// successful full plate only, never the full-size one-byte refusals.
function readArm(file, target) {
  const events = readFileSync(file, "utf8").trim().split("\n").map((line) => JSON.parse(line));
  for (const record of events) {
    assert.equal(record.target, target);
    assert.equal(record.suite, "--paths");
    assert.equal(record.browser, "chromium");
  }
  assert.equal(events[0].event, "ready");
  assert.match(events[0].chromium, /^\d+\./);
  assert.equal(events.at(-1).event, "closed");
  const plates = events.filter(({ event, expected }) => event === "nine" && expected === "returned");
  assert.equal(plates.length, 1);
  const [plate] = plates;
  assert.equal(plate.outcome, "returned");
  assert.match(plate.digest, /^[0-9a-f]{64}$/);
  const costs = events.filter(({ event }) => event === "costs");
  assert.equal(costs.length, 1);
  const [{ exclusiveMs, elapsedMs, sliceMs, cpu }] = costs;
  assert.equal(sliceMs, plate.sliceMs);
  assert.equal(elapsedMs, plate.elapsedMs);
  assert.equal(exclusiveMs.paths, plate.walls.at(-1).pathsMs);
  assert.equal(cpu.usageMs, plate.cpu.usageMs);
  return {
    digest: plate.digest, chromium: events[0].chromium,
    ms: { paths: exclusiveMs.paths, slice: sliceMs, elapsed: elapsedMs, containerCpu: cpu.usageMs },
  };
}

const history = readArm(process.argv[2], "history");
const paths = readArm(process.argv[3], "paths");
assert.equal(paths.digest, history.digest);
assert.equal(paths.chromium, history.chromium);
const changePercent = {};
for (const [name, baseline] of Object.entries(history.ms)) {
  const candidate = paths.ms[name];
  assert.ok(Number.isFinite(baseline) && baseline > 0);
  assert.ok(Number.isFinite(candidate) && candidate > 0);
  changePercent[name] = 100 * (candidate - baseline) / baseline;
}
console.log(JSON.stringify({
  event: "paths-comparison", chromium: history.chromium, digest: history.digest,
  historyMs: history.ms, pathsMs: paths.ms, changePercent,
}));
