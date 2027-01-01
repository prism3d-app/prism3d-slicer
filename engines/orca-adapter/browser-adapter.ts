import type { EngineSource } from "@prism3d/slicer";
import type { ResolvedSelection } from "@prism3d/slicer/protocol";
import { requireSelection } from "../../packages/protocol/recipe";
import { sha256 } from "../../packages/protocol/wire";
import { select, type Pins } from "./selection";

const assetLimit = 128 * 1024 ** 2;

function localBase(url: URL) {
  const base = new URL(url.href);
  if (base.origin !== location.origin || !base.pathname.endsWith("/") || base.search || base.hash ||
      base.username || base.password) {
    throw Error("Orca assets require a same-origin directory URL");
  }
  return base;
}

async function readAsset(response: Response, file: string) {
  if (!response.ok || !response.body) throw Error(`Missing Orca asset: ${file}`);
  const reader = response.body.getReader();
  const chunks: Uint8Array<ArrayBuffer>[] = [];
  let size = 0;
  while (true) {
    const { value, done } = await reader.read();
    if (done) return new Blob(chunks).arrayBuffer();
    size += value.byteLength;
    if (size > assetLimit) {
      void reader.cancel().catch(() => {});
      throw Error(`Orca asset exceeds its byte limit: ${file}`);
    }
    chunks.push(value);
  }
}

async function verified(base: URL, file: string, digest: string, signal: AbortSignal) {
  const response = await fetch(new URL(file, base), {
    signal, mode: "same-origin", credentials: "omit", redirect: "error",
  });
  const bytes = await readAsset(response, file);
  if (await sha256(new Uint8Array(bytes)) !== digest) throw Error(`Changed Orca asset: ${file}`);
  signal.throwIfAborted();
  return bytes;
}

function openWorker(script: ArrayBuffer, start: {
  pins: Pins; index: number; catalog: ArrayBuffer; wasm: ArrayBuffer;
}) {
  // Execute the verified copy, not a second fetch by the Worker constructor.
  const url = URL.createObjectURL(new Blob([script], { type: "text/javascript" }));
  try {
    const worker = new Worker(url, { type: "module" });
    try {
      worker.postMessage(start, [start.wasm, start.catalog]);
      return worker;
    } catch (err) {
      worker.terminate();
      throw err;
    }
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** The package generator binds this factory to the repository's reviewed pins. */
export function createOrcaAdapter(pins: Pins) {
  return async function openOrca(base: URL, index: number, signal: AbortSignal) {
    const root = localBase(base);
    const catalogBytes = await verified(root, "catalog.json", pins.catalog, signal);
    const { description, catalog } = await select(pins, catalogBytes, index);
    const expected = structuredClone(description.selection);
    signal.throwIfAborted();

    function authorize(selection: ResolvedSelection, signal: AbortSignal) {
      signal.throwIfAborted();
      requireSelection(selection, expected);
    }

    const source: EngineSource = {
      async profiles(selection, signal) {
        authorize(selection, signal);
        return structuredClone(catalog);
      },
      async worker(selection, signal) {
        authorize(selection, signal);
        const script = await verified(root, "browser.worker.js", pins.worker, signal);
        const wasm = await verified(root, "plate.wasm", pins.wasm, signal);
        return openWorker(script, { pins, index, wasm, catalog: catalogBytes.slice(0) });
      },
    };
    return { description, source };
  };
}
