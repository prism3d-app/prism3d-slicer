// Diagnostic for the fixed U1 exports only. No numeric tolerances.
import { coverage } from "./coverage.mjs";

const marker = Buffer.from("\n;LAYER_CHANGE\n");
const scale = 100_000;
const roles = new Set([
  "Inner wall", "Outer wall", "Overhang wall", "Gap infill", "Sparse infill", "Internal solid infill",
  "Bottom surface", "Top surface", "Bridge", "Internal Bridge", "Prime tower", "Brim",
]);

// Transfer bounded chunks of the already verified SDK download in the offline
// container. Never serialize a complete nine-knurl output in a debugger message.
export async function copyDownload(handle) {
  const size = await handle.evaluate(row => row.output.byteLength);
  if (!Number.isSafeInteger(size) || size <= 0 || size > 160 * 1024 ** 2) throw Error("invalid motion download");
  const bytes = Buffer.alloc(size);
  const chunk = 1024 ** 2;
  for (let start = 0; start < size; start += chunk) {
    const end = Math.min(size, start + chunk);
    const encoded = await handle.evaluate((row, [a, b]) => row.output.subarray(a, b).toBase64(), [start, end]);
    const part = Buffer.from(encoded, "base64");
    if (part.length !== end - start) throw Error("incomplete motion download");
    bytes.set(part, start);
  }
  return bytes;
}

function* layers(bytes) {
  let at = bytes.indexOf(marker);
  if (at < 0) throw Error("missing layer marker");
  // Preserve XY state across layers, never between files. Startup can
  // establish the first position but contributes no measured endpoints.
  const position = { relative: false, role: "other" };
  parseSection(bytes, 0, at, position, 0);
  let number = 0;
  while (at >= 0) {
    const start = at + marker.length;
    at = bytes.indexOf(marker, start - 1);
    const end = at < 0 ? bytes.length : at;
    yield parseSection(bytes, start, end, position, ++number);
  }
}

function words(args) {
  const values = {};
  for (const token of args) {
    const axis = token[0];
    if (!/^[XYZEF][-+]?(?:\d+(?:\.\d{0,5})?|\.\d{1,5})$/.test(token) || axis in values) {
      throw Error("unsupported linear move word");
    }
    const value = Number(token.slice(1));
    if (Math.abs(value) > 1_000_000) throw Error("move outside diagnostic range");
    values[axis] = Math.round(value * scale);
  }
  return values;
}

function coordinate(previous, word, relative) {
  const next = relative ? previous + (word ?? 0) : word ?? previous;
  if (!Number.isSafeInteger(next)) throw Error("unknown XY coordinate");
  return next;
}

function endpoint(layer, position, extrusion) {
  const x = position.x / scale, y = position.y / scale;
  const last = layer.points.at(-1);
  const length = last ? Math.hypot(x - last.x, y - last.y) : 0;
  layer.length += length;
  const point = { x, y, distance: layer.length };
  layer.points.push(point);
  if (length && extrusion > 0) {
    layer.segments.push({ a: last, b: point, role: position.role });
    layer.depositLength += length;
    layer.depositE += extrusion;
  }
}

function move(layer, position, args) {
  const { X, Y, Z, E, F } = words(args);
  if (X !== undefined || Y !== undefined) {
    position.x = coordinate(position.x, X, position.relative);
    position.y = coordinate(position.y, Y, position.relative);
    endpoint(layer, position, E);
  }
  if (E !== undefined) layer.extrusion += E;
  if (F !== undefined) layer.feeds.push(F);
  if (Z !== undefined) layer.other.push(`Z${Z}`);
}

function home(position, args) {
  // G28 with no axes homes all. A Z-only home preserves both XY axes.
  const axes = args.map(word => word[0]).filter(axis => "XYZ".includes(axis));
  if (!axes.length || axes.includes("X")) position.x = undefined;
  if (!axes.length || axes.includes("Y")) position.y = undefined;
}

function positioning(position, op, args) {
  if (op === "M82") throw Error("unexpected absolute extrusion");
  if (op === "G90" || op === "G91") position.relative = op === "G91";
  if (op === "G28") home(position, args);
  if (op === "G92" && (!args.length || args.some(word => /^[XY]/i.test(word)))) {
    throw Error("unsupported XY reset");
  }
}

function consume(layer, position, command, startup) {
  const [op, ...args] = command.split(/\s+/);
  if (op === "G1" || (startup && op === "G0")) move(layer, position, args);
  else if (op === "M73") layer.progress.push(command);
  else if (/^G0*[0123]$/i.test(op)) throw Error("unsupported motion opcode");
  else {
    positioning(position, op, args);
    layer.other.push(command);
  }
}

function readLine(layer, position, line, startup) {
  if (line.startsWith(";TYPE:")) {
    const role = line.slice(6).trim();
    position.role = roles.has(role) ? role : "other";
    return;
  }
  const command = line.split(";", 1)[0].trim();
  if (command) consume(layer, position, command, startup);
}

function parseSection(bytes, start, end, position, number) {
  if (end - start > 8 * 1024 ** 2) throw Error("oversized motion layer");
  const text = bytes.toString("latin1", start, end);
  const layer = {
    points: [], length: 0, feeds: [], extrusion: 0, progress: [], other: [],
    segments: [], depositLength: 0, depositE: 0,
  };
  for (const [index, line] of text.split("\n").entries()) {
    try {
      readLine(layer, position, line, number === 0);
    } catch (error) {
      throw Error(`motion layer ${number}, line ${index + 1}: ${error.message}`);
    }
  }
  if (number && !layer.points.length) throw Error("invalid layer path");
  if (!Number.isSafeInteger(layer.extrusion)) throw Error("invalid layer extrusion");
  return layer;
}

// Between successive breakpoints on either path the difference is affine,
// so its norm cannot exceed the larger endpoint norm. Sweep both sets of
// breakpoints to include vertices present on only one side of a split.
function atVertices(source, target) {
  let index = 0, maximum = 0;
  const ratio = source.length ? target.length / source.length : 0;
  for (const point of source.points) {
    const d = point.distance * ratio;
    while (index + 1 < target.points.length && target.points[index + 1].distance <= d) index++;
    const a = target.points[index], b = target.points[index + 1] ?? a;
    const t = b === a ? 0 : (d - a.distance) / (b.distance - a.distance);
    const dx = point.x - a.x - t * (b.x - a.x);
    const dy = point.y - a.y - t * (b.y - a.y);
    maximum = Math.max(maximum, Math.hypot(dx, dy));
  }
  return maximum;
}

const classes = {
  zLayers: /^Z-?\d+$/, toolLayers: /^T\d+$/, temperatureLayers: /^M(?:104|109|140|190)\b/,
  fanLayers: /^M10[67]\b/, accelerationLayers: /^M204\b/,
  velocityLimitLayers: /^SET_VELOCITY_LIMIT\b/, pressureAdvanceLayers: /^(?:SET_PRESSURE_ADVANCE|M900|M572)\b/,
  objectBoundaryLayers: /^EXCLUDE_OBJECT_(?:START|END)\b/, resetLayers: /^G92\b/, jerkLayers: /^M(?:205|566)\b/,
};

function classify(commands) {
  const groups = new Map();
  for (const command of commands) {
    const name = Object.keys(classes).find(key => classes[key].test(command)) ?? "unclassifiedLayers";
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push(command);
  }
  return groups;
}

function compareOther(a, b, stats) {
  if (a.other.join("\n") === b.other.join("\n")) return;
  stats.otherCommandLayers++;
  stats.firstOtherLayer ??= stats.layers;
  // Distinguish extra or reordered commands from a change to which
  // distinct payloads occur. Neither comparison suppresses the other.
  const unique = layer => [...new Set(layer.other)].sort().join("\n");
  if (unique(a) !== unique(b)) stats.changedVocabularyLayers++;
  const left = classify(a.other), right = classify(b.other);
  for (const key of [...Object.keys(classes), "unclassifiedLayers"]) {
    if (left.get(key)?.join("\n") !== right.get(key)?.join("\n")) stats[key]++;
  }
}

function compareWords(a, b, stats) {
  compareOther(a, b, stats);
  if (a.progress.join("\n") !== b.progress.join("\n")) stats.progressPayloadLayers++;
  stats.maxLayerEChange = Math.max(stats.maxLayerEChange, Math.abs(a.extrusion - b.extrusion) / scale);
  if (a.feeds.length !== b.feeds.length) {
    stats.unequalFeedCounts++;
    stats.firstUnequalFeedLayer ??= stats.layers;
    return;
  }
  for (let i = 0; i < a.feeds.length; i++) {
    stats.maxFeedChange = Math.max(stats.maxFeedChange, Math.abs(a.feeds[i] - b.feeds[i]) / scale);
  }
}

function compareOuterWalls(a, b, stats) {
  const outer = segment => segment.role === "Outer wall";
  const left = a.segments.filter(outer), right = b.segments.filter(outer);
  if (!left.length && !right.length) return;
  const { lower, upper } = coverage(left, right);
  stats.outerWallLayers++;
  stats.maxOuterWallUpperMm = Math.max(stats.maxOuterWallUpperMm, upper);
  if (lower > stats.maxOuterWallLowerMm) {
    stats.maxOuterWallLowerMm = lower;
    stats.maxOuterWallLayer = stats.layers;
  }
}

function compareDeposits(a, b, stats) {
  const { lower, upper, witness } = coverage(a.segments, b.segments);
  stats.controlSegments += a.segments.length;
  stats.nativeSegments += b.segments.length;
  stats.maxDepositLengthChangeMm = Math.max(stats.maxDepositLengthChangeMm, Math.abs(a.depositLength - b.depositLength));
  stats.maxDepositEChange = Math.max(stats.maxDepositEChange, Math.abs(a.depositE - b.depositE) / scale);
  if (lower > stats.maxCoverageLowerMm) {
    stats.maxCoverageLowerMm = lower;
    stats.maxCoverageLayer = stats.layers;
    stats.coverageWitness = witness;
  }
  stats.maxCoverageUpperMm = Math.max(stats.maxCoverageUpperMm, upper);
  if (stats.maxDistanceLayer === stats.layers) stats.orderedPeakCoverageUpperMm = upper;
}

export function compareMotion(control, native) {
  const stats = {
    layers: 0, controlPoints: 0, nativePoints: 0, unequalCounts: 0,
    maxDistanceMm: 0, maxDistanceLayer: null, maxLengthChangeMm: 0,
    maxLayerEChange: 0, maxFeedChange: 0, unequalFeedCounts: 0,
    otherCommandLayers: 0, progressPayloadLayers: 0, firstOtherLayer: null, firstUnequalFeedLayer: null,
    ...Object.fromEntries(Object.keys(classes).map(key => [key, 0])),
    unclassifiedLayers: 0, changedVocabularyLayers: 0,
    controlSegments: 0, nativeSegments: 0, maxDepositLengthChangeMm: 0, maxDepositEChange: 0,
    maxCoverageLowerMm: 0, maxCoverageUpperMm: 0, maxCoverageLayer: null, orderedPeakCoverageUpperMm: 0,
    coverageWitness: null, outerWallLayers: 0, maxOuterWallLowerMm: 0, maxOuterWallUpperMm: 0, maxOuterWallLayer: null,
  };
  const candidate = layers(native);
  for (const a of layers(control)) {
    const b = candidate.next().value;
    if (!b) throw Error("missing native layer");
    stats.layers++;
    stats.controlPoints += a.points.length;
    stats.nativePoints += b.points.length;
    if (a.points.length !== b.points.length) stats.unequalCounts++;
    const distance = Math.max(atVertices(a, b), atVertices(b, a));
    if (distance > stats.maxDistanceMm) {
      stats.maxDistanceMm = distance;
      stats.maxDistanceLayer = stats.layers;
    }
    stats.maxLengthChangeMm = Math.max(stats.maxLengthChangeMm, Math.abs(a.length - b.length));
    compareWords(a, b, stats);
    compareDeposits(a, b, stats);
    compareOuterWalls(a, b, stats);
  }
  if (!candidate.next().done) throw Error("extra native layer");
  return stats;
}
