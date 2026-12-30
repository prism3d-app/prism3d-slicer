import { expect, test } from "bun:test";
import { repeatPair } from "./repeat";

// Synthetic diagnostics in evidence.py's stderr format. The launch status
// represents the independent archive, command pin and conformance checks.
const pin = "a".repeat(64);
const settings = "b".repeat(64);
const tower = [2, 3, 4, 5, 6].map(change => ({
  change, nextXYE: change * 100, approachXY: [["X1", "Y2"], ["X3", "Y4"]],
}));
const aligned = { tower, otherSha256: "c".repeat(64) };

function sample(rejected = false, trace: object = aligned, command = pin, exported = settings) {
  const record = rejected
    ? `rejected H3C pair ${JSON.stringify({ actual: command, expected: pin, ...trace })}`
    : `blocked H3C pair ${command} ${JSON.stringify(trace)}`;
  return {
    status: rejected ? 1 : 0,
    stdout: Buffer.from(rejected ? "no receipt" : command),
    stderr: Buffer.from(`H3C pair release settings SHA-256 ${exported}\n${record}\n`),
  };
}

function series(...samples: ReturnType<typeof sample>[]) {
  const reports: string[] = [];
  const receipts: string[] = [];
  const run = () => repeatPair(
    "reference",
    () => samples.shift()!,
    reply => {
      receipts.push(reply.toString());
      return reply.toString();
    },
    (_, line) => reports.push(line),
  );
  return { run, reports, receipts };
}

test("exactly three independent reviews with the same commands and settings", () => {
  const good = series(sample(), sample(), sample(), sample(true));
  good.run();
  expect(good.receipts).toEqual([pin, pin, pin]);
  expect(good.reports.map(line => JSON.parse(line).sample)).toEqual([1, 2, 3]);
  for (const changed of [sample(false, aligned, settings), sample(false, aligned, pin, pin)]) {
    const drift = series(sample(), changed, sample());
    expect(drift.run).toThrow("non-repeatable");
    expect(drift.reports).toHaveLength(3);
  }
});

test("a rejected launch stays fatal in every position, including a stable wrong stream", () => {
  const rejected = sample(true, {}, "d".repeat(64));
  for (const index of [0, 1, 2]) {
    const rows = [sample(), sample(), sample()];
    rows[index] = rejected;
    const mixed = series(...rows);
    expect(mixed.run).toThrow("Rejected");
    expect(mixed.receipts).toEqual([pin, pin]);
    expect(mixed.reports).toHaveLength(3);
    expect(JSON.parse(mixed.reports[index]!)).toMatchObject({ rejected: true, versusFirst: null });
  }
  const stable = series(rejected, rejected, rejected);
  expect(stable.run).toThrow("Rejected");
  expect(stable.receipts).toHaveLength(0);
  expect(JSON.parse(stable.reports[2]!).sameCommands).toBe(true);
});

test("compare ordered waypoints, not counts; withhold detail when anchors shift", () => {
  const routes = structuredClone(tower);
  routes[3]!.approachXY.reverse();
  const changed = sample(true, { tower: routes, otherSha256: settings }, "d".repeat(64));
  routes[0]!.nextXYE++;
  const moved = sample(true, { ...aligned, tower: routes }, "e".repeat(64));
  const mixed = series(sample(), changed, moved);
  expect(mixed.run).toThrow("Rejected");
  expect(JSON.parse(mixed.reports[1]!).versusFirst).toEqual({ changedApproaches: [5], sameOther: false });
  expect(JSON.parse(mixed.reports[2]!).versusFirst).toBeNull();
});

test("do not retry timeouts, incomplete evidence or receipt failures", () => {
  const ok = sample();
  for (const bad of [
    { ...ok, status: 124 }, { ...ok, stderr: Buffer.alloc(0) },
    { ...ok, stderr: Buffer.concat([ok.stderr, ok.stderr]) },
    { ...ok, stdout: Buffer.from(settings) }, { ...sample(true), status: 0 },
  ]) {
    const result = series(bad, sample(), sample());
    expect(result.run).toThrow();
    expect(result.reports).toHaveLength(0);
  }
});
