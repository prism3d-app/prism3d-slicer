import { MAX_CONTROL_BYTES } from "../protocol";
import { reply, SliceError, type Completion, type SliceEvent, type SliceJob, type WorkerRequest } from "./replies";

/** A fresh Worker, or the host's channel to a separately isolated runtime. */
export interface EngineChannel extends EventTarget {
  postMessage(message: { control: string; meshes: ArrayBuffer[] }, transfer: ArrayBuffer[]): void;
  terminate(): void;
}

function dispatch(worker: EngineChannel, job: SliceJob) {
  const { protocol, id, op, recipe, plate, settings, maxOutputBytes } = job;
  const control = JSON.stringify({ protocol, id, op, recipe, plate, settings, maxOutputBytes } satisfies WorkerRequest);
  if (new TextEncoder().encode(control).length > MAX_CONTROL_BYTES) throw new SliceError("worker");
  // Transfer only owned snapshots, in descriptor order. Never detach the editor's buffers.
  const meshes = plate.meshes.map(({ handle }) => job.readMesh(handle).buffer);
  worker.postMessage({ control, meshes }, meshes);
}

export function runWorker(
  worker: EngineChannel, job: SliceJob, signal: AbortSignal, onEvent?: (event: SliceEvent) => void,
) {
  return new Promise<Completion>((resolve, reject) => {
    let closed = false;
    function cleanup() {
      if (closed) return;
      closed = true;
      worker.removeEventListener("error", fail);
      worker.removeEventListener("messageerror", fail);
      worker.removeEventListener("message", receive);
      signal.removeEventListener("abort", stop);
      worker.terminate();
    }
    function end(error: unknown) {
      cleanup();
      reject(error);
    }
    const fail = () => end(new SliceError("worker"));
    const stop = () => end(signal.reason);
    const receive = (message: Event) => {
      if (closed) return;
      try {
        const event = reply("data" in message ? message.data : undefined, job);
        if (event.op !== "complete") return onEvent?.(event);
        cleanup();
        resolve(event);
      } catch (error) {
        end(error);
      }
    };
    if (signal.aborted) return stop();
    worker.addEventListener("error", fail);
    worker.addEventListener("messageerror", fail);
    worker.addEventListener("message", receive);
    signal.addEventListener("abort", stop, { once: true });
    try {
      dispatch(worker, job);
    } catch {
      fail();
    }
  });
}
