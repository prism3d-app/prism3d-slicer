// Fixed-size release experiment. Each sample is a new offline container.
import assert from "node:assert/strict";

type Launch = { status: number | null; stdout: Buffer; stderr: Buffer };
type Route = { change: number; nextXYE: number; approachXY: string[][] };
type Trace = { tower: Route[] | undefined; otherSha256: string | undefined };
type Observation = Trace & { settings: string; commands: string; rejected: boolean };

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
    return { settings, commands: trace.actual, rejected: true, tower: trace.tower, otherSha256: trace.otherSha256 };
  }
  assert.equal(result.status, 0, "Bambu pair launch failed");
  const matched = /^blocked H3C pair ([a-f0-9]{64}) (.+)$/.exec(line);
  assert.ok(matched, "Missing reviewed pair trace");
  const commands = inspect(result.stdout);
  assert.equal(commands, matched[1], "Receipt disagrees with pair trace");
  const trace: Trace = JSON.parse(matched[2]!);
  return { settings, commands, rejected: false, tower: trace.tower, otherSha256: trace.otherSha256 };
}

// The producer withholds tower detail unless the XY+E sequence agrees.
// Do not align changes with a different next extrusion.
function compareRoutes(first: Route[], current: Route[]) {
  if (first.length !== 5 || current.length !== 5) return null;
  const changed = [];
  for (const [i, route] of first.entries()) {
    const next = current[i]!;
    if (route.change !== i + 2 || route.change !== next.change || route.nextXYE !== next.nextXYE) return null;
    if (JSON.stringify(route.approachXY) !== JSON.stringify(next.approachXY)) changed.push(route.change);
  }
  return changed;
}

function differences(first: Observation, current: Observation) {
  if (first.settings !== current.settings || !first.tower || !current.tower) return null;
  if (!first.otherSha256 || !current.otherSha256) return null;
  const changedApproaches = compareRoutes(first.tower, current.tower);
  if (!changedApproaches) return null;
  return { changedApproaches, sameOther: first.otherSha256 === current.otherSha256 };
}

export function repeatPair(
  variant: string,
  launch: () => Launch,
  inspect: (reply: Buffer) => string,
  report = console.error,
) {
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
      versusFirst: differences(first, current),
    }));
  }
  assert.ok(!failed, "Rejected or non-repeatable H3C pair");
}
