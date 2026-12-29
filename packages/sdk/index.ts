import type { EngineDescription, PlateInputs, ProfileCatalog, ResolvedSelection } from "../protocol";
import { envelope, metadata, preparePlate } from "../protocol/request";
import { artifact, SliceError, type SliceEvent } from "./replies";
import { runWorker, type EngineChannel } from "./worker";

export { SliceError, type SliceEvent, type WorkerRequest, type WorkerReply } from "./replies";
export type { EngineChannel } from "./worker";

/** Both operations must check current access and honor aborts. Never use package JavaScript. */
export interface EngineSource {
  profiles(selection: ResolvedSelection, signal: AbortSignal): Promise<ProfileCatalog>;
  worker(selection: ResolvedSelection, signal: AbortSignal): Promise<EngineChannel>;
}

export interface JobOptions {
  readonly meshes: PlateInputs["meshes"];
  readonly timeoutMs: number;
  readonly signal?: AbortSignal;
  readonly onEvent?: (event: SliceEvent) => void;
}

type Request = ReturnType<typeof envelope>;
type PlateRequest = Extract<Request, { op: "validate" | "slice" }>;

async function execute(
  engine: EngineDescription, source: EngineSource, request: PlateRequest, options: JobOptions, signal: AbortSignal,
) {
  const job = await preparePlate(request, engine, {
    meshes: options.meshes,
    catalog: async () => {
      const catalog = await source.profiles(request.selected, signal);
      signal.throwIfAborted();
      return catalog;
    },
  });
  signal.throwIfAborted();
  if (job.op !== "slice") return job;
  const worker = await source.worker(job.recipe.selection, signal);
  const completed = await runWorker(worker, job, signal, options.onEvent);
  return artifact(job, completed);
}

/** One client per independently resolved description. No global selection or package cache. */
export function createClient(description: EngineDescription, source: EngineSource) {
  const engine = structuredClone(description);
  const active = new Map<string, AbortController>();

  async function request(control: string, options?: JobOptions) {
    const message = envelope(control, engine.selection);
    const { id, op } = message;
    if (op === "describe") return metadata(message, engine);
    if (op === "cancel") {
      const job = active.get(id);
      if (!job) throw new SliceError("stale");
      job.abort(new SliceError("cancelled"));
      return metadata(message, engine);
    }
    if (!options) throw new TypeError("A plate requires job options");
    if (active.has(id)) throw new SliceError("busy");
    const controller = new AbortController();
    active.set(id, controller);
    try {
      return await bounded(controller, options, () => execute(engine, source, message, options, controller.signal));
    } finally {
      active.delete(id);
    }
  }
  return Object.freeze({ request });
}

// Bound the whole invocation, including asset resolution and digest verification.
async function bounded<T>(controller: AbortController, options: JobOptions, task: () => Promise<T>) {
  const { signal, timeoutMs } = options;
  if (!Number.isSafeInteger(timeoutMs) || timeoutMs <= 0 || timeoutMs > 2_147_483_647) {
    throw new RangeError("Invalid job timeout");
  }
  if (signal?.aborted) throw new SliceError("cancelled");
  const cancel = () => controller.abort(new SliceError("cancelled"));
  const expire = () => controller.abort(new SliceError("timeout"));
  const deadline = performance.now() + timeoutMs;
  const timer = setTimeout(expire, timeoutMs);
  signal?.addEventListener("abort", cancel, { once: true });
  const stopped = new Promise<never>((_, reject) => {
    controller.signal.addEventListener("abort", () => reject(controller.signal.reason), { once: true });
  });
  try {
    const result = await Promise.race([task(), stopped]);
    if (performance.now() >= deadline) expire();
    controller.signal.throwIfAborted();
    return result;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", cancel);
    controller.abort();
  }
}
