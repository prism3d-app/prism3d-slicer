import { expect, test } from "bun:test";
import { createHash } from "node:crypto";
import { preparePlate, processLayers } from "./plate.mjs";

// Construct only the synthetic fixture from qualification/snapmaker/prepare.py.
// Keep the Bun tests independent of Python, upstream sources and Docker.
function box(dx) {
  const bytes = new Uint8Array(684);
  const data = new DataView(bytes.buffer);
  data.setUint32(80, 12, true);
  const corners = [[33, 27], [43, 27], [43, 35], [33, 35]];
  const vertices = [0, 3].flatMap(z => corners.map(([x, y]) => [x + dx, y, z]));
  const sides = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]];
  let start = 84;
  for (const [a, b, c, d] of sides) {
    for (const face of [[a, b, c], [a, c, d]]) {
      const coords = face.flatMap(id => vertices[id]);
      coords.forEach((value, i) => data.setFloat32(start + 12 + 4 * i, value, true));
      start += 50;
    }
  }
  return bytes.toBase64();
}

const original = { name: "original", stl: box(0), first: "0.25", step: "0.2" };
const moved = { ...original, name: "moved", stl: box(30) };

test("both raw STLs recover ordered mesh indices and float32 midplanes, not print Zs", async () => {
  // SHA-256 of the 75 little-endian float words in each pinned native input.
  for (const [job, hash] of [
    [original, "9b2e3bb5f59aabe0da90931cb1e6eebb4227f3ac5662b978c70d957620c0b6c7"],
    [moved, "50aaa5154f4d2fc6f8e7346a71078f24c9a78a48d2bc4420b25b8458c4583500"],
  ]) {
    const { input, printZ } = await preparePlate(job);
    expect(createHash("sha256").update(new Float32Array(input)).digest("hex")).toBe(hash);
    expect(input[60]).toBe(0.125);
    expect(input.at(-1)).toBe(Math.fround(2.95));
    expect(printZ).toEqual(Array.from({ length: 15 }, (_, i) => 250_000 + i * 200_000));
  }
});

test("reject changed identity, malformed input and unsupported scheduling before retry", async () => {
  for (const change of [
    { name: "orca" }, { stl: moved.stl }, { stl: original.stl.slice(1) },
    { first: "0.2" }, { step: "0" }, { step: 0.2 },
  ]) {
    await expect(preparePlate({ ...original, ...change })).rejects.toThrow();
  }
  expect((await preparePlate(original)).input).toHaveLength(75);
});

test("process counted contours into signed areas and exact layer comments, never partial output", async () => {
  const { printZ } = await preparePlate(moved);
  // A translated rectangle with a collinear split. No rounding to mm before area.
  const ring = [5, 63000001, 27000000, 67000000, 27000000, 73000000, 27000000,
    73000000, 35000000, 63000001, 35000000];
  const words = printZ.flatMap(() => ring);
  for (const bad of [words.slice(1), words.slice(0, -1), [...words, 0], Array(376).fill(0),
    [3, 0, 0, 0, 1, 1, 0, ...words.slice(ring.length)]]) {
    expect(() => processLayers(bad, printZ)).toThrow();
  }
  const { layers, markers } = processLayers(words, printZ);
  expect(layers).toEqual(printZ.map(zNm => ({ zNm, areaNm2: 79_999_992_000_000 })));
  expect(markers[0]).toBe(";LAYER_CHANGE\n;Z:0.25\n;HEIGHT:0.25\n");
  expect(markers[1]).toBe(";LAYER_CHANGE\n;Z:0.45\n;HEIGHT:0.2\n");
  expect(markers.at(-1)).toBe(";LAYER_CHANGE\n;Z:3.05\n;HEIGHT:0.2\n");
});
