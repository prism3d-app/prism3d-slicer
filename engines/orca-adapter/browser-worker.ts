import { serve } from "../../families/slic3r/worker";
import { sha256 } from "../../packages/protocol/wire";
import { bind, type Native } from "./port";
import { select, type Pins } from "./selection";

const scratchLimit = 8 * 1024 ** 2;

interface Start {
  pins: Pins;
  index: number;
  wasm: ArrayBuffer;
  catalog: ArrayBuffer;
}

type Load = (options: { wasmBinary: Uint8Array; locateFile: () => string }) => unknown;

async function slice(create: Load, start: Start, data: unknown) {
  const selected = await select(start.pins, start.catalog, start.index);
  const wasmBinary = new Uint8Array(start.wasm);
  if (await sha256(wasmBinary) !== start.pins.wasm) throw Error("Changed Orca module");
  // A verified Blob worker has no relative URL base. Emscripten needs a
  // name even with wasmBinary present, but loads from the supplied bytes.
  const engine = await create({ wasmBinary, locateFile: () => "plate.wasm" }) as Native;
  const { run } = bind(engine, start.index, scratchLimit);
  await serve({ ...selected, run }, data);
}

// Packaged with the pinned generated Emscripten glue, not the replay worker.
export function installOrcaWorker(create: Load) {
  globalThis.onmessage = ({ data: start }: MessageEvent<Start>) => {
    globalThis.onmessage = ({ data }: MessageEvent<unknown>) => {
      globalThis.onmessage = null;
      void slice(create, start, data).catch(reportError);
    };
  };
}
