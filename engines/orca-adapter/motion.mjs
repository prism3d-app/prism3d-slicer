// Diagnostic for the fixed U1 exports only. No inferred modal axes or tolerances.
const marker = Buffer.from("\n;LAYER_CHANGE\n");
const scale = 100_000;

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
  while (at >= 0) {
    const start = at + marker.length;
    at = bytes.indexOf(marker, start - 1);
    const end = at < 0 ? bytes.length : at;
    if (end - start > 8 * 1024 ** 2) throw Error("oversized motion layer");
    yield parseLayer(bytes.toString("latin1", start, end));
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
    values[axis] = value;
  }
  return values;
}

function move(layer, args) {
  const { X, Y, Z, E, F } = words(args);
  if ((X === undefined) !== (Y === undefined)) throw Error("partial XY move");
  if (X !== undefined) {
    const last = layer.points.at(-1);
    if (last) layer.length += Math.hypot(X - last.x, Y - last.y);
    layer.points.push({ x: X, y: Y, distance: layer.length });
  }
  if (E !== undefined) layer.extrusion += Math.round(E * scale);
  if (F !== undefined) layer.feeds.push(Math.round(F * scale));
  if (Z !== undefined) layer.other.push(`Z${Z}`);
}

function consume(layer, command) {
  const [op, ...args] = command.split(/\s+/);
  if (op === "G1") move(layer, args);
  else if (op === "M73") layer.progress.push(command);
  else if (/^G0*[0123]$/i.test(op)) throw Error("unsupported motion opcode");
  else layer.other.push(command);
}

function parseLayer(text) {
  const layer = { points: [], length: 0, feeds: [], extrusion: 0, progress: [], other: [] };
  for (const line of text.split("\n")) {
    const command = line.split(";", 1)[0].trim();
    if (command) consume(layer, command);
  }
  if (!layer.points.length || !Number.isSafeInteger(layer.extrusion)) throw Error("invalid layer path");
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

function compareWords(a, b, stats) {
  if (a.other.join("\n") !== b.other.join("\n")) stats.otherCommandLayers++;
  if (a.progress.join("\n") !== b.progress.join("\n")) stats.progressPayloadLayers++;
  stats.maxLayerEChange = Math.max(stats.maxLayerEChange, Math.abs(a.extrusion - b.extrusion) / scale);
  if (a.feeds.length !== b.feeds.length) {
    stats.unequalFeedCounts++;
    return;
  }
  for (let i = 0; i < a.feeds.length; i++) {
    stats.maxFeedChange = Math.max(stats.maxFeedChange, Math.abs(a.feeds[i] - b.feeds[i]) / scale);
  }
}

export function compareMotion(control, native) {
  const stats = {
    layers: 0, controlPoints: 0, nativePoints: 0, unequalCounts: 0,
    maxDistanceMm: 0, maxDistanceLayer: null, maxLengthChangeMm: 0,
    maxLayerEChange: 0, maxFeedChange: 0, unequalFeedCounts: 0,
    otherCommandLayers: 0, progressPayloadLayers: 0,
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
  }
  if (!candidate.next().done) throw Error("extra native layer");
  return stats;
}
