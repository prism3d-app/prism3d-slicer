// Adapted from Prism3D's e2e/apps/slicer/orca/knurls.ts and
// e2e/slicer-orca-model.ts (Maxwell Burdick, AGPL-3.0-or-later).
import { createHash } from "node:crypto";
import assert from "node:assert/strict";

function knurls(height, copies) {
  const faces = [];
  for (let copy = 0; copy < copies; copy++) {
    const x = 50 + (copy % 3) * 75;
    const y = 50 + Math.floor(copy / 3) * 75;
    const edge = (i, z) => {
      const angle = ((i % 112) * Math.PI * 2) / 112;
      const r = 29 + (i % 2);
      return [x + r * Math.cos(angle), y + r * Math.sin(angle), z];
    };
    for (let i = 0; i < 112; i++) {
      const a = edge(i, 0);
      const b = edge(i + 1, 0);
      const c = edge(i + 1, height);
      const d = edge(i, height);
      faces.push([[x, y, 0], b, a], [a, b, c], [a, c, d], [[x, y, height], d, c]);
    }
  }
  return faces;
}

function box() {
  const vertices = [0, 3].flatMap((z) => [[33, 27, z], [43, 27, z], [43, 35, z], [33, 35, z]]);
  const sides = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]];
  return sides.flatMap(([a, b, c, d]) => [[a, b, c], [a, c, d]]).map((face) => face.map((i) => vertices[i]));
}

// Check the original zero-normal binary STL identity, then send only its
// Float32 positions, as in the app proof. Not a general-purpose STL reader.
export function binaryStl(points) {
  const stl = Buffer.alloc(84 + points.length / 9 * 50);
  stl.writeUInt32LE(points.length / 9, 80);
  for (const [i, value] of points.entries()) {
    stl.writeFloatLE(value, 96 + Math.floor(i / 9) * 50 + (i % 9) * 4);
  }
  return stl;
}

function fixture(faces, sha256) {
  const points = new Float32Array(faces.flat(2));
  assert.equal(createHash("sha256").update(binaryStl(points)).digest("hex"), sha256);
  return points;
}

export function boxFixture() {
  return fixture(box(), "6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3");
}

export function fixtures() {
  return {
    nine: fixture(knurls(140, 9), "3786d02ed6092b6200472e7d1982a3b0c7518da3c318929d00d170f274ab6228"),
    short: fixture(knurls(1, 1), "11331d7b053f434dc63bfe445449ac42dccafc96f7c3a931f30e66de516bff84"),
    box: boxFixture(),
  };
}

export function scaleFixtures() {
  return {
    ...fixtures(),
    pair: fixture(knurls(1, 2), "64ebeccc5c0de06ad521972c808c7342031f07a7c433a048067aad8c56f56648"),
    wide: fixture(knurls(1, 9), "866c4e2c99cb3cff4da554b31315e0219438cae762993ced72e285e4030ee5db"),
    tall: fixture(knurls(20, 1), "8b841cdfc7fa348f24289d141de3bd4746c248478c043bf1db7cc3317ecf0067"),
  };
}

export function phaseFixtures() {
  return {
    ...scaleFixtures(),
    one5: fixture(knurls(5, 1), "9b71b1c41e713bba68e94dfcc5a87da9738fccb8fa445e82feb431c5bdb59428"),
    nine5: fixture(knurls(5, 9), "8e2ce146e8d1bf9c26c14900c8143af44d10c6df99e29221df464f4c9964afc1"),
  };
}

export function reuseFixtures() {
  const meshes = phaseFixtures();
  const moved = meshes.box.map((value, i) => i % 3 === 0 ? value + 30 : value);
  // Same face order and Z as short, but every section has a new outline.
  const taper = meshes.short.map((value, i, points) =>
    i % 3 !== 2 && points[i - i % 3 + 2] === 1 ? 50 + (value - 50) * 0.85 : value);
  assert.equal(createHash("sha256").update(binaryStl(taper)).digest("hex"),
    "5ca2265b41908a7c00447ebac2029312511e85714d0dc88ad4040007f39ad40d");
  return { ...meshes, moved, taper };
}
