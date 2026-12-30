import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium, firefox, webkit } from "./driver/index.mjs";
import { fixtures, phaseFixtures, reuseFixtures, scaleFixtures } from "./fixtures.mjs";
import { trial } from "./trial.mjs";
import { cancelAt, check, deadlineMs } from "./check.mjs";
import { checkProbe, probeJobs } from "./probe/check.mjs";
import { scaleJobs } from "./probe/scale.mjs";
import { phaseJobs } from "./phases/check.mjs";
import { digest, reuseJobs } from "./reuse/check.mjs";
import { fullJobs, fullLimits, inspectOutput } from "./full/check.mjs";
import { exportJobs, exportLimits } from "./export/check.mjs";
import { cpuDelta, historyCosts } from "./history-costs.mjs";

const [target, browserName, suite, arm] = process.argv.slice(2);
const measureCosts = suite === "--history" || suite === "--paths";
const measureExport = suite === "--export" || measureCosts;
const full = suite === "--full" || measureExport;
const ceilings = measureExport ? exportLimits(target) : full ? fullLimits : undefined;
const reuse = suite === "--reuse" || full;
const timed = suite === "--phases" || reuse;
const bounded = suite === "--scale" || timed;
const makeFixtures = reuse ? reuseFixtures : timed ? phaseFixtures : bounded ? scaleFixtures : fixtures;
if (suite === "--paths") {
  assert.ok(["history", "paths"].includes(target));
} else if (suite === "--history") {
  assert.ok(["history-control", "history"].includes(target));
} else if (suite === "--export") {
  assert.ok(["trace", "compact"].includes(target));
} else if (full) {
  assert.equal(target, "full");
  assert.ok(["off", "on"].includes(arm));
} else if (timed) assert.equal(target, reuse ? "reuse" : "timed");
else assert.ok(["browser", "browser-fine", "diagnostic"].includes(target));
const fine = target === "browser-fine";
const browserType = { chromium, firefox, webkit }[browserName];
const identity = { target, browser: browserName, suite: suite || "frozen" };
if (suite === "--full") identity.arm = arm;
const readCgroup = (name) => readFileSync(`/sys/fs/cgroup/${name}`, "utf8").trim();

function report(event, fields) {
  console.log(JSON.stringify({ ...identity, event, ...fields }));
}

function record(event, fields = {}) {
  const currentBytes = Number(readCgroup("memory.current"));
  const peakBytes = Number(readCgroup("memory.peak"));
  assert.ok(currentBytes > 0 && peakBytes > 0);
  const oom = bounded ? Number(/^oom (\d+)$/m.exec(readCgroup("memory.events"))?.[1]) : undefined;
  report(event, { ...fields, currentBytes, peakBytes, oom });
  if (bounded) assert.equal(oom, 0, "Expected a cgroup with no OOM events");
}

function environment() {
  const memoryMax = Number(readCgroup("memory.max"));
  const cpuMax = readCgroup("cpu.max");
  assert.equal(memoryMax, (full ? 5 : 4) * 1024 ** 3, "Unsupported cgroup memory limit");
  const [quota, period] = cpuMax.split(" ").map(Number);
  assert.equal(quota, 2 * period, "Unsupported environment: expected a two-CPU quota");
  return { memoryMax, cpuMax };
}

async function setup(page) {
  // Give the blob a real document origin without running a server.
  const origin = "http://127.0.0.1/";
  await page.route(origin, (route) => route.fulfill({
    contentType: "text/html",
    body: "<!doctype html><title>U1 replay</title>",
    headers: {
      "Content-Security-Policy": "default-src 'none'; script-src 'wasm-unsafe-eval'; worker-src blob:; connect-src 'none'",
    },
  }), { times: 1 });
  await page.goto(origin);
  await page.context().setOffline(true);
  const source = [
    readFileSync(`${target}/browser.mjs`, "utf8"),
    `const encoded = "${readFileSync(`${target}/browser.wasm`, "base64")}";`,
    `const outputCeiling = ${full ? fullLimits.outputLimit : 512 * 1024};`,
    target === "diagnostic" || timed ? readFileSync("probe/worker.mjs", "utf8") : "",
    readFileSync("worker.mjs", "utf8"),
  ].join("\n");
  return page.evaluateHandle(({ source, meshes }) => {
    if (navigator.onLine || crossOriginIsolated) throw new Error("Unsupported browser mode");
    if (typeof Worker !== "function" || typeof WebAssembly !== "object")
      throw new Error("Unsupported browser: Worker or WebAssembly unavailable");
    const url = URL.createObjectURL(new Blob([source], { type: "text/javascript" }));
    return { url, meshes };
  }, { source, meshes: makeFixtures() });
}

async function compareOutput(result, session) {
  if (!result.outputBytes) return;
  if (full) {
    Object.assign(result, await session.evaluate(inspectOutput));
  } else if (reuse) {
    result.digest = digest(result.gcode);
    delete result.gcode;
  }
}

function deadlineFor(fixture, expected) {
  if (!full || fixture !== "nine") return deadlineMs;
  return expected === "returned" || (measureExport && expected !== "cancelled")
    ? fullLimits.deadlineMs : deadlineMs;
}

async function replay(page, session, unexpected) {
  page.on("request", (request) => {
    if (!request.url().startsWith("blob:")) unexpected.push(request.url());
  });

  async function job(fixture, expected, layers, limits) {
    assert.equal(page.workers().length, 0);
    const timeout = deadlineFor(fixture, expected);
    const measureCpu = measureCosts && fixture === "nine" && expected === "returned";
    const cpuStart = measureCpu && readCgroup("cpu.stat");
    const start = performance.now();
    const closed = page.waitForEvent("worker").then(async (worker) => {
      await worker.waitForEvent("close", { timeout: timeout + 10_000 });
      return performance.now() - start;
    });
    const [result, closedMs] = await Promise.all([
      page.evaluate(trial, {
        session, fixture, cancelAt: expected === "cancelled" ? cancelAt : null, deadlineMs: timeout, limits, full,
      }),
      closed,
    ]);
    if (measureCpu) result.cpu = cpuDelta(cpuStart, readCgroup("cpu.stat"));
    result.closedMs = closedMs;
    if (full) result.deadlineMs = timeout;
    await compareOutput(result, session);
    record(fixture, { ...result, expected, limits });
    assert.equal(page.workers().length, 0);
    assert.deepEqual(unexpected, []);
    if (limits) checkProbe(result, expected, layers, limits, ceilings);
    else check(result, expected, layers);
    return result;
  }

  await runJobs(job);
  await session.evaluate(({ url }) => URL.revokeObjectURL(url));
  await page.close();
  record("closed");
}

async function runJobs(job) {
  switch (suite) {
    case "": return frozenJobs(job);
    case "--probe": return probeJobs(job);
    case "--scale": return scaleJobs(job);
    case "--phases": return phaseJobs(job);
    case "--reuse": return reuseJobs(job);
    case "--full": return fullJobs(job, arm === "on");
    case "--paths":
    case "--history": return report("costs", historyCosts(await exportJobs(job, target)));
    case "--export": return exportJobs(job, target);
    default: throw new Error("Unknown replay suite");
  }
}

async function frozenJobs(job) {
  await job("nine", "deadline");
  await job("box", "returned", fine ? 28 : 15);
  await job("nine", "cancelled");
  await job("box", "returned", fine ? 28 : 15);
  await job("short", "returned", fine ? 9 : 5);
}

let browser;
let phase = "setup";
try {
  const bounds = bounded ? environment() : {};
  browser = await browserType.launch();
  const page = await browser.newPage();
  const unexpected = [];
  page.on("pageerror", (error) => unexpected.push(error.message));
  page.on("websocket", (socket) => unexpected.push(socket.url()));
  const session = await setup(page);
  record("ready", { [browserName]: browser.version(), architecture: process.arch, deadlineMs, ...bounds });
  phase = "replay";
  await replay(page, session, unexpected);
} catch (error) {
  report(`${phase}-failed`, { reason: error.message.slice(0, 500) });
  throw error;
} finally {
  await browser?.close();
}
