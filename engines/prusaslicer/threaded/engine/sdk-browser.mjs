import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "playwright";

assert.equal(process.argv.length, 3, "expected one local artifact directory");
const root = process.argv[2];
const origin = "https://prusa-sdk.invalid";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const hostFiles = ["sdk-consumer.js", "sdk.worker.js", "prusa-slicer.mjs", "prusa-slicer.wasm"];
const assets = new Map(await Promise.all(hostFiles.map(async file => [`/${file}`, await readFile(join(root, file))])));
const [stl, vendor] = await Promise.all(["box.stl", "PrusaResearch.ini"].map(file => readFile(join(root, file))));
assert.equal(sha(stl), "6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3");
const positions = Buffer.concat(Array.from({ length: stl.readUInt32LE(80) }, (_, i) =>
  stl.subarray(96 + i * 50, 132 + i * 50)));
const pins = {
  wasm: sha(assets.get("/prusa-slicer.wasm")),
  glue: sha(assets.get("/prusa-slicer.mjs")),
  worker: sha(assets.get("/sdk.worker.js")),
};

const browser = await chromium.launch();
try {
  const context = await browser.newContext({ offline: true, serviceWorkers: "block" });
  const denied = [];
  const headers = {
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Embedder-Policy": "require-corp",
    "Content-Security-Policy": "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'",
  };
  await context.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && route.request().method() === "GET") {
      if (url.pathname === "/") return route.fulfill({
        body: '<!doctype html><script type="module" src="/sdk-consumer.js"></script>', headers, contentType: "text/html",
      });
      const bytes = assets.get(url.pathname);
      if (bytes) return route.fulfill({
        body: bytes, headers, contentType: url.pathname.endsWith(".wasm") ? "application/wasm" : "text/javascript",
      });
    }
    denied.push(url.href);
    return route.abort();
  });
  const page = await context.newPage();
  await page.goto(`${origin}/`);
  await page.waitForFunction(() => typeof globalThis.exercise === "function");
  const report = await page.evaluate(
    args => globalThis.exercise(...args), [pins, [...vendor], [...positions]],
  );
  for (const [format, job] of Object.entries({ gcode: report.gcode, bgcode: report.bgcode })) {
    assert.equal(job.result.recipe.selection.format, format);
    assert.equal(job.result.recipe.selection.build.artifactSha256, pins.wasm);
    assert.equal(job.cancelled, "cancelled");
    assert.equal(job.wrongFormat, "changed-selection");
    assert.equal(job.workers, 2);
    assert.deepEqual(job.result.output, { bytes: job.bytes, sha256: job.sha256 });
  }
  assert.equal(report.gcode.ascii.layers, 15);
  assert.equal(report.gcode.ascii.extrusion, true);
  assert.equal(report.gcode.estimates.seconds, 168);
  assert.equal(report.bgcode.magic, "GCDE");
  assert.deepEqual(denied, []);
  console.log(JSON.stringify({ scope: "prusa-mini-packed-sdk", chromium: browser.version(), ...report }));
} finally {
  await browser.close();
}
