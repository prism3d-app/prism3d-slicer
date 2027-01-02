import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "playwright";

assert.equal(process.argv.length, 3, "expected the built browser assets");
const root = process.argv[2];
const origin = "https://bambu-stock.invalid";
const modules = new Map(await Promise.all(["slice.mjs", "slice-runtime.mjs", "slice.wasm"].map(async name =>
  [`/${name}`, await readFile(join(root, name))])));
const headers = {
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Embedder-Policy": "require-corp",
  "Content-Security-Policy": "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'",
};

const browser = await chromium.launch();
try {
  const context = await browser.newContext({ offline: true, serviceWorkers: "block" });
  const denied = [];
  await context.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && !url.search && route.request().method() === "GET") {
      if (url.pathname === "/")
        return route.fulfill({ body: "<!doctype html><title>Stock Bambu H3C fixture</title>", headers, contentType: "text/html" });
      const bytes = modules.get(url.pathname);
      if (bytes) return route.fulfill({ body: bytes, headers,
        contentType: url.pathname.endsWith(".wasm") ? "application/wasm" : "text/javascript" });
    }
    denied.push(url.href);
    return route.abort();
  });

  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto(`${origin}/`);
  const result = await page.evaluate(async () => {
    if (!crossOriginIsolated || typeof SharedArrayBuffer === "undefined")
      throw Error("Expected isolated Chromium with pthreads");
    const [{ default: create }, { runSlice }] = await Promise.all([import("/slice.mjs"), import("/slice-runtime.mjs")]);
    const { archive, gcode, logs } = await runSlice(create);
    return { archive: Array.from(archive), gcode: Array.from(gcode), logs };
  });

  assert.deepEqual(denied, [], "unexpected network requests");
  assert.deepEqual(errors, [], "unexpected browser errors");
  for (const line of result.logs) console.error(line);
  console.log(JSON.stringify({
    chromium: browser.version(),
    wasmSha256: createHash("sha256").update(modules.get("/slice.wasm")).digest("hex"),
    archive: Buffer.from(result.archive).toString("base64"),
    gcode: Buffer.from(result.gcode).toString("base64"),
  }));
} finally {
  await browser.close();
}
