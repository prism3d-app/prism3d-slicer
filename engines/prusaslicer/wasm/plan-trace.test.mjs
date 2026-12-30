import assert from "node:assert/strict";
import { test } from "bun:test";
import { comparePlans, probeDifferences, probes } from "./plan-trace.mjs";
import { verifySingleton } from "./singleton.mjs";

// Synthetic plans, not replacements for the frozen engine results.
const wall = [[1, 2], [3, 4]];
const line = [[10, 20], [12, 23], [14, 21], [16, 25]];
function plan(changes = {}, shift = 0) {
  const words = [];
  function collection(volume, paths) {
    words.push(volume, paths.length);
    for (const path of paths) {
      words.push(path.length);
      for (const [x, y] of path) words.push(x + shift, y + shift);
    }
  }
  for (let layer = 1; layer <= 15; ++layer) {
    const { walls = [wall], volume = 7, paths = [line] } = changes[layer] ?? {};
    words.push(200 * layer);
    collection(9, walls);
    collection(volume, paths);
  }
  const bytes = Buffer.alloc(4 * words.length);
  words.forEach((word, i) => bytes.writeInt32LE(word, 4 * i));
  return bytes;
}

test("first different step in the first changed path, even with identical sizes and rounded volumes", () => {
  const a = plan({ 14: { paths: [line, line] } });
  const b = plan({ 14: { paths: [line, [line[0], [12, 22], ...line.slice(2)]] } });
  assert.equal(a.length, b.length);
  assert.deepEqual(comparePlans(a, a).differences, []);
  assert.deepEqual(comparePlans(a, b).differences, [{
    layer: 14, gridUm: null,
    raw: {
      path: 2, point: 2, from: [10, 20],
      native: { points: 4, xy: [12, 23], step: [2, 3] },
      browser: { points: 4, xy: [12, 22], step: [2, 2] },
      commonSuffix: 2,
    },
  }]);
});

test("the XY grid diagnostic can diverge later and does not erase an earlier raw discrepancy", () => {
  const native = [[0, 0], [40, 60], [-499, 499], [1000, 0]];
  const browser = [[0, 0], [41, 60], [-500, 500], [1000, 0]];
  const a = plan({ 3: { paths: [line, native] } });
  const b = plan({ 3: { paths: [line.slice(1), browser] } });
  const [change] = comparePlans(a, b).differences;
  assert.equal(change.raw.path, 1);
  assert.deepEqual(change.gridUm, {
    path: 2, point: 2, from: [0, 0],
    native: { points: 2, xy: [1, 0], step: [1, 0] },
    browser: { points: 3, xy: [-1, 1], step: [-1, 1] },
    commonSuffix: 1,
  });
});

test("extra vertices don't shift later layers; reordering, start and end changes stay visible", () => {
  const different = plan({
    1: { paths: [[line[0], [10, 21], [11, 21], ...line.slice(1)]] },
    3: { paths: [[...line].reverse()] },
    15: { paths: [line.slice(0, -1)] },
  });
  const { differences } = comparePlans(plan(), different);
  assert.deepEqual(differences.map(d => d.layer), [1, 3, 15]);
  const changes = differences.map(d => d.raw);
  assert.deepEqual(changes.map(d => [d.point, d.commonSuffix]), [[2, 3], [1, 0], [4, 0]]);
  assert.equal(changes[0].browser.points, 6);
  assert.equal(changes[1].from, null);
  assert.deepEqual(changes[1].browser.xy, line[3]);
  assert.deepEqual(changes[2].browser, { points: 3, xy: null, step: null });
  assert.equal(comparePlans(different, plan()).differences[2].raw.native.xy, null);
});

test("first moves can head toward opposite starts without reversing the path", () => {
  const native = [[3, 1], [3, 8], [4, 8], [4, 1]];
  const browser = [[3, 9], [3, 2], [4, 2], [4, 9]];
  const a = plan({ 14: { paths: [line, native] } });
  const b = plan({ 14: { paths: [line, browser] } });
  const [change] = comparePlans(a, b).differences;
  assert.equal(change.raw.path, 2);
  assert.deepEqual(change.firstMoves, {
    between: [0, 8],
    native: { step: [0, 7], collinear: true, towardOtherStart: true },
    browser: { step: [0, -7], collinear: true, towardOtherStart: true },
  });
});

test("one unit of cross product survives large coordinates, and direction matters", () => {
  const n = 200_000_000;
  const a = plan({ 1: { paths: [[[0, 0], [n - 1, n - 2]]] } });
  const b = plan({ 1: { paths: [[[n, n - 1], [2 * n, 2 * n - 2]]] } });
  const [change] = comparePlans(a, b).differences;
  assert.equal(change.firstMoves.native.collinear, false);
  assert.equal(change.firstMoves.native.towardOtherStart, true);
  assert.equal(change.firstMoves.browser.collinear, true);
  assert.equal(change.firstMoves.browser.towardOtherStart, false);
});

test("reject non-fill drift, invalid shapes, truncation and trailing bytes", () => {
  const base = plan();
  for (const change of [
    { walls: [[[1, 2], [3, 5]]] }, { volume: 8 }, { paths: [line, line] },
    { paths: [[line[0]]] }, { paths: [] }, { volume: -1 },
  ]) assert.throws(() => comparePlans(base, plan({ 3: change })));
  for (const offset of [0, 8, 12]) {
    const malformed = Buffer.from(base);
    malformed.writeInt32LE(0x7fffffff, offset);
    assert.throws(() => comparePlans(malformed, malformed));
  }
  assert.throws(() => comparePlans(base, base.subarray(0, -1)));
  assert.throws(() => comparePlans(base, Buffer.concat([base, Buffer.of(0)])));
});

test("probe inputs change one factor at a time without mutating the pinned fixture", () => {
  const abc = [-5, -4, 0, 5, -4, 0, 0, -4, 3];
  const def = [5, 4, 0, -5, 4, 0, 0, 4, 3];
  const xyz = Buffer.from(new Float32Array([...abc, ...def]).buffer);
  const [move, cycle] = probes(xyz);
  const floats = bytes => Array.from({ length: bytes.length / 4 }, (_, i) => bytes.readFloatLE(i * 4));
  assert.deepEqual(floats(xyz), [...abc, ...def]);
  assert.deepEqual(floats(move.input), [-4, -3, 0, 6, -3, 0, 1, -3, 3, 6, 5, 0, -4, 5, 0, 1, 5, 3]);
  assert.deepEqual(floats(cycle.input), [...abc.slice(3), ...abc.slice(0, 3), ...def.slice(3), ...def.slice(0, 3)]);
  assert.deepEqual([move.undoMm, cycle.undoMm], [1, 0]);
});

test("probe comparisons include all layers and never forgive a residual unit or change the baseline", () => {
  const drift = { 14: { paths: [[...line, [17, 25]]] } };
  const comparison = comparePlans(plan(), plan(drift));
  assert.deepEqual(probeDifferences(comparison, plan({}, 1_000_000), 1), { vsNative: [], vsBrowser: [14] });
  const changed = plan({ ...drift, 2: { walls: [[[1, 2], [3, 5]]] } }, 1_000_000);
  assert.deepEqual(probeDifferences(comparison, changed, 1), { vsNative: [2, 14], vsBrowser: [2] });
  assert.deepEqual(probeDifferences(comparison, plan(drift), 0), { vsNative: [14], vsBrowser: [] });
  assert.deepEqual(comparison.differences.map(d => d.layer), [14]);
});

function singletonFixture() {
  const controls = ["box", "roof", "hollow", "islands"].map((name, i) => ({
    name, xyz: Buffer.of(i), reference: plan(), actual: i ? plan({ 1: { paths: [[...line].reverse()] } }) : plan(),
  }));
  const reports = [];
  const log = (message, data) => {
    if (message === "singleton plan") reports.push(JSON.parse(data));
  };
  return { controls, reports, log };
}

test("singleton compares two fresh plans and a conformance worker to native, not the rejected controls", async () => {
  const { controls, reports, log } = singletonFixture();
  const operations = [];
  await verifySingleton(controls, async (op, input, limit) => {
    const { xyz, reference } = controls[input[0]];
    assert.equal(input, xyz);
    assert.equal(limit, op === "plan" ? undefined : reference.length);
    operations.push(op);
    return Buffer.from(reference);
  }, log);
  assert.deepEqual(operations, [...Array(8).fill("plan"), ...Array(4).fill("plan_conformance")]);
  assert.equal(reports.length, 12);
  assert.ok(reports.every(r => r.exact && !r.differences.length));
  assert.equal(reports.filter(r => r.matchesInitial === true).length, 8);
  assert.notDeepEqual(controls[1].actual, controls[1].reference);
});

test("singleton retains all four reports before rejecting stable drift and changed retries", async () => {
  const { controls, reports, log } = singletonFixture();
  const changed = plan({
    1: { walls: [[[1, 2], [3, 5]]] }, 3: { volume: 8 },
    14: { paths: [line, line] }, 15: { paths: [[...line].reverse()] },
  });
  let hollow = 0;
  const run = async (op, input) => {
    if (input[0] === 1) return changed;
    if (input[0] === 2 && ++hollow === 2) return plan().subarray(0, -1);
    if (input[0] === 3 && op === "plan_conformance") return controls[3].actual;
    return plan();
  };
  await assert.rejects(verifySingleton(controls, run, log), /roof initial.*hollow repeat.*islands conformance/);
  assert.equal(reports.length, 12);
  assert.deepEqual(reports[2].differences.map(d => d.layer), [1, 3, 14, 15]);
  assert.equal(reports[3].matchesInitial, true);
  assert.equal(reports[3].exact, false);
  assert.equal(reports[5].differences.malformed, true);
  assert.equal(reports.at(-1).matchesInitial, false);
});

test("a matching repeat cannot excuse the first run, and a worker refusal is not plan data", async () => {
  const { controls, reports, log } = singletonFixture();
  let first = true;
  await assert.rejects(verifySingleton(controls, async () => {
    if (!first) return plan();
    first = false;
    return Buffer.concat([plan(), Buffer.of(0)]);
  }, log), /box initial, box repeat, box conformance/);
  assert.equal(reports[1].exact, true);
  assert.equal(reports[1].matchesInitial, false);
  await assert.rejects(verifySingleton(controls, async () => "digest", log), /box initial: digest/);
});
