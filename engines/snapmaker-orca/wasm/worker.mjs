import { preparePlate, processLayers } from "./plate.mjs";

// No host services. libc initializes its locale against an empty environment.
// Only a bounded diagnostic stream may write to stderr.
const deny = () => { throw Error("unexpected WASI call"); };

function checkImports(module, wasi) {
  for (const { module: namespace, name, kind } of WebAssembly.Module.imports(module)) {
    if (namespace !== "wasi_snapshot_preview1" || !Object.hasOwn(wasi, name) || kind !== "function")
      deny();
  }
}

function plan(api, mesh, { first, step, widths }) {
  if (!Array.isArray(widths) || widths.length !== 5) throw Error("wall settings");
  const count = api.plan(mesh.length, Number(first), Number(step), ...widths.map(Number));
  if (count <= 0 || count > 435) throw Error("wall plan refused");
  return Array.from(new Float64Array(api.memory.buffer, api.walls(), count));
}

function modulePath(input) {
  if (Object.hasOwn(input, "advance")) return "/draw.wasm";
  if (Object.hasOwn(input, "scan")) return "/scan.wasm";
  if (Object.hasOwn(input, "fill")) return "/fill.wasm";
  return Object.hasOwn(input, "widths") ? "/walls.wasm" : "/mesh.wasm";
}

function planRegion(api, mesh, input) {
  if (!Object.hasOwn(input, "fill")) return { paths: plan(api, mesh, input) };
  const settings = input.fill;
  const supported = ["0.42", "15%", "25%"];
  if (!Array.isArray(settings) || settings.length !== supported.length ||
      !supported.every((value, i) => settings[i] === value))
    throw Error("unsupported fill settings");
  const paths = plan(api, mesh, input);
  return { paths, domains: Array.from(new Int32Array(api.memory.buffer, api.domains(), 15 * 16)) };
}

function integerPair(point) {
  return Array.isArray(point) && point.length === 2 && point.every(v => (v | 0) === v);
}

function scanInput({ scan: vertices, layer, shift }) {
  if (!Array.isArray(vertices) || vertices.length < 3 || vertices.length > 32)
    throw Error("scan vertex count");
  if (!vertices.every(integerPair) || !integerPair(shift) || ![0, 14].includes(layer))
    throw Error("scan refused");
  return { xy: vertices.flat(), layer, shift };
}

function scan(api, input) {
  const { xy, layer, shift } = scanInput(input);
  new Int32Array(api.memory.buffer, api.input(), xy.length).set(xy);
  const count = api.scan(layer, xy.length / 2, ...shift);
  if (count <= 0 || count > 2048) throw Error("scan refused");
  return { words: Array.from(new Float64Array(api.memory.buffer, api.output(), count)) };
}

function trace(api, input) {
  if (typeof input.advance !== "boolean") throw Error("invalid draw mode");
  const address = api.draw(Number(input.advance));
  const result = scan(api, input);
  return { ...result, trace: Array.from(new Float64Array(api.memory.buffer, address, 15)) };
}

function contours(api, mesh, plate) {
  const n = api.slice(mesh.length);
  if (n < 0 || n > 375) throw Error("invalid contour count");
  const words = Array.from(new Int32Array(api.memory.buffer, api.output(), n));
  return plate ? { words, mesh, ...processLayers(words, plate.printZ) } : { words };
}

async function execute(api, input, path) {
  if (path === "/draw.wasm") return trace(api, input);
  if (path === "/scan.wasm" || path === "/singleton.wasm") return scan(api, input);
  const plate = Array.isArray(input) ? null : await preparePlate(input);
  const mesh = plate ? plate.input : input;
  if (mesh.length !== 75) return null;
  new Float32Array(api.memory.buffer, api.input(), mesh.length).set(mesh);
  return path === "/mesh.wasm" ? contours(api, mesh, plate) : planRegion(api, mesh, input);
}

self.onmessage = async ({ data: { input, pin, singleton } }) => {
  try {
    const path = singleton ? "/singleton.wasm" : modulePath(input);
    const bytes = await (await fetch(path)).arrayBuffer();
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    if (hash.toHex() !== pin) return postMessage("digest");
    const module = await WebAssembly.compile(bytes);
    const wasi = {
      fd_read: deny, fd_close: deny, fd_seek: deny,
      environ_sizes_get(count, size) {
        const view = new DataView(api.memory.buffer);
        view.setUint32(count, 0, true);
        view.setUint32(size, 0, true);
        return 0;
      },
      environ_get() { return 0; }, // zero entries, no bytes to copy
      fd_write: write,
    };
    checkImports(module, wasi);
    let diagnostic = "", diagnosticBytes = 0;
    const { exports: api } = await WebAssembly.instantiate(module, { wasi_snapshot_preview1: wasi });
    function write(fd, iov, count, written) {
      if (fd !== 2 || count > 16) deny();
      const buffer = api.memory.buffer, view = new DataView(buffer);
      let total = 0;
      for (let i = 0; i < count; ++i, iov += 8) {
        const start = view.getUint32(iov, true), size = view.getUint32(iov + 4, true);
        diagnosticBytes += size;
        if (diagnosticBytes > 4096) deny();
        diagnostic += new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(buffer, start, size));
        total += size;
      }
      view.setUint32(written, total, true);
      return 0;
    }
    api._initialize();
    const result = await execute(api, input, path);
    postMessage(result ? { ...result, diagnostic } : "input");
  } catch (error) {
    postMessage({ error: String(error) });
  }
};
