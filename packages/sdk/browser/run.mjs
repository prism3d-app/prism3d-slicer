import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright";
import { checkOrcaClient } from "../../../engines/orca-adapter/packed.mjs";

// Intercept the three local assets. No HTTP server, application or package registry.
const origin = "https://consumer.invalid";
const files = new Map([
  ["/", "packages/sdk/browser/index.html"],
  ["/consumer.js", "target/sdk-browser/consumer.js"],
  ["/triangle.worker.js", "target/sdk-browser/triangle.worker.js"],
]);
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ offline: true, acceptDownloads: true });
  const unexpected = [];
  const closed = [];
  page.on("worker", worker => closed.push(worker.waitForEvent("close")));
  page.on("websocket", socket => unexpected.push(socket.url()));
  page.on("pageerror", error => unexpected.push(error.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    const path = url.origin === origin && files.get(url.pathname);
    if (path && route.request().method() === "GET") return route.fulfill({ path });
    unexpected.push(url.href);
    return route.abort();
  });
  await page.goto(`${origin}/`);
  const [download, check] = await Promise.all([
    page.waitForEvent("download"), page.evaluate(() => window.exercise()),
  ]);
  await Promise.all(closed);
  assert.equal(closed.length, 5);
  assert.equal(page.workers().length, 0);
  assert.deepEqual(check.discovered, ["triangle", "other"]);
  assert.deepEqual(check.discoveryLoads, []);
  assert.deepEqual(check.validationLoads, ["profiles:triangle", "profiles:triangle"]);
  assert.deepEqual(check.loads, [
    ...check.validationLoads,
    ...Array(5).fill(["profiles:triangle", "worker:triangle"]).flat(),
  ]);
  assert.equal(check.refusal, "invalid-setting");
  assert.deepEqual(check.failures, [
    { reason: "cancelled", code: null, progress: [10] },
    { reason: "engine", code: "no-path", progress: [10] },
    { reason: "engine", code: "timeout", progress: [10] },
    { reason: "timeout", code: null, progress: [10] },
  ]);
  assert.deepEqual(check.events, [
    { op: "progress", percent: 10 },
    { op: "warning", code: "fixture", message: "Not printable" },
  ]);
  assert.deepEqual(check.estimates, { seconds: 3, grams: 0.5 });
  assert.equal(check.inputX, 1);
  assert.ok(check.disposed && check.sameRecipe);
  const bytes = await readFile(await download.path());
  assert.equal(bytes.toString(), "; test only: X31 fine");
  assert.deepEqual(check.output, { bytes: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex") });
  assert.deepEqual(unexpected, []);
  console.log(`Chromium ${browser.version()}: offline discovery, refusal, cancellation, SDK timeout, recovery and download passed`);
  await checkOrcaClient(browser);
} finally {
  await browser.close();
}
