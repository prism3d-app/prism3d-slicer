import assert from "node:assert/strict";

function checkPath(words, offset, expected, label) {
  const [role, width, height, mm3PerMm, count] = words.slice(offset, offset + 5);
  assert.deepEqual({ role, width, height, mm3PerMm }, {
    role: expected.role, width: expected.width, height: expected.height, mm3PerMm: expected.mm3PerMm,
  }, `${label}: extrusion attributes`);
  assert.ok([width, height, mm3PerMm].every(v => Number.isFinite(v) && v > 0));
  assert.equal(count, expected.points.length, `${label}: vertex count`);
  assert.ok(count >= 2);
  offset += 5;
  for (const [index, point] of expected.points.entries()) {
    const actual = words.slice(offset, offset + 2);
    assert.ok(actual.every(Number.isSafeInteger));
    assert.deepEqual(actual, point, `${label}: vertex ${index} (nm)`);
    offset += 2;
  }
  return offset;
}

export function checkScan(words, { layer, paths }) {
  assert.ok(paths.length > 0 && words.length <= 2048);
  assert.equal(words[0], paths.length, `layer ${layer}: pattern path count`);
  let offset = 1;
  for (const [index, path] of paths.entries()) {
    assert.equal(path.role, layer === 0 ? 7 : 6, `layer ${layer} path ${index}: native role`);
    offset = checkPath(words, offset, path, `layer ${layer} path ${index}`);
  }
  assert.equal(offset, words.length, "extra scan data");
}

export async function compareScan(run, pin, name, { shift, surfaces }, solid) {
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
    checkScan(words, surface);
    const count = surface.paths.reduce((n, path) => n + path.points.length, 0);
    observations.push(`${name} layer ${surface.layer}: ${surface.paths.length} solid pattern paths, ` +
      `${count} vertices and flow match native Print; ${surface.gapEntities} native gap entities excluded`);
  }
  return observations;
}
