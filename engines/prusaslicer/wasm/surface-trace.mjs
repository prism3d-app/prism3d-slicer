import assert from "node:assert/strict";

// Pinned Surface.hpp and PrintConfig.hpp enum order. The dispatched
// pattern is not necessarily the default or the pre-dispatch monotonic flag.
const types = ["top", "bottom", "bottomBridge", "internal", "internalSolid",
  "internalBridge", "internalVoid", "perimeter", "solidOverBridge"];
const patterns = ["rectilinear", "monotonic", "monotonicLines", "alignedRectilinear",
  "grid", "triangles", "stars", "cubic", "line", "concentric", "honeycomb", "3dHoneycomb",
  "gyroid", "hilbertCurve", "archimedeanChords", "octagramSpiral", "adaptiveCubic",
  "supportCubic", "supportBase", "lightning", "ensuring", "zigZag"];
const layers = [1, 3, 14, 15];

// A subarray per layer prevents an invalid ring or call count from
// consuming a subsequent record. Every list item needs at least one word.
function reader(bytes) {
  let offset = 0;
  const take = length => {
    assert.ok(length <= bytes.length - offset, "truncated surface record");
    offset += length;
    return bytes.subarray(offset - length, offset);
  };
  const word = () => take(4).readUInt32LE();
  const real = () => {
    const value = take(8).readDoubleLE();
    assert.ok(Number.isFinite(value), "nonfinite fill parameter");
    return value;
  };
  const choice = options => {
    const index = word();
    assert.ok(index < options.length, "unknown fill value");
    return options[index];
  };
  const list = (count, item) => {
    assert.ok(count <= (bytes.length - offset) / 4, "invalid surface count");
    return Array.from({ length: count }, item);
  };
  const point = () => ({ x: take(4).readInt32LE(), y: take(4).readInt32LE() });
  const ring = () => {
    const count = word();
    assert.ok(count >= 3, "invalid surface ring");
    return list(count, point);
  };
  const surface = () => ({
    type: choice(types), thicknessLayers: word(), extraPerimeters: word(),
    thickness: real(), bridgeAngle: real(), contour: ring(), holes: list(word(), ring),
  });
  return { word, real, point, surface, list, take, choice, remaining: () => bytes.length - offset };
}

function readCall({ word, real, point, surface, choice }) {
  const flag = () => choice([false, true]);
  return {
    group: word(), region: word(), extruder: word(), pattern: choice(patterns),
    bridge: flag(), bridgeAngle: real(), densityPercent: real(),
    flow: { width: real(), height: real(), spacing: real(), nozzle: real(), bridge: flag() },
    layerId: word(), z: real(), angle: real(), spacing: real(), overlap: real(),
    linkMaxLength: word(), loopClipping: word(),
    bounds: { defined: flag(), min: point(), max: point() },
    density: real(), anchorLength: real(), anchorMax: real(), resolution: real(), layerHeight: real(),
    dontAdjust: flag(), monotonic: flag(), complete: flag(), useArachne: flag(),
    preferClockwise: flag(), surface: surface(),
  };
}

function readLayer(input, layer) {
  const length = input.word(), count = input.word();
  assert.ok(length <= 16 * 1024 && count > 0, "invalid layer header");
  const record = reader(input.take(length));
  assert.equal(record.word(), layer, "unexpected surface layer");
  const classified = record.list(record.word(), record.surface);
  assert.ok(classified.length > 0, "missing classified surface");
  const grouped = record.list(count, () => readCall(record));
  assert.equal(record.remaining(), 0, "extra layer bytes");
  for (const call of grouped) assert.equal(call.layerId, layer - 1, "unexpected fill layer");
  return { classified, grouped };
}

function readTrace(bytes, baseline, label) {
  assert.ok(bytes.length <= 128 * 1024 && bytes.length > baseline.length, `${label} trace size`);
  const boundary = bytes.length - baseline.length;
  assert.ok(bytes.subarray(boundary).equals(baseline), `${label} observer changed its plan`);
  const input = reader(bytes.subarray(0, boundary));
  const shift = input.point();
  const records = layers.map(layer => readLayer(input, layer));
  assert.equal(input.remaining(), 0, `${label} extra trace bytes`);
  return { shift, records };
}

// Both sides have the same schema. Follow wire order, including counts,
// and report just the first differing scalar in each stage.
function first(native, browser, field) {
  if (Object.is(native, browser)) return null;
  if (typeof native !== "object") {
    const value = n => Object.is(n, -0) ? "-0" : n;
    return { field, native: value(native), browser: value(browser) };
  }
  if (Array.isArray(native) && native.length !== browser.length)
    return first(native.length, browser.length, `${field}.length`);
  for (const key of Object.keys(native)) {
    const path = Array.isArray(native) ? `${field}[${key}]` : `${field}.${key}`;
    const change = first(native[key], browser[key], path);
    if (change) return change;
  }
  return null;
}

function summary({ classified, grouped }) {
  return {
    classified: classified.map(s => s.type),
    calls: grouped.map(c => ({
      group: c.group, type: c.surface.type, pattern: c.pattern, useArachne: c.useArachne,
      angle: c.angle, bridgeAngle: c.surface.bridgeAngle,
      density: c.density, spacing: c.spacing,
    })),
  };
}

export function compareSurfaces({ name, reference, actual, different }, nativeBytes, browserBytes) {
  const native = readTrace(nativeBytes, reference, `${name} native`);
  const browser = readTrace(browserBytes, actual, `${name} browser`);
  return layers.map((layer, i) => {
    const a = native.records[i], b = browser.records[i];
    const classified = first(a.classified, b.classified, "classified");
    const grouped = first(a.grouped, b.grouped, "grouped");
    return {
      name, layer, plan: different.includes(layer) ? "fill differs" : "control",
      shift: { native: native.shift, browser: browser.shift },
      classified, grouped, native: summary(a), browser: summary(b),
    };
  });
}
