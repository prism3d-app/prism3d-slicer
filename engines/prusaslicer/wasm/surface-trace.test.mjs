import assert from "node:assert/strict";
import { test } from "bun:test";
import { compareSurfaces } from "./surface-trace.mjs";

// Unequal, same-length plan suffixes make cross-target comparisons visible.
const reference = Buffer.of(1, 2, 3), actual = Buffer.of(1, 3, 2);
const control = { name: "islands", reference, actual, different: [14, 15] };

function trace(plan, changes = {}) {
  const bytes = Buffer.alloc(4096);
  let offset = 0;
  const words = (...values) => {
    for (const value of values) offset = bytes.writeInt32LE(value, offset);
  };
  const reals = (...values) => {
    for (const value of values) offset = bytes.writeDoubleLE(value, offset);
  };
  function surface(type, x = -17) {
    words(type, 1, 0);
    reals(-1, -1);
    words(3, -80, -60, 80, -60, 0, 60);
    words(1, 3, x, -8, 0, 8, 17, -8);
  }
  function call(layer, group, { pattern = 20, spacing = 0.5, type = 4 }) {
    words(group, 0, 0, pattern, 0);
    reals(-1, 100, 0.45, 0.2, 0.4, 0.4);
    words(0, layer - 1);
    reals(layer / 5, 0.75, spacing, 0);
    words(0, 60, 1, -90, -70, 90, 70);
    reals(1, 1000, 1000, 0.0125, 0.2);
    words(0, 0, 0, Number(pattern === 20), 0);
    surface(type);
  }
  words(33, 27);
  for (const layer of [1, 3, 14, 15]) {
    const start = offset, change = changes[layer] ?? {};
    const calls = change.calls ?? [{}, { type: 0, pattern: 1 }];
    words(0, calls.length, layer, change.empty ? 0 : 2);
    if (!change.empty) {
      surface(4);
      surface(0, change.holeX);
    }
    calls.forEach((params, i) => call(layer, i, params));
    const sizes = change.groupSizes ?? calls.map(() => 1);
    if (!change.unfinished) words(sizes.length, ...sizes);
    bytes.writeUInt32LE(offset - start - 8, start);
  }
  return Buffer.concat([bytes.subarray(0, offset), plan]);
}

test("matching ordered inputs are controls, not proof that the plans match", () => {
  const reports = compareSurfaces(control, trace(reference), trace(actual));
  assert.deepEqual(reports.map(r => [r.layer, r.plan, r.classified, r.grouped]), [
    [1, "control", null, null], [3, "control", null, null],
    [14, "fill differs", null, null], [15, "fill differs", null, null],
  ]);
  assert.deepEqual(reports[0].native.classified, ["internalSolid", "top"]);
  assert.deepEqual(reports[0].native.calls.map(c => [c.pattern, c.useArachne]),
    [["ensuring", true], ["monotonic", false]]);
});

test("expose first classification and call changes independently, including controls and second calls", () => {
  const changed = trace(actual, {
    1: { calls: [{}] },
    14: { holeX: -16, calls: [{ pattern: 1 }, {}] },
    15: { calls: [{}, { type: 0, pattern: 1, spacing: 0.5000000000000001 }] },
  });
  const reports = compareSurfaces(control, trace(reference), changed);
  assert.deepEqual(reports[0].grouped, { field: "grouped.length", native: 2, browser: 1 });
  assert.deepEqual(reports[2].classified, {
    field: "classified[1].holes[0][0].x", native: -17, browser: -16,
  });
  assert.deepEqual(reports[2].grouped, {
    field: "grouped[0].pattern", native: "ensuring", browser: "monotonic",
  });
  assert.equal(reports[3].classified, null);
  assert.deepEqual(reports[3].grouped, {
    field: "grouped[1].spacing", native: 0.5, browser: 0.5000000000000001,
  });
});

test("reject each observer's drift against its own complete baseline", () => {
  assert.throws(() => compareSurfaces(control, trace(actual), trace(actual)), /native observer changed/);
  assert.throws(() => compareSurfaces(control, trace(reference), trace(reference)), /browser observer changed/);
  const extra = Buffer.concat([trace(Buffer.of(0)), actual]);
  assert.throws(() => compareSurfaces(control, trace(reference), extra), /extra trace bytes/);
});

test("an empty layer and an empty clipped group are both complete and distinguishable", () => {
  const changes = {
    1: { empty: true, calls: [] },
    3: { calls: [], groupSizes: [0] },
  };
  const reports = compareSurfaces(control, trace(reference, changes), trace(actual, changes));
  assert.deepEqual(reports[0].native, { classified: [], calls: [], groupSizes: [] });
  assert.deepEqual(reports[1].browser, {
    classified: ["internalSolid", "top"], calls: [], groupSizes: [0],
  });
  assert.equal(reports[0].grouped, null);
  assert.equal(reports[1].grouped, null);
  const browser = trace(actual, { ...changes, 3: { calls: [], groupSizes: [] } });
  assert.deepEqual(compareSurfaces(control, trace(reference, changes), browser)[1].grouped,
    { field: "groupSizes.length", native: 1, browser: 0 });
});

test("zero calls cannot hide missing instrumentation, dropped groups or a known divergent fill", () => {
  const check = layer => compareSurfaces(control, trace(reference), trace(actual, { 1: layer }));
  assert.throws(() => check({ calls: [], unfinished: true }), /truncated/);
  assert.throws(() => check({ calls: [], groupSizes: [1] }), /missing fill dispatch/);
  assert.throws(() => check({ groupSizes: [1] }), /extra fill dispatch/);
  assert.throws(() => check({ groupSizes: [2] }), /unexpected fill group/);
  assert.throws(() => check({ empty: true }), /without classified surfaces/);
  const empty = { 14: { empty: true, calls: [] } };
  assert.throws(() => compareSurfaces(control, trace(reference, empty), trace(actual)), /divergent fill/);
});

test("a damaged surface record cannot absorb the next layer or allocate from untrusted counts", () => {
  for (const [offset, value] of [
    [8, 16 * 1024 + 1], [8, 24], [12, 0], [12, -1], [16, 15], [20, -1], [24, 99], [52, 2],
  ]) {
    const bytes = trace(actual);
    bytes.writeInt32LE(value, offset);
    assert.throws(() => compareSurfaces(control, trace(reference), bytes));
  }
  const invalid = trace(actual, { 14: { calls: [{ spacing: Infinity }] } });
  assert.throws(() => compareSurfaces(control, trace(reference), invalid), /nonfinite/);
});
