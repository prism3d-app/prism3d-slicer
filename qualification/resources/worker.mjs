// Appended to the verified Emscripten module with its own encoded Wasm.
// Adapted from Prism3D's engine.worker.ts (Maxwell Burdick, AGPL-3.0-or-later).
function validMesh(points) {
  return points instanceof Float32Array &&
    points.length > 0 && points.length % 9 === 0 &&
    points.length <= 20_000 * 9 && points.every((n) => Math.abs(n) <= 271);
}

async function run({ points, limits }) {
  if (!validMesh(points)) throw new Error("Invalid proof fixture");
  const start = performance.now();
  const binary = atob(encoded);
  const wasmBinary = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) wasmBinary[i] = binary.charCodeAt(i);
  const engine = await Module({ wasmBinary, locateFile: () => "browser.wasm" });
  engine.HEAPU8.set(new Uint8Array(points.buffer, points.byteOffset, points.byteLength), engine._mesh());
  const ready = performance.now();
  postMessage({ ready, loadMs: ready - start, initialHeapBytes: engine.HEAPU8.byteLength });

  // All builds post numeric progress from inside this synchronous call.
  const sliceStart = performance.now();
  const triangles = points.length / 9;
  const result = limits
    ? probe(engine, triangles, limits, outputCeiling)
    : { length: engine._slice(triangles) };
  deliver(engine, result, performance.now() - sliceStart);
}

function deliver(engine, { length, evidence, outcome }, sliceMs) {
  const stats = { sliceMs, heapBytes: engine.HEAPU8.byteLength, evidence };
  if (outcome && outcome !== "returned") return postMessage({ ...stats, outcome });
  if (length <= 0 || length > outputCeiling) return postMessage({ ...stats, outcome: "failed" });
  // A wasm32 pointer above 2 GiB comes back as a signed i32.
  const offset = engine._gcode() >>> 0;
  const bytes = engine.HEAPU8.slice(offset, offset + length);
  if (bytes.length !== length) throw new Error("Short output");
  postMessage({ ...stats, outcome: "returned", output: bytes.buffer }, [bytes.buffer]);
}

self.addEventListener("message", ({ data }) => {
  run(data).catch(() => postMessage({ outcome: "unavailable" }));
}, { once: true });
