import type { WorkerReply } from "@prism3d/slicer";
import { unpack } from "../../../families/slic3r/worker";
import { parseControl } from "../../../packages/protocol/request";
import { digest, placedBox, select, type Candidate } from "./sdk-fixture";
import { runSlice, type SliceFactory } from "./slice-runtime.mjs";

function send(reply: WorkerReply, output?: ArrayBuffer) {
  const control = JSON.stringify(reply);
  if (output) self.postMessage({ control, output }, { transfer: [output] });
  else self.postMessage({ control });
}

function fixtureMesh(job: Awaited<ReturnType<typeof unpack>>) {
  const [object] = job.plate.objects;
  const part = object?.parts[0];
  if (job.plate.objects.length !== 1 || object?.parts.length !== 1 || part?.kind !== "solid" ||
      part.material !== 0 || !placedBox.every((value, index) => value === part.transform[index]))
    return;
  return job.readMesh(part.mesh);
}

function warn(logs: string[], base: { protocol: 1; id: string }) {
  for (const message of logs) {
    if (message.includes("Invalid T command (T65535)"))
      send({ ...base, op: "warning", code: "bambu-t65535", message });
    else if (message.startsWith("Unrecognized Bambu "))
      send({ ...base, op: "warning", code: "bambu-unrecognized-preset", message });
    else if (/\bwarn(?:ing)?\b/i.test(message))
      send({ ...base, op: "warning", code: "bambu-warning", message });
  }
}

async function serve({ control, meshes }: { control: string; meshes: unknown }, candidate: Candidate) {
  const raw = parseControl(control);
  if (typeof raw["id"] !== "string") throw Error("Missing Bambu invocation ID");
  const base = { protocol: 1 as const, id: raw["id"] };
  const fail = (code: string, message: string) => send({ ...base, op: "failed", code, message });
  try {
    const job = await unpack(raw, meshes, await select(candidate));
    const mesh = fixtureMesh(job);
    if (!mesh) return fail("unsupported-fixture", "Only the fixed H3C box placement is supported");
    if (!crossOriginIsolated) throw Error("Bambu pthreads require an isolated context");

    const url = new URL("/slice.mjs", location.origin).href;
    const { default: create }: { default: SliceFactory } = await import(url);
    send({ ...base, op: "progress", percent: 0 });
    const { archive, logs } = await runSlice(create, mesh);
    warn(logs, base);
    if (archive.byteLength > job.maxOutputBytes) return fail("limit", "Sliced 3MF exceeds the output budget");
    const pin = { bytes: archive.byteLength, sha256: await digest(archive) };
    send({ ...base, op: "progress", percent: 100 });
    send({
      ...base, op: "complete", result: { recipe: job.recipe, output: pin },
      estimates: { seconds: null, grams: null },
    }, archive.slice().buffer);
  } catch (error) {
    fail("bambu-refused", error instanceof Error ? error.message.slice(0, 1024) : "Bambu refused the job");
  }
}

// The private test host supplies build identities, then the public SDK sends
// exactly one job to this disposable worker.
self.addEventListener("message", ({ data }: MessageEvent<Candidate>) => {
  self.addEventListener("message", event => {
    void serve(event.data, data).catch(error => { setTimeout(() => { throw error; }); });
  }, { once: true });
}, { once: true });
