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

async function execute(api, input, walls) {
  const plate = Array.isArray(input) ? null : await preparePlate(input);
  const mesh = plate ? plate.input : input;
  if (mesh.length !== 75) return null;
  new Float32Array(api.memory.buffer, api.input(), mesh.length).set(mesh);
  if (walls) return { paths: plan(api, mesh, input) };
  const n = api.slice(mesh.length);
  if (n < 0 || n > 375) throw Error("invalid contour count");
  const words = Array.from(new Int32Array(api.memory.buffer, api.output(), n));
  return plate ? { words, mesh, ...processLayers(words, plate.printZ) } : { words };
}

self.onmessage = async ({ data: { input, pin } }) => {
  try {
    const walls = Object.hasOwn(input, "widths");
    const bytes = await (await fetch(walls ? "/walls.wasm" : "/mesh.wasm")).arrayBuffer();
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
    const result = await execute(api, input, walls);
    postMessage(result ? { ...result, diagnostic } : "input");
  } catch (error) {
    postMessage({ error: String(error) });
  }
};
