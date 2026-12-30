import assert from "node:assert/strict";

// Pre-seam loops have no distinguished start. Permit a cyclic shift only:
// no reversal, reordering, extra collinear vertices or coordinate tolerance.
function corners(points) {
  assert.equal(points.length, 5);
  assert.deepEqual(points[0], points[4]);
  const ring = points.slice(0, 4);
  let start = 0;
  for (const [i, point] of ring.entries()) {
    assert.equal(point.length, 2);
    assert.ok(point.every(Number.isSafeInteger));
    const [x, y] = point;
    const [a, b] = ring[start];
    if (x < a || (x === a && y < b)) start = i;
  }
  return ring.slice(start).concat(ring.slice(0, start));
}

function comparePath(words, expected, index) {
  const [role, width, height, mm3PerMm, ...xy] = words;
  assert.ok([width, height, mm3PerMm].every(v => Number.isFinite(v) && v > 0));
  assert.deepEqual({ role, width, height, mm3PerMm }, {
    role: expected.role, width: expected.width, height: expected.height, mm3PerMm: expected.mm3PerMm,
  }, `${index}: extrusion attributes`);
  const points = Array.from({ length: 5 }, (_, i) => xy.slice(i * 2, i * 2 + 2));
  assert.deepEqual(corners(points), corners(expected.points), `${index}: centerline (nm)`);
}

export function checkWalls(words, native) {
  assert.equal(native.length, 15);
  let offset = 0;
  for (const [i, loops] of native.entries()) {
    // One inner and one outer except for only_one_wall_top.
    assert.deepEqual(loops.map(loop => loop.role), i === 14 ? [2] : [1, 2]);
    assert.equal(words[offset++], loops.length, `layer ${i}: wall count`);
    for (const [j, loop] of loops.entries()) {
      comparePath(words.slice(offset, offset + 14), loop, `layer ${i} wall ${j}`);
      offset += 14;
    }
  }
  assert.equal(offset, words.length, "unexpected wall data");
}

// LayerRegion stores open point lists for closed polygons, unlike the
// five-point extrusion loops above. Compare the two masks separately.
export function checkDomains(words, native) {
  assert.equal(native.length, 15);
  assert.equal(words.length, 15 * 16);
  let offset = 0;
  for (const [i, layer] of native.entries()) {
    for (const key of ["fill", "noOverlap"]) {
      const expected = layer[key];
      const points = Array.from({ length: 4 }, () => {
        const point = words.slice(offset, offset + 2);
        offset += 2;
        return point;
      });
      assert.deepEqual(corners([...points, points[0]]), corners([...expected, expected[0]]),
        `layer ${i}: ${key} boundary (nm)`);
    }
  }
}
