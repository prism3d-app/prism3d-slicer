import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium } from "./driver/index.mjs";
import { fixtures } from "./fixtures.mjs";
import { trial } from "./trial.mjs";
import { cancelAt, check, deadlineMs } from "./check.mjs";
import { checkProbe, probeJobs } from "./probe/check.mjs";

const target = process.argv[2];
assert.ok(["browser", "browser-fine", "diagnostic"].includes(target));
const fine = target === "browser-fine";

function record(event, fields = {}) {
  const counter = (name) => Number(readFileSync(`/sys/fs/cgroup/memory.${name}`, "utf8"));
  const currentBytes = counter("current");
  const peakBytes = counter("peak");
  assert.ok(currentBytes > 0 && peakBytes > 0);
  console.log(JSON.stringify({ target, event, ...fields, currentBytes, peakBytes }));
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
    target === "diagnostic" ? readFileSync("probe/worker.mjs", "utf8") : "",
    readFileSync("worker.mjs", "utf8"),
  ].join("\n");
  return page.evaluateHandle(({ source, meshes }) => {
    if (navigator.onLine || crossOriginIsolated) throw new Error("Unexpected browser mode");
    const url = URL.createObjectURL(new Blob([source], { type: "text/javascript" }));
    return { url, meshes };
  }, { source, meshes: fixtures() });
}

async function replay(page) {
  const unexpected = [];
  page.on("pageerror", (error) => unexpected.push(error.message));
  page.on("websocket", (socket) => unexpected.push(socket.url()));
  const session = await setup(page);
  page.on("request", (request) => {
    if (!request.url().startsWith("blob:")) unexpected.push(request.url());
  });
  record("ready", { chromium: browser.version(), architecture: process.arch, deadlineMs });

  async function job(fixture, expected, layers, limits) {
    assert.equal(page.workers().length, 0);
    const start = performance.now();
    const closed = page.waitForEvent("worker").then(async (worker) => {
      await worker.waitForEvent("close", { timeout: deadlineMs + 10_000 });
      return performance.now() - start;
    });
    const [result, closedMs] = await Promise.all([
      page.evaluate(trial, { session, fixture, cancelAt: expected === "cancelled" ? cancelAt : null, deadlineMs, limits }),
      closed,
    ]);
    result.closedMs = closedMs;
    record(fixture, { ...result, limits });
    assert.equal(page.workers().length, 0);
    assert.deepEqual(unexpected, []);
    if (limits) checkProbe(result, expected, layers, limits);
    else check(result, expected, layers);
    return result;
  }

  if (target === "diagnostic") {
    await probeJobs(job);
  } else {
    await job("nine", "deadline");
    await job("box", "returned", fine ? 28 : 15);
    await job("nine", "cancelled");
    await job("box", "returned", fine ? 28 : 15);
    await job("short", "returned", fine ? 9 : 5);
  }
  await session.evaluate(({ url }) => URL.revokeObjectURL(url));
  await page.close();
  record("closed");
}

const browser = await chromium.launch();
try {
  await replay(await browser.newPage());
} finally {
  await browser.close();
}
