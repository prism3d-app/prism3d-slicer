import { expect, test } from "bun:test";
import { repeatPair } from "./repeat";
import { reviewed } from "./reviewed";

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
  const run = (variant = "reference") => repeatPair(
    variant,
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
  expect(JSON.parse(mixed.reports[1]!).versusFirst).toEqual({
    changedApproaches: [5], sameOther: false, temperatures: null,
    firstApproach: { change: 5, nextXYE: 500, waypoint: 1, baseline: ["X1", "Y2"], observed: ["X3", "Y4"] },
  });
  expect(JSON.parse(mixed.reports[2]!).versusFirst).toBeNull();
});

test("a stable 19-move refusal still shows the first changed route and reheat against the release", () => {
  // Job 163264119930, sample 1: only the first point of approaches 2, 5
  // and 6 and the placement of two reheats differ in these projections.
  const trace = structuredClone(reviewed("reference"));
  for (const route of trace.tower) {
    if (route.change === 2 || route.change === 6) route.approachXY[0] = ["X42.02", "Y223.734"];
    if (route.change === 5) route.approachXY[0] = ["X42.02", "Y236.676"];
  }
  trace.temperatures[2]!.afterXYE = 397;
  trace.temperatures[4]!.afterXYE = 825;
  trace.otherSha256 = "bb54309fcd8141b5a0d4089963207110d2ffd32a8a563e8833d42f885787c8ca";
  const rejected = sample(true, trace, "25827328f6706d710b5eb7e333a2c4469947437cec51e854f475a91482e298e4", trace.settings);
  const result = series(rejected, rejected, rejected);
  expect(result.run).toThrow("Rejected");
  for (const line of result.reports) {
    const { versusFirst, versusReviewed } = JSON.parse(line);
    expect(versusFirst.temperatures.changedEvents).toEqual([]);
    expect(versusReviewed).toEqual({
      changedApproaches: [2, 5, 6], sameOther: false,
      firstApproach: {
        change: 2, nextXYE: 351, waypoint: 1,
        baseline: ["X42.02", "Y234.347"], observed: ["X42.02", "Y223.734"],
      },
      temperatures: {
        changedEvents: [3, 5],
        firstDifference: {
          event: 3,
          baseline: { afterXYE: 396, filament: 0, target: 210, phase: "W", wait: false },
          observed: { afterXYE: 397, filament: 0, target: 210, phase: "W", wait: false },
        },
      },
    });
  }
});

test("temperature anchors ignore command numbering but retain target, wait, phase, filament and missing events", () => {
  const heat = { afterXYE: 350, filament: 0, target: 173, phase: "C", wait: true };
  const original = sample(false, { ...aligned, temperatures: [{ ...heat, command: 827 }] });
  const renumbered = sample(false, { ...aligned, temperatures: [{ ...heat, command: 826 }] });
  for (const observed of [{ ...heat, target: 174 }, { ...heat, wait: false }, { ...heat, phase: "W" },
    { ...heat, filament: 1 }, null]) {
    const result = series(original, renumbered, sample(true, { ...aligned, temperatures: observed ? [observed] : [] }));
    expect(result.run).toThrow("Rejected");
    expect(JSON.parse(result.reports[1]!).versusFirst.temperatures.firstDifference).toBeNull();
    expect(JSON.parse(result.reports[2]!).versusFirst.temperatures.firstDifference).toEqual({
      event: 1, baseline: heat, observed,
    });
  }
});

test("each variant compares only on its observed settings, never across variants", () => {
  for (const variant of ["comparison", "factory", "reference"]) {
    const trace = reviewed(variant);
    const same = sample(false, trace, pin, trace.settings);
    const wrong = sample(true, trace, pin, reviewed(variant === "factory" ? "comparison" : "factory").settings);
    const result = series(same, same, wrong);
    expect(() => result.run(variant)).toThrow("Rejected");
    expect(JSON.parse(result.reports[0]!).versusReviewed).toEqual({
      changedApproaches: [], firstApproach: null, sameOther: true,
      temperatures: { changedEvents: [], firstDifference: null },
    });
    expect(JSON.parse(result.reports[2]!)).toMatchObject({ versusReviewed: null, versusFirst: null });
  }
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
