import assert from "node:assert/strict";
import { runInNewContext } from "node:vm";
import { test } from "bun:test";
import { runWorker } from "./run-worker.mjs";

// Like page.evaluate, run the callback in a separate context. Control
// page time independently of the worker's reported timestamps.
function start(op = "plan_conformance") {
  let worker, deadline, now = 0, terminated = false;
  class Worker {
    postMessage() { worker = this; }
    terminate() { terminated = true; }
  }
  const result = runInNewContext(`(${runWorker})(job)`, {
    Worker, Uint8Array, job: { op, base64: "AQ==" },
    performance: { now: () => now },
    setTimeout: (callback, delay) => {
      assert.equal(deadline, undefined);
      assert.equal(delay, 5000);
      deadline = callback;
    },
    clearTimeout: () => { deadline = undefined; },
  });
  return {
    result,
    send(data) { now += 10; worker.onmessage({ data }); },
    expire() { now = 5000; deadline(); },
    closed() { return terminated && !deadline; },
  };
}

function throughStartup(job) {
  job.send({ phase: "fetch", at: 105 });
  job.send({ phase: "digest", at: 126 });
  job.send({ phase: "compile", at: 128 });
  job.send({ phase: "instantiate", at: 139 });
  job.send({ phase: "execution", at: 142 });
}

test("timings use worker intervals, not message arrival, and don't replace the retry", async () => {
  const job = start();
  throughStartup(job);
  job.send({ phase: "reply", at: 402 });
  job.send(Uint8Array.of(2));
  const { output, timing } = await job.result;
  assert.equal(output, "Ag==");
  assert.deepEqual({ ...timing.ms }, { fetch: 21, digest: 2, compile: 11, instantiate: 3, execution: 260 });
  assert.ok(job.closed());
});

test("deadline survives progress and preserves completed phases while WASM is blocked", async () => {
  const job = start();
  throughStartup(job);
  job.expire();
  await assert.rejects(job.result, error => {
    const prefix = "plan_conformance worker timeout ";
    assert.ok(error.message.startsWith(prefix));
    assert.deepEqual(JSON.parse(error.message.slice(prefix.length)), {
      ms: { fetch: 21, digest: 2, compile: 11, instantiate: 3 },
      phase: "execution", elapsedMs: 5000, sinceMessageMs: 4950,
    });
    return true;
  });
  assert.ok(job.closed());
});

test("worker phase timestamps must be finite and monotone", async () => {
  for (const at of [NaN, Infinity, 17]) {
    const job = start();
    job.send({ phase: "fetch", at: 18 });
    job.send({ phase: "digest", at });
    await assert.rejects(job.result, /invalid worker phase/);
    assert.ok(job.closed());
  }
});

test("fail closed on missing or out-of-order progress, preserve refusals and untimed controls", async () => {
  const early = start();
  early.send(Uint8Array.of(2));
  await assert.rejects(early.result, /missing worker phase/);
  const late = start();
  late.send({ phase: "execution", at: 0 });
  await assert.rejects(late.result, /invalid worker phase/);
  const bad = start();
  bad.send("digest");
  assert.equal((await bad.result).error, "digest");
  const control = start("plan");
  control.send(Uint8Array.of(2));
  assert.equal((await control.result).output, "Ag==");
  for (const job of [early, late, bad, control]) assert.ok(job.closed());
});
