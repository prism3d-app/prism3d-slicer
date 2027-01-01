import type { WorkerReply } from "@prism3d/slicer";

export const outputLimit = 512 * 1024;
const digest = /^[a-f0-9]{64}$/;
type Complete = Extract<WorkerReply, { op: "complete" }>;
type Warning = Pick<Extract<WorkerReply, { op: "warning" }>, "code" | "message">;
type Profile = { id: string; sha256: string };

function estimate(value: number | null) {
  return value === null || (typeof value === "number" && Number.isFinite(value) && value >= 0);
}

function warning({ code, message }: Warning) {
  return typeof code === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(code) &&
    typeof message === "string" && !!message.trim() && message.length <= 1024;
}

function readHeader(json: string) {
  const data = JSON.parse(json) as {
    warnings: Warning[]; estimates: Complete["estimates"];
  };
  if (!Array.isArray(data.warnings) || data.warnings.length > 16 || !data.warnings.every(warning) ||
      !estimate(data.estimates.grams) || !estimate(data.estimates.seconds)) throw Error("Invalid Orca receipt");
  return data;
}

export function readReceipt(bytes: Buffer) {
  if (bytes.length <= 4) throw Error("Truncated Orca response");
  const length = bytes.readUInt32LE(0), start = 4 + length;
  if (length < 2 || length > 16 * 1024 || start >= bytes.length || bytes.length - start > outputLimit) {
    throw Error("Orca response is outside its bounds");
  }
  return { ...readHeader(bytes.toString("utf8", 4, start)), output: new Uint8Array(bytes.subarray(start)) };
}

type Probe = Record<"executableSha256" | "adapterSha256" | "catalogSha256", string> &
  Record<"machine" | "process" | "filament", Profile>;

const executables = {
  amd64: "5f27be4dc9acec221933c8b96061164b14c60a9b440fcc8bbe9083db90bd82c4",
  arm64: "f75199256a7be00bd3c318b6fac80d44294090ea818058b5378b1f46c183a74d",
};

export function readProbe(bytes: Buffer, arch: keyof typeof executables): Probe {
  if (bytes.length > 16 * 1024) throw Error("Oversized Orca probe");
  const data = JSON.parse(bytes.toString("utf8")) as Probe;
  if (data.executableSha256 !== executables[arch] || !digest.test(data.adapterSha256) ||
      !digest.test(data.catalogSha256)) throw Error("Unexpected native Orca pin");
  for (const [scope, id] of [
    ["machine", "MyMarlin 0.4 nozzle"], ["process", "0.20mm Standard @MyMarlin"],
    ["filament", "Generic PLA @System"],
  ] as const) {
    if (data[scope].id !== id || !digest.test(data[scope].sha256)) throw Error("Unexpected native Orca preset");
  }
  return data;
}
