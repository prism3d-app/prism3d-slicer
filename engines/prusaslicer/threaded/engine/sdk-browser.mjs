import assert from "node:assert/strict";
import { once } from "node:events";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { join } from "node:path";
import { chromium } from "playwright";

const capture = process.argv[3] === "--comparison-input";
assert.equal(process.argv.length, capture ? 4 : 3, "expected one local artifact directory");
const root = process.argv[2];
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const hostFiles = ["sdk-consumer.js", "sdk.worker.js", "prusa-slicer.mjs", "prusa-slicer.wasm"];
const assets = new Map(await Promise.all(hostFiles.map(async file => [`/${file}`, await readFile(join(root, file))])));
const [stl, vendor] = await Promise.all(["box.stl", "PrusaResearch.ini"].map(file => readFile(join(root, file))));
assets.set("/PrusaResearch.ini", vendor);
assert.equal(sha(stl), "6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3");
const positions = Buffer.concat(Array.from({ length: stl.readUInt32LE(80) }, (_, i) =>
  stl.subarray(96 + i * 50, 132 + i * 50)));
const pins = {
  wasm: sha(assets.get("/prusa-slicer.wasm")),
  glue: sha(assets.get("/prusa-slicer.mjs")),
  worker: sha(assets.get("/sdk.worker.js")),
};

// Nested pthreads load scripts directly over loopback. The replay container
// has no network interface other than loopback and serves only these assets.
const denied = [];
const headers = {
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Embedder-Policy": "require-corp",
  "Content-Security-Policy": "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'",
};
const server = createServer((request, response) => {
  const file = request.url;
  if (request.method === "GET" && file === "/") {
    response.writeHead(200, { ...headers, "Content-Type": "text/html" });
    response.end('<!doctype html><script type="module" src="/sdk-consumer.js"></script>');
    return;
  }
  const bytes = request.method === "GET" && assets.get(file);
  if (bytes) {
    response.writeHead(200, { ...headers, "Content-Type": file.endsWith(".wasm") ? "application/wasm" : "text/javascript" });
    response.end(bytes);
    return;
  }
  // Chromium may ask for a favicon independently of the harness.
  if (file !== "/favicon.ico") denied.push(file);
  response.writeHead(404).end();
});
server.listen(0, "127.0.0.1");
await once(server, "listening");
let browser;

async function inFreshPage(context, call, args) {
  const page = await context.newPage();
  const diagnostics = [];
  page.on("console", message => {
    if (diagnostics.length < 32) diagnostics.push(message.text().slice(0, 300));
  });
  page.on("pageerror", error => {
    if (diagnostics.length < 32) diagnostics.push(error.message.slice(0, 300));
  });
  try {
    await page.goto(`http://127.0.0.1:${server.address().port}/`);
    await page.waitForFunction(() => typeof globalThis.exercise === "function");
    return await page.evaluate(call, args);
  } catch (error) {
    throw Error(`${error.message}\n${[...diagnostics, ...denied].join("\n")}`);
  } finally {
    await page.close();
  }
}

try {
  browser = await chromium.launch();
  const context = await browser.newContext({ serviceWorkers: "block" });
  const settings = await inFreshPage(context, () => globalThis.resolveFixture());
  const run = format => inFreshPage(context, args => globalThis.exercise(...args), [pins, format, settings, [...positions], capture]);
  const ascii = await run("gcode");
  const binary = await run("bgcode");
  assert.deepEqual(ascii.pins, binary.pins);
  const report = { pins: ascii.pins, gcode: ascii.job, bgcode: binary.job };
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
  // Only the parent comparison process reads the bounded raw fixture bytes.
  console.log(JSON.stringify({
    scope: "prusa-mini-packed-sdk", chromium: browser.version(), ...report,
    ...(capture ? { settings } : {}),
  }));
} finally {
  server.close();
  await browser?.close();
}
