import type { WorkerRequest, WorkerReply } from "@prism3d/slicer";

// Test-only host adapter. Report a transformed vertex instead of printing anything.
globalThis.onmessage = async ({ data }: MessageEvent<{ control: string; meshes: ArrayBuffer[] }>) => {
  const { id, protocol, plate, recipe, settings, maxOutputBytes }: WorkerRequest = JSON.parse(data.control);
  const send = (message: WorkerReply) => postMessage({ control: JSON.stringify(message) });
  send({ id, protocol, op: "progress", percent: 10 });
  if (id === "cancel-me" || id === "stalled") return; // Only termination can stop these jobs.
  if (id === "engine-timeout") {
    // The same spelling as an SDK error, but a different source.
    send({ id, protocol, op: "failed", code: "timeout", message: "Fixture engine deadline" });
    return;
  }
  if (id === "failure") {
    send({ id, protocol, op: "failed", code: "no-path", message: "No printable path" });
    return;
  }
  const part = plate.objects[0]!.parts[0]!;
  const x = new DataView(data.meshes[0]!).getFloat32(12, true) + part.transform[3]!;
  const output = new TextEncoder().encode(`; test only: X${x} ${settings.process["quality"]}`);
  if (output.byteLength > maxOutputBytes) throw Error("Test output exceeded its budget");
  send({ id, protocol, op: "warning", code: "fixture", message: "Not printable" });
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", output));
  const sha256 = Array.from(hash, (byte) => byte.toString(16).padStart(2, "0")).join("");
  const complete: WorkerReply = {
    id, protocol, op: "complete", estimates: { seconds: 3, grams: 0.5 },
    result: { recipe, output: { bytes: output.byteLength, sha256 } },
  };
  postMessage({ control: JSON.stringify(complete), output: output.buffer }, { transfer: [output.buffer] });
};
