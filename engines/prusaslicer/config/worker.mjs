import measurements from "./measurements.json" with { type: "json" };
import snapshots from "./snapshots.json" with { type: "json" };
import { digest, exercise, verify } from "./verify.mjs";

async function run({ op, bytes, pin }) {
  const settings = await verify(op, bytes, measurements, snapshots);
  if (typeof settings === "string") return settings;
  const payload = await (await fetch("/config.wasm")).arrayBuffer();
  if (await digest(payload) !== pin) return "module";
  const module = await WebAssembly.compile(payload);
  if (WebAssembly.Module.imports(module).length !== 0) return "imports";
  const { exports } = await WebAssembly.instantiate(module, {});
  return exercise(exports, op, settings);
}

self.onmessage = async ({ data }) => {
  self.onmessage = null;
  try {
    const result = await run(data);
    self.postMessage(result, typeof result === "string" ? [] : [result.buffer]);
  } catch {
    self.postMessage("configuration worker failure");
  }
};
