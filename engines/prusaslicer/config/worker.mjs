import measurements from "./measurements.json" with { type: "json" };
import snapshots from "./snapshots.json" with { type: "json" };
import { digest, exercise, verify } from "./verify.mjs";

async function run({ op, bytes, pin }) {
  const planning = typeof op === "string";
  if (planning && !/^stock:([0-9]|1[01])$/.test(op)) return "input";
  const code = planning ? Number(op.slice(6)) : op;
  // Codes 6–11 move the box, never change the selected profile.
  const settings = await verify(planning ? code % 6 : code, bytes, measurements, snapshots);
  if (typeof settings === "string") return settings;
  const payload = await (await fetch(planning ? "/plan-stock.wasm" : "/config.wasm")).arrayBuffer();
  if (await digest(payload) !== pin) return "module";
  const module = await WebAssembly.compile(payload);
  if (WebAssembly.Module.imports(module).length !== 0) return "imports";
  const { exports } = await WebAssembly.instantiate(module, {});
  return exercise(exports, code, settings, planning);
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
