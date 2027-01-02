import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { once } from "node:events";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { join } from "node:path";
import { chromium } from "playwright";

assert.equal(process.argv.length, 3, "expected one built artifact directory");
const root = process.argv[2];
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const files = ["sdk-consumer.js", "sdk.worker.js", "slice-runtime.mjs", "slice.mjs", "slice.wasm"];
const assets = new Map(await Promise.all(files.map(async file => [`/${file}`, await readFile(join(root, file))])));
const profiles = JSON.parse(await readFile(join(root, "profiles.json"), "utf8"));
for (const kind of ["machine", "process", "basic"]) {
  const bytes = await readFile(join(root, "h3c", `${kind}.json`));
  assert.equal(sha(bytes), profiles.targets.H3C[kind].sha256, `changed embedded preset: ${kind}`);
}
const pins = {
  wasm: sha(assets.get("/slice.wasm")), glue: sha(assets.get("/slice.mjs")),
  runtime: sha(assets.get("/slice-runtime.mjs")), worker: sha(assets.get("/sdk.worker.js")),
};

// Nested pthreads fetch their module over loopback. The container has no
// external network and the origin serves only the closed asset list.
const denied = [];
const headers = {
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Embedder-Policy": "require-corp",
  "Content-Security-Policy": "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'",
};
const server = createServer((request, response) => {
  if (request.method === "GET" && request.url === "/") {
    response.writeHead(200, { ...headers, "Content-Type": "text/html" });
    response.end('<!doctype html><script type="module" src="/sdk-consumer.js"></script>');
    return;
  }
  const bytes = request.method === "GET" && assets.get(request.url);
  if (bytes) {
    response.writeHead(200, { ...headers, "Content-Type": request.url.endsWith(".wasm") ? "application/wasm" : "text/javascript" });
    response.end(bytes);
    return;
  }
  if (request.url !== "/favicon.ico") denied.push(request.url);
  response.writeHead(404).end();
});
server.listen(0, "127.0.0.1");
await once(server, "listening");

async function inFreshPage(context, call, args) {
  const page = await context.newPage();
  const diagnostics = [];
  page.on("pageerror", error => diagnostics.push(error.message));
  try {
    await page.goto(`http://127.0.0.1:${server.address().port}/`);
    await page.waitForFunction(() => globalThis.crossOriginIsolated && typeof globalThis.exercise === "function");
    const result = await page.evaluate(call, args);
    assert.deepEqual(diagnostics, [], "unexpected browser errors");
    return result;
  } catch (error) {
    throw Error(`${error.message}\n${[...diagnostics, ...denied].join("\n")}`);
  } finally {
    await page.close();
  }
}

function verifySdk(report) {
  const archive = Buffer.from(report.archive, "base64");
  assert.deepEqual(report.result.output, { bytes: archive.length, sha256: sha(archive) });
  assert.equal(report.bytes, archive.length);
  assert.equal(report.sha256, sha(archive));
  assert.equal(report.result.recipe.selection.build.artifactSha256, pins.wasm);
  assert.equal(report.result.recipe.selection.build.adapterSha256, pins.worker);
  assert.equal(report.result.recipe.selection.format, "3mf");
  assert.equal(report.wrongFormat, "changed-selection");
  assert.equal(report.wrongPlacement, "unsupported-fixture");
  assert.equal(report.wrongMesh, "bambu-refused");
  assert.equal(report.cancelled, "cancelled");
  assert.equal(report.workers, 4);
  assert.ok(report.warnings.some(warning => warning.code === "bambu-t65535"), "missing stock diagnostic");
  assert.ok(report.warnings.some(warning => warning.code === "bambu-unrecognized-preset"), "missing preset diagnostic");
}

let browser;
try {
  browser = await chromium.launch();
  const context = await browser.newContext({ serviceWorkers: "block" });
  const report = await inFreshPage(context, candidate => globalThis.exercise(candidate), { pins, profiles });
  verifySdk(report);
  const gcode = await inFreshPage(context, async () => {
    const [{ default: create }, { runSlice }] = await Promise.all([import("/slice.mjs"), import("/slice-runtime.mjs")]);
    return (await runSlice(create)).gcode.toBase64();
  });
  assert.deepEqual(denied, []);
  for (const warning of report.warnings) console.error(`${warning.code}: ${warning.message}`);
  console.error("Packed Bambu SDK verified: changed format, placement and mesh refused; cancel/retry passed");
  console.log(JSON.stringify({
    chromium: browser.version(), wasmSha256: pins.wasm, archive: report.archive, gcode, transform: report.transform,
    recipe: report.result.recipe, warnings: report.warnings,
  }));
} finally {
  server.close();
  await browser?.close();
}
