import { expect, test } from "bun:test";
import { createClient, SliceError, type EngineSource, type WorkerRequest } from "@prism3d/slicer";
import { MAX_CONTROL_BYTES, PlateError, RecipeError } from "@prism3d/slicer/protocol";
import { engine, fixture, profiles } from "./browser/fixture";

const bytes = new Uint8Array([0, 255, 3, 4]);
const digest = new Bun.CryptoHasher("sha256").update(bytes).digest("hex");
const cancel = (id: string) => JSON.stringify({ id, op: "cancel", protocol: 1 });

function complete(job: WorkerRequest) {
  return {
    id: job.id, protocol: job.protocol, op: "complete",
    result: { recipe: job.recipe, output: { bytes: bytes.length, sha256: digest } },
    estimates: { grams: null, seconds: 0 },
  };
}

// Fault injection at the host worker boundary. The browser test uses actual Workers.
class Adapter extends EventTarget {
  terminated = 0;
  constructor(readonly start: (job: WorkerRequest, self: Adapter) => void) {
    super();
  }

  postMessage({ control }: { control: string }) {
    this.start(JSON.parse(control), this);
  }

  send(control: unknown, output?: unknown) {
    const data = output === undefined ? { control: JSON.stringify(control) } : { control: JSON.stringify(control), output };
    this.dispatchEvent(new MessageEvent("message", { data }));
  }

  terminate() {
    this.terminated++;
  }
}

async function setup(start: Adapter["start"], format = "gcode") {
  const description = engine("triangle", format);
  const f = fixture(description);
  const workers: Adapter[] = [];
  const source: EngineSource = {
    async profiles({ distribution }) { return profiles(distribution.id); },
    async worker() {
      const worker = new Adapter(start);
      workers.push(worker);
      return worker;
    },
  };
  const client = createClient(description, source);
  const checked = await client.request(f.validate(), f.options);
  if (checked.op !== "validate") throw Error("Unexpected response");
  expect(workers).toHaveLength(0);
  return { ...f, client, source, workers, recipe: checked.recipe };
}

test.each(["gcode", "bgcode", "3mf"])("measure exact %s output and release only the owned handle", async (format) => {
  const transfer = bytes.slice().buffer;
  const f = await setup((job, worker) => worker.send(complete(job), transfer), format);
  const done = await f.client.request(f.slice(f.recipe), f.options);
  if (done.op !== "slice") throw Error("Expected an artifact");
  expect(done.result.recipe).toEqual(f.recipe);
  expect(done.result.recipe.selection.format).toBe(format);
  expect(done.result.output).toEqual({ bytes: bytes.length, sha256: digest });
  expect(done.estimates).toEqual({ grams: null, seconds: 0 });
  expect(transfer.byteLength).toBe(0);
  expect(f.workers[0]!.terminated).toBe(1);
  const downloaded = done.file.download();
  done.file.dispose();
  done.file.dispose();
  expect(() => done.file.download()).toThrow("disposed");
  expect(new Uint8Array(await downloaded.arrayBuffer())).toEqual(bytes);
});

test("mismatched pins and malformed controls never call an asset provider", async () => {
  const f = fixture();
  let loads = 0;
  const unexpected = async () => { loads++; throw Error("unexpected load"); };
  const client = createClient(engine("different"), { profiles: unexpected, worker: unexpected });
  await expect(client.request(f.validate(), f.options)).rejects.toThrow(RecipeError);
  await expect(client.request("{}", f.options)).rejects.toThrow(PlateError);
  await expect(client.request(cancel("unknown"))).rejects.toThrow("stale");
  expect(loads).toBe(0);
});

test("report progress and warnings before a terminal engine refusal, never a file", async () => {
  const f = await setup(({ id, protocol }, worker) => {
    worker.send({ protocol, id, op: "progress", percent: 25 });
    worker.send({ protocol, id, op: "warning", code: "thin", message: "Thin surface" });
    worker.send({ protocol, id, op: "failed", code: "empty", message: "No paths" });
  });
  const events: unknown[] = [];
  const rejected = f.client.request(f.slice(f.recipe), { ...f.options, onEvent: (event) => events.push(event) });
  await expect(rejected).rejects.toMatchObject({ reason: "engine", diagnostic: { code: "empty", message: "No paths" } });
  expect(events).toEqual([
    { op: "progress", percent: 25 },
    { op: "warning", code: "thin", message: "Thin surface" },
  ]);
  expect(f.workers[0]!.terminated).toBe(1);
});

test.each(["add", "clear"])("capture meshes before delayed profile loading: %s handles", async (edit) => {
  const f = await setup(() => {});
  const pending = Promise.withResolvers<ReturnType<typeof profiles>>();
  f.source.profiles = () => pending.promise;
  const meshes = new Map(f.options.meshes);
  const validation = f.client.request(f.validate(), { ...f.options, meshes });
  if (edit === "clear") meshes.clear();
  else meshes.set("other", f.mesh);
  f.mesh.fill(0);
  pending.resolve(profiles("triangle"));
  const checked = await validation;
  if (checked.op !== "validate") throw Error("Expected validation");
  expect(checked.recipe).toEqual(f.recipe);
  await expect(f.client.request(f.slice(f.recipe), f.options)).rejects.toThrow("stale-recipe");
  expect(f.workers).toHaveLength(0);
});

test("deleting an unused handle cannot turn an invalid invocation into a slice", async () => {
  const f = await setup((job, worker) => worker.send(complete(job), bytes.slice().buffer));
  let loads = 0;
  f.source.profiles = async () => { loads++; return profiles("triangle"); };
  f.options.meshes.set("unused", f.mesh);
  const pending = f.client.request(f.slice(f.recipe), f.options);
  f.options.meshes.delete("unused");
  await expect(pending).rejects.toThrow("invalid-geometry: unused mesh");
  expect(loads).toBe(0);
  expect(f.workers).toHaveLength(0);
  const retry = await f.client.request(f.slice(f.recipe), f.options);
  if (retry.op !== "slice") throw Error("Expected a successful retry");
  retry.file.dispose();
});

test("access loss after a complete reply still withholds the unverified artifact", async () => {
  const access = new AbortController();
  const f = await setup((job, worker) => {
    worker.send(complete(job), bytes.slice().buffer);
    expect(worker.terminated).toBe(1);
    access.abort();
  });
  const pending = f.client.request(f.slice(f.recipe), { ...f.options, signal: access.signal });
  await expect(pending).rejects.toThrow("cancelled");
  expect(f.workers).toHaveLength(1);
});

test("reject stale ID, protocol and recipe even for byte-identical output", async () => {
  for (const change of [
    (message: ReturnType<typeof complete>) => ({ ...message, id: "yesterday" }),
    (message: ReturnType<typeof complete>) => ({ ...message, protocol: 9 }),
    (message: ReturnType<typeof complete>) => ({
      ...message, result: { ...message.result, recipe: { ...message.result.recipe, plateSha256: "b".repeat(64) } },
    }),
  ]) {
    const f = await setup((job, worker) => worker.send(change(complete(job)), bytes.slice().buffer));
    await expect(f.client.request(f.slice(f.recipe), f.options)).rejects.toThrow(SliceError);
    expect(f.workers[0]!.terminated).toBe(1);
  }
});

test("refuse late, partial, oversized, corrupt and ambiguous transfers", async () => {
  const responses: Adapter["start"][] = [
    (job, worker) => worker.send(complete(job)),
    (job, worker) => worker.send(complete(job), bytes.slice(1).buffer),
    (job, worker) => worker.send(complete(job), bytes.slice().reverse().buffer),
    (job, worker) => worker.send(complete(job), bytes),
    (job, worker) => worker.send(complete(job), new ArrayBuffer(0)),
    (job, worker) => worker.send(complete(job), new ArrayBuffer(job.maxOutputBytes + 1)),
    (job, worker) => worker.send({ ...complete(job), estimates: { seconds: -1, grams: null } }, bytes.slice().buffer),
    (job, worker) => worker.send({ ...complete(job), op: "partial" }, bytes.buffer),
    (job, worker) => worker.send({ id: job.id, op: "progress", protocol: 1, percent: 10 }, bytes.buffer),
    (job, worker) => worker.send({ id: job.id, op: "progress", protocol: 1, percent: 101 }),
    (job, worker) => worker.send({ id: job.id, op: "warning", protocol: 1, code: "code", message: "" }),
    (job, worker) => worker.send({ id: job.id, op: "partial", protocol: 1 }),
    (_, worker) => worker.send("x".repeat(MAX_CONTROL_BYTES)),
    (_, worker) => worker.dispatchEvent(new MessageEvent("message", { data: { control: 1 } })),
  ];
  for (const response of responses) {
    const f = await setup((job, worker) => {
      response(job, worker);
      worker.send(complete(job), bytes.slice().buffer);
    });
    await expect(f.client.request(f.slice(f.recipe), f.options)).rejects.toThrow("invalid-reply");
    expect(f.workers[0]!.terminated).toBe(1);
  }
});

test("cancelling one invocation drops late replies and leaves sibling jobs alone", async () => {
  const running = Promise.withResolvers<WorkerRequest>();
  const f = await setup((job, worker) => {
    if (job.id === "one") running.resolve(job);
    else worker.send(complete(job), bytes.slice().buffer);
  });
  const events: unknown[] = [];
  const pending = f.client.request(f.slice(f.recipe, "one"), { ...f.options, onEvent: e => events.push(e) });
  const first = await running.promise;
  await expect(f.client.request(f.slice(f.recipe, "one"), f.options)).rejects.toThrow("busy");
  const second = f.client.request(f.slice(f.recipe, "two"), f.options);
  expect((await f.client.request(cancel("one"))).op).toBe("cancel");
  await expect(pending).rejects.toThrow("cancelled");
  const retired = f.workers[0]!;
  retired.send({ id: first.id, protocol: 1, op: "progress", percent: 50 });
  retired.send(complete(first), bytes.slice().buffer);
  expect(events).toEqual([]);
  const done = await second;
  if (done.op !== "slice") throw Error("Expected sibling to finish");
  done.file.dispose();
  expect(f.workers.map(w => w.terminated)).toEqual([1, 1]);
  expect(f.mesh.byteLength).toBe(36);
  await expect(f.client.request(cancel("one"))).rejects.toThrow("stale");
});

test("cancellation during load still terminates a late worker without sending inputs", async () => {
  const started = Promise.withResolvers<void>();
  const loading = Promise.withResolvers<Adapter>();
  const f = await setup(() => {});
  f.source.worker = async () => { started.resolve(); return loading.promise; };
  const signal = new AbortController();
  const pending = f.client.request(f.slice(f.recipe), { ...f.options, signal: signal.signal });
  await started.promise;
  signal.abort();
  await expect(pending).rejects.toThrow("cancelled");
  const stopped = Promise.withResolvers<void>();
  let calls = 0;
  const late = new Adapter(() => { calls++; });
  late.terminate = () => stopped.resolve();
  loading.resolve(late);
  await stopped.promise;
  expect(calls).toBe(0);
});

test("deadline covers loading, failed workers and a stalled slice; abort before load reads nothing", async () => {
  const f = await setup(() => {});
  const control = f.slice(f.recipe);
  await expect(f.client.request(control)).rejects.toThrow(TypeError);
  await expect(f.client.request(control, { ...f.options, timeoutMs: 0 })).rejects.toThrow(RangeError);
  await expect(f.client.request(control, { ...f.options, timeoutMs: 100 })).rejects.toThrow("timeout");
  expect(f.workers[0]!.terminated).toBe(1);
  let attempts = 0;
  f.source.profiles = () => { attempts++; return new Promise(() => {}); };
  await expect(f.client.request(control, { ...f.options, signal: AbortSignal.abort() })).rejects.toThrow("cancelled");
  expect(attempts).toBe(0);
  await expect(f.client.request(control, { ...f.options, timeoutMs: 5 })).rejects.toThrow("timeout");
  expect(attempts).toBe(1);
});

test("error, messageerror and dispatch failure terminate the worker", async () => {
  for (const event of ["error", "messageerror", "throw"]) {
    const f = await setup((_, worker) => {
      if (event === "throw") throw Error("dispatch");
      worker.dispatchEvent(new Event(event));
    });
    await expect(f.client.request(f.slice(f.recipe), f.options)).rejects.toThrow("worker");
    expect(f.workers[0]!.terminated).toBe(1);
  }
});
