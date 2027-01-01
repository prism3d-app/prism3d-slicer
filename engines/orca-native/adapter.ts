import { readFile } from "node:fs/promises";
import { SliceError, type EngineChannel, type EngineSource, type WorkerReply } from "@prism3d/slicer";
import type { EngineDescription, ProfileCatalog } from "@prism3d/slicer/protocol";
import { requireSelection } from "../../packages/protocol/recipe";
import { contentDigest, sha256 } from "../../packages/protocol/wire";
import { checkHost, CleanupError, runContainer } from "./process";
import { outputLimit, readProbe, readReceipt } from "./receipt";
import { prepareSolid } from "./solid";

type Selected = { description: EngineDescription; catalog: ProfileCatalog };
type Pin = ReturnType<typeof readProbe>;
type Request = Parameters<EngineChannel["postMessage"]>[0];

function selection(pin: Pin, image: string, arch: string, adapterSha256: string): Selected {
  const distribution = {
    id: "orca", repository: "https://github.com/OrcaSlicer/OrcaSlicer",
    release: "2.5.5", commit: "3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a",
  };
  const bed = "High Temp Plate";
  const profiles = {
    distributionId: distribution.id, catalogVersion: distribution.release, catalogSha256: pin.catalogSha256,
    machine: pin.machine, process: pin.process, filaments: [pin.filament],
  };
  return {
    catalog: {
      distributionId: distribution.id, catalogSha256: pin.catalogSha256,
      presets: [
        { ...pin.machine, scope: "machine", values: { curr_bed_type: bed } },
        { ...pin.process, scope: "process", values: { layer_height: 0.2 } },
        { ...pin.filament, scope: "filament", values: {} },
      ],
    },
    description: {
      selection: {
        protocol: 1, distribution, profiles, format: "gcode",
        target: { printer: "Generic Marlin Printer", nozzleMicrons: 400 },
        build: {
          packageId: "orca.native", packageVersion: "0.1.0", runtime: `linux-${arch}-oci`,
          manifestSha256: image.slice(7), adapterSha256, artifactSha256: pin.executableSha256,
        },
      },
      features: [], tools: 1, maxInputBytes: 4096 * 36, maxOutputBytes: outputLimit,
      settings: [
        { scope: "machine", key: "curr_bed_type", type: "choice", choices: [bed] },
        { scope: "process", key: "layer_height", type: "number", min: 0.2, max: 0.2, unit: "mm" },
      ],
    },
  };
}

class NativeChannel extends EventTarget implements EngineChannel {
  #controller = new AbortController();
  #served = false;
  #cleanupFailure: CleanupError | undefined;
  constructor(private readonly image: string, private readonly selected: Selected,
    private readonly release: (failure?: CleanupError) => void) {
    super();
  }

  postMessage(message: Request) {
    if (this.#served || this.#controller.signal.aborted) throw Error("Native channel is one-shot");
    this.#served = true;
    void this.#slice(message).catch(() => {
      if (!this.#controller.signal.aborted) this.dispatchEvent(new Event("error"));
    }).finally(() => this.release(this.#cleanupFailure));
  }

  terminate() {
    this.#controller.abort();
    if (!this.#served) {
      this.#served = true;
      this.release();
    }
  }

  #send(reply: WorkerReply, output?: ArrayBuffer) {
    if (this.#controller.signal.aborted) return;
    const control = JSON.stringify(reply);
    this.dispatchEvent(new MessageEvent("message", { data: output ? { control, output } : { control } }));
  }

  async #slice(message: Request) {
    let prepared;
    try {
      prepared = await prepareSolid(message, this.selected);
    } catch {
      const { id } = JSON.parse(message.control) as { id: string };
      this.#send({ protocol: 1, id, op: "failed", code: "unsupported", message: "Native Orca rejected the solid" });
      return;
    }
    const { protocol, id, recipe } = prepared.job;
    const header = { protocol, id };
    const signal = this.#controller.signal;
    let receipt;
    try {
      receipt = readReceipt(await runContainer(this.image, "slice", prepared.stl, signal, () =>
        this.#send({ ...header, op: "progress", percent: 5 })));
    } catch (error) {
      if (error instanceof CleanupError) this.#cleanupFailure = error;
      this.#send({ ...header, op: "failed", code: "native", message: "Native Orca did not return a complete result" });
      return;
    }
    const { output, estimates, warnings } = receipt;
    const identity = { bytes: output.length, sha256: await sha256(output) };
    for (const { code, message } of warnings) this.#send({ ...header, code, message, op: "warning" });
    this.#send({ ...header, op: "progress", percent: 100 });
    this.#send({ ...header, op: "complete", estimates, result: { recipe, output: identity } }, output.buffer);
  }
}

/** Use only an image ID obtained from the trusted local build, never from a plate. */
export async function openNativeOrca(image: string, signal: AbortSignal) {
  signal.throwIfAborted();
  const arch = await checkHost(image);
  const probe = await runContainer(image, "probe", undefined, AbortSignal.any([signal, AbortSignal.timeout(15_000)]));
  const pin = readProbe(probe, arch);
  const host = await sha256(await readFile(new URL(import.meta.url)));
  const adapter = await contentDigest({ host, executor: pin.adapterSha256 });
  const selected = selection(pin, image, arch, adapter);
  signal.throwIfAborted();
  let active: Promise<void> | undefined;
  let cleanupFailure: CleanupError | undefined;
  function verifyCleanup() {
    if (cleanupFailure) throw cleanupFailure;
  }
  const source: EngineSource = {
    async profiles(selection, signal) {
      signal.throwIfAborted();
      requireSelection(selection, selected.description.selection);
      return structuredClone(selected.catalog);
    },
    async worker(selection, signal) {
      signal.throwIfAborted();
      requireSelection(selection, selected.description.selection);
      verifyCleanup();
      if (active) throw new SliceError("busy");
      const { promise, resolve } = Promise.withResolvers<void>();
      active = promise;
      return new NativeChannel(image, selected, failure => {
        cleanupFailure = failure;
        active = undefined;
        resolve();
      });
    },
  };
  return {
    description: structuredClone(selected.description), source,
    async idle() { await active; verifyCleanup(); },
  };
}
