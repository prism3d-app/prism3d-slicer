import { matchesResult, type PreparedRequest, type SliceResult } from "../protocol";
import { parseControl } from "../protocol/request";
import { fields, identifier, record, sha256 } from "../protocol/wire";

export type SliceJob = Extract<PreparedRequest, { op: "slice" }>;

export type SliceEvent =
  | { readonly op: "progress"; readonly percent: number }
  | { readonly op: "warning"; readonly code: string; readonly message: string };

export type WorkerRequest = Omit<SliceJob, "readMesh">;
export type WorkerReply = Pick<SliceJob, "protocol" | "id"> & (
  | SliceEvent
  | { readonly op: "failed"; readonly code: string; readonly message: string }
  | {
    readonly op: "complete";
    readonly result: SliceResult;
    readonly estimates: { readonly grams: number | null; readonly seconds: number | null };
  }
);

export class SliceError extends Error {
  constructor(
    readonly reason: "cancelled" | "timeout" | "busy" | "worker" | "stale" | "invalid-reply" | "disposed" | "engine",
    readonly diagnostic?: { readonly code: string; readonly message: string },
  ) {
    super(reason);
    this.name = "SliceError";
  }
}

function invalid(): never {
  throw new SliceError("invalid-reply");
}

function estimate(value: unknown): number | null {
  if (value === null) return null;
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) invalid();
  return value;
}

function diagnostic(raw: unknown) {
  const { code, message } = fields(raw, "diagnostic", "protocol", "id", "op", "code", "message");
  if (typeof message !== "string" || !message.trim() || message.length > 1024) invalid();
  return { code: identifier(code, "code"), message };
}

// Take ownership before any digest awaits, even for an in-process host channel.
function receiveFile(value: unknown, limit: number) {
  const { output } = fields(value, "transfer", "control", "output");
  if (!(output instanceof ArrayBuffer) || !output.byteLength || output.byteLength > limit) invalid();
  return new Uint8Array(structuredClone(output, { transfer: [output] }));
}

function progress(raw: unknown) {
  const { percent } = fields(raw, "progress", "protocol", "id", "op", "percent");
  if (typeof percent !== "number" || !Number.isFinite(percent) || percent < 0 || percent > 100) invalid();
  return { op: "progress" as const, percent };
}

// A terminal reply is one complete transfer. Never concatenate partial files.
function decode(value: unknown, job: SliceJob) {
  const control = record(value, "reply")["control"];
  if (typeof control !== "string") invalid();
  const raw = parseControl(control);
  if (raw["protocol"] !== job.protocol || raw["id"] !== job.id) throw new SliceError("stale");
  if (raw["op"] === "complete") {
    const { result, estimates } = fields(raw, "complete", "protocol", "id", "op", "result", "estimates");
    const { grams, seconds } = fields(estimates, "estimates", "grams", "seconds");
    return {
      op: "complete" as const, result, bytes: receiveFile(value, job.maxOutputBytes),
      estimates: Object.freeze({ grams: estimate(grams), seconds: estimate(seconds) }),
    };
  }
  fields(value, "reply", "control");
  switch (raw["op"]) {
    case "progress":
      return progress(raw);
    case "warning":
      return { op: "warning" as const, ...diagnostic(raw) };
    case "failed":
      throw new SliceError("engine", diagnostic(raw));
    default:
      invalid();
  }
}

export function reply(value: unknown, job: SliceJob) {
  try {
    return decode(value, job);
  } catch (error) {
    if (error instanceof SliceError) throw error;
    invalid();
  }
}

export type Completion = Extract<ReturnType<typeof reply>, { op: "complete" }>;

/** No URL, worker, job or model is retained by the handle. */
function handle(data: Uint8Array<ArrayBuffer>) {
  let bytes: Uint8Array<ArrayBuffer> | undefined = data;
  return Object.freeze({
    download(): Blob {
      if (!bytes) throw new SliceError("disposed");
      return new Blob([bytes], { type: "application/octet-stream" });
    },
    dispose() {
      bytes = undefined;
    },
  });
}

export async function artifact(job: SliceJob, completed: Completion) {
  const { bytes, result, estimates } = completed;
  const output = Object.freeze({ bytes: bytes.byteLength, sha256: await sha256(bytes) });
  if (!matchesResult(result, job.recipe, output)) invalid();
  const identity: SliceResult = Object.freeze({ recipe: job.recipe, output });
  return Object.freeze({
    protocol: job.protocol, id: job.id, op: job.op, result: identity, estimates, file: handle(bytes),
  });
}
