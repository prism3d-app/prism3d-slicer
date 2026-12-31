// Order-independent XY comparison for the fixed U1 diagnostic only.
// This is numerical resolution for the distance search, not a print tolerance.
const resolutionMm = 0.0005;

function distance(p, { a, b }) {
  const dx = b.x - a.x, dy = b.y - a.y;
  const t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / (dx * dx + dy * dy);
  if (t <= 0) return Math.hypot(p.x - a.x, p.y - a.y);
  if (t >= 1) return Math.hypot(p.x - b.x, p.y - b.y);
  return Math.hypot(p.x - a.x - t * dx, p.y - a.y - t * dy);
}

// Consecutive strokes are usually close together. Bound contiguous groups
// hierarchically so nearest queries need not scan a whole plate or sort it.
function tree(segments, start, end) {
  if (end - start === 1) {
    const segment = segments[start], { a, b } = segment;
    return {
      segment, x0: Math.min(a.x, b.x), x1: Math.max(a.x, b.x),
      y0: Math.min(a.y, b.y), y1: Math.max(a.y, b.y),
    };
  }
  const mid = Math.floor((start + end) / 2);
  const left = tree(segments, start, mid), right = tree(segments, mid, end);
  return {
    left, right, x0: Math.min(left.x0, right.x0), x1: Math.max(left.x1, right.x1),
    y0: Math.min(left.y0, right.y0), y1: Math.max(left.y1, right.y1),
  };
}

function boxDistance(p, box) {
  const dx = Math.max(box.x0 - p.x, 0, p.x - box.x1);
  const dy = Math.max(box.y0 - p.y, 0, p.y - box.y1);
  return dx * dx + dy * dy;
}

function search(p, node, best) {
  if (node.segment) {
    const d = distance(p, node.segment);
    if (d < best.mm) {
      best.mm = d;
      best.segment = node.segment;
    }
    return;
  }
  const left = boxDistance(p, node.left), right = boxDistance(p, node.right);
  if (Math.min(left, right) >= best.mm ** 2) return;
  search(p, left <= right ? node.left : node.right, best);
  if (Math.max(left, right) < best.mm ** 2) search(p, left <= right ? node.right : node.left, best);
}

function sample(p, { index, bounds, source }, role) {
  const best = { mm: Infinity };
  search(p, index, best);
  if (best.mm > bounds.lower) {
    bounds.lower = best.mm;
    // A tie may have more than one nearest role. Keep just the first
    // witness, never the command, coordinates or user-provided labels.
    bounds.witness = { source, role, nearestRole: best.segment.role };
  }
  return best.segment;
}

// Sampled nearest distances give a lower bound. Distance to ONE fixed
// target segment is convex along a source segment, so its larger endpoint
// distance bounds the entire interval from above, even across a gap.
function cover(a, b, query, role, depth) {
  const { bounds } = query;
  const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  const nearest = sample(mid, query, role);
  const upper = Math.max(distance(a, nearest), distance(b, nearest));
  if (upper <= bounds.lower + resolutionMm) {
    bounds.upper = Math.max(bounds.upper, upper, bounds.lower);
    return;
  }
  if (depth === 0) throw Error("unresolved extrusion distance");
  cover(a, mid, query, role, depth - 1);
  cover(mid, b, query, role, depth - 1);
}

function directed(segments, target, bounds, source) {
  const query = { source, bounds, index: null };
  for (const [i, { a, b, role }] of segments.entries()) {
    const same = target[i];
    // Exact matches cannot increase this direction's maximum. Keep the
    // matched segment in the target for queries from neighbouring strokes.
    if (same && a.x === same.a.x && a.y === same.a.y && b.x === same.b.x && b.y === same.b.y) continue;
    query.index ??= tree(target, 0, target.length);
    sample(a, query, role);
    sample(b, query, role);
    cover(a, b, query, role, 32);
  }
}

export function coverage(a, b) {
  const bounds = { lower: 0, upper: 0, witness: null };
  if (!a.length && !b.length) return bounds;
  if (!a.length || !b.length) throw Error("one-sided extrusion coverage");
  directed(a, b, bounds, "sdk");
  directed(b, a, bounds, "native");
  return bounds;
}
