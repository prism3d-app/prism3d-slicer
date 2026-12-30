import assert from "node:assert/strict";
import { isDeepStrictEqual as equal } from "node:util";

// Decode independently of the native lengths so valid but different splits
// can be reported. Malformed streams are still immediate errors.
function decode(words) {
  assert.ok(words.length <= 2048 && Number.isInteger(words[0]) && words[0] > 0);
  const paths = [];
  let offset = 1;
  while (paths.length < words[0]) {
    const [role, width, height, mm3PerMm, count] = words.slice(offset, offset + 5);
    assert.ok([width, height, mm3PerMm].every(v => Number.isFinite(v) && v > 0));
    offset += 5;
    assert.ok(Number.isInteger(count) && count >= 2 && offset + 2 * count <= words.length);
    const xy = words.slice(offset, offset + 2 * count);
    assert.ok(xy.every(Number.isSafeInteger));
    const points = Array.from({ length: count }, (_, i) => xy.slice(2 * i, 2 * i + 2));
    paths.push({ role, width, height, mm3PerMm, points });
    offset += xy.length;
  }
  assert.equal(offset, words.length, "extra scan data");
  return paths;
}

function delta([x, y], [a, b]) {
  return [x - a, y - b];
}

function geometry(actual, expected) {
  if (equal(actual, expected)) return "ordered";
  if (equal(actual, expected.toReversed())) return "reversed";
  if (actual.length !== expected.length) return "different";
  const shift = delta(actual[0], expected[0]);
  if (actual.every((p, i) => equal(delta(p, expected[i]), shift))) return "translated";
  const reverseShift = delta(actual[0], expected.at(-1));
  if (actual.every((p, i) => equal(delta(p, expected.at(-1 - i)), reverseShift))) return "translatedReverse";
  return "different";
}

function spans(points) {
  return points.slice(1).map((end, i) => [points[i], end]);
}

// Count exact spans even if reordered or moved across a path boundary.
// A repeated span must consume a separate occurrence on the other side.
function sharedSpans(actual, expected) {
  const key = edge => JSON.stringify(edge.toSorted(([x, y], [a, b]) => x - a || y - b));
  const available = new Map();
  for (const edge of expected)
    available.set(key(edge), (available.get(key(edge)) ?? 0) + 1);
  let shared = 0;
  for (const edge of actual) {
    const id = key(edge);
    if (available.get(id) > 0) {
      available.set(id, available.get(id) - 1);
      ++shared;
    }
  }
  return shared;
}

function compareGeometry(actual, expected) {
  const counts = {};
  let first = null;
  for (let i = 0; i < Math.min(actual.length, expected.length); ++i) {
    const kind = geometry(actual[i], expected[i]);
    counts[kind] = (counts[kind] ?? 0) + 1;
    if (!first && kind !== "ordered") {
      const browser = [actual[i][0], actual[i].at(-1)], native = [expected[i][0], expected[i].at(-1)];
      first = { i, kind, browser, native };
      if (kind === "translated") first.offsetNm = delta(browser[0], native[0]);
      if (kind === "translatedReverse") first.offsetNm = delta(browser[0], native[1]);
    }
  }
  return { browser: actual.length, native: expected.length, counts, first };
}

function firstDifference(actual, expected) {
  const path = actual.findIndex((p, i) => !equal(p, expected[i]));
  if (path === -1) return { path: actual.length, missing: "browser" };
  if (!expected[path]) return { path, missing: "native" };
  const { points: a, ...browser } = actual[path];
  const { points: b, ...native } = expected[path];
  if (!equal(browser, native)) return { path, browser, native };
  if (a.length !== b.length) return { path, browserVertices: a.length, nativeVertices: b.length };
  const vertex = a.findIndex((point, i) => !equal(point, b[i]));
  return { path, vertex, browser: a[vertex], native: b[vertex], deltaNm: delta(a[vertex], b[vertex]) };
}

export function scanReport(words, { layer, paths, gapEntities }, name) {
  const actual = decode(words);
  assert.ok(paths.length > 0);
  for (const path of paths)
    assert.equal(path.role, layer === 0 ? 7 : 6, `layer ${layer}: native role`);
  // This is the only acceptance decision. No geometric classification below
  // can turn a mismatch into a match.
  const ordered = equal(actual, paths);
  const xy = p => p.points;
  const attrs = ({ role, width, height, mm3PerMm }) => ({ role, width, height, mm3PerMm });
  const browser = actual.map(xy), native = paths.map(xy);
  const a = browser.flatMap(spans), b = native.flatMap(spans);
  return {
    name, layer, ordered, gapEntities, firstDifference: ordered ? null : firstDifference(actual, paths),
    attributesMatch: equal(actual.map(attrs), paths.map(attrs)),
    paths: compareGeometry(browser, native),
    swappedPathEnds: browser.filter((points, i) => native[i] &&
      equal(points[0], native[i].at(-1)) && equal(points.at(-1), native[i][0])).length,
    spans: compareGeometry(a, b),
    sharedUndirectedSpans: sharedSpans(a, b),
  };
}

export function requireOrdered(reports) {
  const failures = reports.filter(report => !report.ordered);
  assert.equal(failures.length, 0, `ordered solid infill mismatch: ${
    failures.map(report => `${report.name} layer ${report.layer}`).join(", ")}`);
}

export async function compareScan(run, pin, name, { shift, surfaces }, solid, inspect) {
  assert.deepEqual(solid, {
    bottom_surface_pattern: "monotonic", top_surface_pattern: "monotonicline",
    bottom_surface_density: "100%", top_surface_density: "100%", solid_infill_direction: "45",
    solid_infill_rotate_template: "", top_surface_line_width: "0.42", enable_arc_fitting: "0",
  });
  assert.deepEqual(shift, [name === "original" ? 38000000 : 68000000, 31000000]);
  assert.deepEqual(surfaces.map(s => s.layer), [0, 14]);
  const observations = [];
  for (const surface of surfaces) {
    const input = { scan: surface.vertices, layer: surface.layer, shift };
    if (name === "original" && surface.layer === 0) {
      assert.equal(await run(input, "0".repeat(64)), "digest");
      await assert.rejects(run({ ...input, layer: 1 }, pin), /scan refused/);
      await assert.rejects(run({ ...input, scan: input.scan.toReversed() }, pin), /scan refused/);
    }
    const { words, diagnostic } = await run(input, pin);
    assert.equal(diagnostic, "");
    const report = scanReport(words, surface, name);
    if (inspect) report.draw = await inspect(run, name, input, surface, words);
    observations.push(report);
  }
  return observations;
}
