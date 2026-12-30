// Fixed U1 comparison only. The two closed boxes need neither repair nor
// arrangement. Do not weld arbitrary imports or approximate other profiles.
const fixtures = {
  original: "6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3",
  moved: "e29c854f4635a1cbbf0d3ff630d7562cd2f7919977bb9ffb4113cd2d36cf2437",
};
const nm = 1_000_000;

async function verifiedBox(name, stl) {
  if (typeof name !== "string" || !Object.hasOwn(fixtures, name) || typeof stl !== "string" || stl.length !== 912)
    throw Error("unexpected STL input");
  const bytes = Uint8Array.fromBase64(stl);
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  if (bytes.length !== 684 || hash.toHex() !== fixtures[name]) throw Error("STL digest");
  return new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
}

function indexBox(data) {
  const vertices = [], indices = [];
  const ids = new Map();
  for (let face = 0; face < data.getUint32(80, true); ++face) {
    const triangle = [];
    // Skip the 12-byte normal and two attribute bytes in each 50-byte facet.
    for (let corner = 0; corner < 3; ++corner) {
      const offset = 84 + face * 50 + 12 + corner * 12;
      const point = [0, 4, 8].map(i => data.getFloat32(offset + i, true));
      const key = point.join(",");
      if (!ids.has(key)) {
        ids.set(key, vertices.length);
        vertices.push(point);
      }
      triangle.push(ids.get(key));
    }
    indices.push(triangle);
  }
  return { vertices, indices };
}

export async function preparePlate({ name, stl, first, step }) {
  if (first !== "0.25" || step !== "0.2") throw Error("unsupported layer heights");
  const { vertices, indices } = indexBox(await verifiedBox(name, stl));
  const top = Math.max(...vertices.map(v => v[2])) * nm;
  const planes = [], printZ = [];
  // Fixed first layer, then constant height. Stop at the midpoint, not
  // the upper surface: the final layer prints above this object's top.
  let bottom = 0, height = Number(first) * nm;
  while (bottom + height / 2 < top) {
    planes.push(Math.fround((bottom + height / 2) / nm));
    bottom += height;
    printZ.push(bottom);
    height = Number(step) * nm;
  }
  return { input: [...vertices.flat(), ...indices.flat(), ...planes], printZ };
}

// One solid ring per layer. Translate to the first vertex before taking
// cross products so all integer operations are exact at either placement.
function area(ring) {
  const [x, y] = ring;
  let twice = 0;
  for (let i = 2; i < ring.length - 2; i += 2) {
    twice += (ring[i] - x) * (ring[i + 3] - y) - (ring[i + 1] - y) * (ring[i + 2] - x);
  }
  if (!Number.isSafeInteger(twice) || twice <= 0) throw Error("invalid ring area");
  return twice / 2;
}

function readRing(words, offset) {
  const count = words[offset];
  const end = offset + 1 + 2 * count;
  if (!Number.isInteger(count) || count < 3 || count > 12 || end > words.length)
    throw Error("invalid ring length");
  return words.slice(offset + 1, end);
}

export function processLayers(words, printZ) {
  if (printZ.length !== 15 || words.length > 375) throw Error("layer limits");
  const layers = [], markers = [];
  let offset = 0, previous = 0;
  for (const zNm of printZ) {
    const ring = readRing(words, offset);
    offset += 1 + ring.length;
    layers.push({ zNm, areaNm2: area(ring) });
    markers.push(`;LAYER_CHANGE\n;Z:${zNm / nm}\n;HEIGHT:${(zNm - previous) / nm}\n`);
    previous = zNm;
  }
  if (offset !== words.length) throw Error("extra contour data");
  return { layers, markers };
}
