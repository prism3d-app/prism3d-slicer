// Local experiment only. Never instantiate package JavaScript or provide
// WASI, a filesystem, callbacks, shared memory or any other imports.
const capacity = 128 * 1024;
const operations = ["slice", "conformance", "encode", "decode", "infill", "infill_conformance", "plan", "plan_conformance"];

function valid(bytes, limit) {
  return Number.isSafeInteger(limit) && limit >= 0 && limit <= capacity &&
    bytes instanceof Uint8Array && bytes.length > 0 && bytes.length <= capacity;
}

async function run({ pin, op, bytes, limit }) {
  const index = operations.indexOf(op);
  if (index === -1 || !valid(bytes, limit)) return "input";
  // The page can still report completed phases while exercise() blocks
  // this event loop. No clock or progress callbacks enter the module.
  function mark(phase) {
    if (op === "plan_conformance") self.postMessage({ phase, at: performance.now() });
  }
  mark("fetch");
  const payload = await (await fetch(op.startsWith("plan") ? "/plan.wasm" : "/probe.wasm")).arrayBuffer();
  mark("digest");
  const digest = await crypto.subtle.digest("SHA-256", payload);
  if (new Uint8Array(digest).toHex() !== pin) return "digest";
  mark("compile");
  const module = await WebAssembly.compile(payload);
  if (WebAssembly.Module.imports(module).length !== 0) return "imports";
  mark("instantiate");
  const { exports: wasm } = await WebAssembly.instantiate(module, {});
  mark("execution");
  const result = exercise(wasm, index, bytes, limit);
  mark("reply");
  return result;
}

function exercise(wasm, index, bytes, limit) {
  wasm._initialize();
  const memory = wasm.memory.buffer;
  if (!(memory instanceof ArrayBuffer) || memory.byteLength !== 16 * 1024 * 1024) throw Error("memory");
  new Uint8Array(memory, wasm.input(), bytes.length).set(bytes);
  const size = wasm.exercise(index, bytes.length, limit);
  if (memory !== wasm.memory.buffer) throw Error("memory growth");
  return readOutput(memory, wasm.output(), size, limit);
}

function readOutput(memory, ptr, size, limit) {
  if (size > limit || (size > 0) !== (ptr !== 0)) throw Error("output");
  if (size === -2) return "limit";
  if (size === -1) return "refused";
  if (size <= 0) throw Error("status");
  return new Uint8Array(memory, ptr, size).slice();
}

self.onmessage = async ({ data }) => {
  self.onmessage = null;
  try {
    const result = await run(data);
    self.postMessage(result, typeof result === "string" ? [] : [result.buffer]);
  } catch (error) {
    self.postMessage(`unexpected ${error}`);
  }
};
