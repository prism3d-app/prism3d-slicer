// Compiled into this offline comparison host, never loaded from an engine package.
import create from "../../target/orca-adapter/plate.mjs";
import { serve, type Port } from "../../families/slic3r/worker";
import { sha256 } from "../../packages/protocol/wire";
import { bind, type Native } from "./port";
import { select, type Pins } from "./selection";

interface Start {
  pins: Pins;
  index: number;
  limit: number;
  catalog: ArrayBuffer;
  wasm: ArrayBuffer;
  evidence: MessagePort;
  conformance: boolean;
}

async function load(start: Start): Promise<Port> {
  const { pins, index, catalog, wasm, limit } = start;
  const selected = await select(pins, catalog, index, limit);
  if (await sha256(new Uint8Array(wasm)) !== pins.wasm) throw Error("Unexpected WASM");
  const engine = await create({ wasmBinary: new Uint8Array(wasm) }) as Native;
  const { run, scratch } = bind(engine, index);
  return {
    ...selected,
    run(job, emit) {
      const result = run(job, emit);
      // Private test evidence, not part of the SDK contract. No user models.
      if ("bytes" in result) {
        const settings = engine.UTF8ToString(engine._settings());
        const metrics = { settings, scratchBytes: scratch.scratchBytes, capacity: engine.HEAPU8.byteLength };
        const bytes = start.conformance ? result.bytes.slice() : result.bytes;
        const conformance = start.conformance ? engine._conformance() : null;
        start.evidence.postMessage({ ...metrics, conformance, refusedGrowth: scratch.refusedGrowth });
        return { ...result, bytes };
      }
      return result;
    },
  };
}

globalThis.onmessage = ({ data }: MessageEvent<Start>) => {
  const port = load(data);
  globalThis.onmessage = async (event: MessageEvent<unknown>) => {
    globalThis.onmessage = null;
    await serve(await port, event.data);
  };
};
