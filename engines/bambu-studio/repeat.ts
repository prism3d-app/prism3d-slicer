// Fixed-size release experiment. Each sample is a new offline container.
import assert from "node:assert/strict";
import { reviewed, type Heater, type Route } from "./reviewed";

type Launch = { status: number | null; stdout: Buffer; stderr: Buffer };
type Trace = { tower?: Route[]; temperatures?: Heater[]; otherSha256?: string };
type Observation = { settings: string; commands: string; rejected: boolean; trace: Trace };

// Read only the evidence.py records, never an archive on a failed launch.
// Unknown failures (including timeouts) are not command observations.
function observe(result: Launch, inspect: (reply: Buffer) => string): Observation {
  const log = result.stderr.toString();
  const exports = [...log.matchAll(/^H3C pair release settings SHA-256 ([a-f0-9]{64})$/gm)];
  assert.equal(exports.length, 1, "Expected one pair settings export");
  const settings = exports[0]![1]!;
  const records = log.split("\n").filter(line => /^(blocked|rejected) H3C pair /.test(line));
  assert.equal(records.length, 1, "Expected one pair observation");
  const line = records[0]!;
  assert.ok(line.length <= 4096, "Oversized pair observation");
  if (result.status === 1 && line.startsWith("rejected H3C pair ")) {
    const trace = JSON.parse(line.slice("rejected H3C pair ".length));
    assert.match(trace.actual, /^[a-f0-9]{64}$/);
    return { settings, commands: trace.actual, rejected: true, trace };
  }
  assert.equal(result.status, 0, "Bambu pair launch failed");
  const matched = /^blocked H3C pair ([a-f0-9]{64}) (.+)$/.exec(line);
  assert.ok(matched, "Missing reviewed pair trace");
  const commands = inspect(result.stdout);
  assert.equal(commands, matched[1], "Receipt disagrees with pair trace");
  const trace: Trace = JSON.parse(matched[2]!);
  return { settings, commands, rejected: false, trace };
}

// Do not include command numbers: prior detours or progress insertions
// can move an otherwise identical injection to another line.
function injection({ afterXYE, filament, target, phase, wait }: Heater) {
  return { afterXYE, filament, target, phase, wait };
}

function changedIndices<T>(a: T[], b: T[]) {
  const changed = [];
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    if (JSON.stringify(a[i]) !== JSON.stringify(b[i])) changed.push(i);
  }
  return changed;
}

function compareTemperatures(first?: Heater[], current?: Heater[]) {
  if (!first || !current) return null;
  const a = first.map(injection);
  const b = current.map(injection);
  const changed = changedIndices(a, b);
  const i = changed[0];
  return {
    changedEvents: changed.map(index => index + 1),
    firstDifference: i === undefined ? null : { event: i + 1, baseline: a[i] ?? null, observed: b[i] ?? null },
  };
}

// The producer withholds tower detail unless the XY+E sequence agrees.
// Do not align changes with a different next extrusion.
function compareRoutes(first: Route[], current: Route[]) {
  if (first.length !== 5 || current.length !== 5) return null;
  const changedApproaches = [];
  let firstApproach = null;
  for (const [i, route] of first.entries()) {
    const next = current[i]!;
    if (route.change !== i + 2 || route.change !== next.change || route.nextXYE !== next.nextXYE) return null;
    const index = changedIndices(route.approachXY, next.approachXY)[0];
    if (index === undefined) continue;
    changedApproaches.push(route.change);
    firstApproach ??= {
      change: route.change, nextXYE: route.nextXYE, waypoint: index + 1,
      baseline: route.approachXY[index] ?? null, observed: next.approachXY[index] ?? null,
    };
  }
  return { changedApproaches, firstApproach };
}

function differences(first: Trace, current: Trace) {
  if (!first.tower || !current.tower) return null;
  if (!first.otherSha256 || !current.otherSha256) return null;
  const routes = compareRoutes(first.tower, current.tower);
  if (!routes) return null;
  return {
    ...routes,
    temperatures: compareTemperatures(first.temperatures, current.temperatures),
    sameOther: first.otherSha256 === current.otherSha256,
  };
}

export function repeatPair(
  variant: string,
  launch: () => Launch,
  inspect: (reply: Buffer) => string,
  report = console.error,
) {
  const release = reviewed(variant);
  let first: Observation | undefined;
  let failed = false;
  for (let sample = 1; sample <= 3; sample++) {
    const current = observe(launch(), inspect);
    first ??= current;
    const { commands, settings, rejected } = current;
    const sameCommands = commands === first.commands;
    const sameSettings = settings === first.settings;
    failed ||= rejected || !sameCommands || !sameSettings;
    report("H3C pair repeat", JSON.stringify({
      variant, sample, rejected, commands, settings, sameCommands, sameSettings,
      versusFirst: sameSettings ? differences(first.trace, current.trace) : null,
      versusReviewed: settings === release.settings ? differences(release, current.trace) : null,
    }));
  }
  assert.ok(!failed, "Rejected or non-repeatable H3C pair");
}
