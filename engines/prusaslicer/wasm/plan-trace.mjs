import assert from "node:assert/strict";
import { isDeepStrictEqual as equal } from "node:util";

// Fifteen Z records in µm. Keep every signed integer XY, path boundary
// and rounded nL volume. Only the separate translation probe uses undoMm.
export function readPlan(bytes, undoMm = 0) {
  let offset = 0;
  const word = () => {
    const value = bytes.readInt32LE(offset);
    offset += 4;
    return value;
  };
  const coordinate = () => word() - undoMm * 1_000_000;
  function path() {
    const points = word();
    assert.ok(points >= 2 && points <= (bytes.length - offset) / 8);
    return Array.from({ length: points }, () => [coordinate(), coordinate()]);
  }
  function collection() {
    const volume = word(), count = word();
    assert.ok(count >= 0 && volume >= 0 && (count === 0) === (volume === 0));
    assert.ok(count <= (bytes.length - offset) / 20); // at least two XY pairs
    return { volume, paths: Array.from({ length: count }, path) };
  }
  const layers = Array.from({ length: 15 }, (_, i) => {
    const zUm = word();
    assert.equal(zUm, 200 * (i + 1));
    const walls = collection(), fill = collection();
    assert.ok(walls.paths.length > 0);
    return { zUm, walls, fill };
  });
  assert.equal(offset, bytes.length);
  return layers;
}

// At the last common vertex, which point does this path go to next?
// A path ending there is distinct from a step to (0, 0).
function decision(path, index) {
  const xy = path[index] ?? null;
  const step = index && xy ? xy.map((value, axis) => value - path[index - 1][axis]) : null;
  return { points: path.length, xy, step };
}

function firstDifference(native, browser) {
  const path = native.findIndex((line, i) => !equal(line, browser[i]));
  if (path < 0) return null;
  const a = native[path], b = browser[path];
  let prefix = 0, suffix = 0;
  while (prefix < a.length && equal(a[prefix], b[prefix])) ++prefix;
  const remaining = Math.min(a.length, b.length) - prefix;
  while (suffix < remaining && equal(a.at(-1 - suffix), b.at(-1 - suffix))) ++suffix;
  return {
    path: path + 1, point: prefix + 1, from: a[prefix - 1] ?? null,
    native: decision(a, prefix), browser: decision(b, prefix), commonSuffix: suffix,
  };
}

// Opposite ends of one sweep need not produce reversed polylines:
// the next connection may be on the other side of the region. Compare
// each first move to the line between starts. Products of differences
// of signed 32-bit coordinates can exceed JS integer precision.
function firstMoves(a, b) {
  const delta = (p, q) => [q[0] - p[0], q[1] - p[1]];
  const between = delta(a[0], b[0]);
  const [x, y] = between.map(BigInt);
  function move(path, sign) {
    const step = delta(path[0], path[1]);
    const [dx, dy] = step.map(BigInt);
    return {
      step, collinear: x * dy === y * dx,
      towardOtherStart: sign * (x * dx + y * dy) > 0n,
    };
  }
  return { between, native: move(a, 1n), browser: move(b, -1n) };
}

// Counterfactual only: straight lines on GCodeFormatter's 3-decimal XY
// grid. Work on the already placed integers (ties away from zero), not
// the exporter's floating origin/offset chain. Never use this as a gate.
function gridPath(path) {
  const micron = n => Math.sign(n) * Math.floor((Math.abs(n) + 500) / 1000) || 0;
  const result = [];
  for (const point of path) {
    const xy = point.map(micron);
    if (!equal(result.at(-1), xy)) result.push(xy);
  }
  return result;
}

export function comparePlans(reference, actual) {
  const native = readPlan(reference), browser = readPlan(actual);
  const differences = [];
  for (const [i, layer] of browser.entries()) {
    const expected = native[i];
    assert.deepEqual(layer.walls, expected.walls);
    assert.equal(layer.fill.volume, expected.fill.volume);
    assert.equal(layer.fill.paths.length, expected.fill.paths.length);
    const a = expected.fill.paths, b = layer.fill.paths;
    const raw = firstDifference(a, b);
    if (raw) differences.push({
      layer: i + 1, raw, gridUm: firstDifference(a.map(gridPath), b.map(gridPath)),
      ...(raw.point === 1 && { firstMoves: firstMoves(a[raw.path - 1], b[raw.path - 1]) }),
    });
  }
  return { native, browser, differences };
}

// Separate invocations, never replacements for the two pinned plans.
// ABC -> BCA changes first-encounter indexing without reversing winding.
export function probes(xyz) {
  const translated = Buffer.from(xyz), cycled = Buffer.from(xyz);
  for (let i = 0; i < xyz.length; i += 12) {
    translated.writeFloatLE(xyz.readFloatLE(i) + 1, i);
    translated.writeFloatLE(xyz.readFloatLE(i + 4) + 1, i + 4);
  }
  for (let i = 0; i < xyz.length; i += 36) {
    xyz.copy(cycled, i, i + 12, i + 36);
    xyz.copy(cycled, i + 24, i, i + 12);
  }
  return [
    { name: "translate-xy", input: translated, undoMm: 1 },
    { name: "cycle-vertices", input: cycled, undoMm: 0 },
  ];
}

// Compare *complete* layers, including those that agreed originally.
export function probeDifferences({ native, browser }, bytes, undoMm) {
  const result = readPlan(bytes, undoMm);
  const differentFrom = baseline => result.flatMap((layer, i) =>
    equal(layer, baseline[i]) ? [] : [i + 1]);
  return { vsNative: differentFrom(native), vsBrowser: differentFrom(browser) };
}
