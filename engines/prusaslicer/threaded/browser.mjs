import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "playwright";

const [root] = process.argv.slice(2);
assert.equal(process.argv.length, 3, "expected the locally built probe directory");
const origin = "https://prusa-threaded.invalid";
const names = [
  "probe.mjs", "probe.wasm", "prusa.mjs", "prusa.wasm", "output.mjs", "output.wasm",
  "cgal-rounding.mjs", "cgal-rounding.wasm", "prusa-geometry.mjs", "prusa-geometry.wasm",
];
const assets = new Map(await Promise.all(names.map(async name => [name, await readFile(join(root, name))])));
const nativeGeometry = await readFile(join(root, "prusa-geometry-native.txt"), "utf8");
const hash = bytes => createHash("sha256").update(bytes).digest("hex");

async function runProbe(path) {
  if (!globalThis.crossOriginIsolated || typeof SharedArrayBuffer === "undefined") {
    throw Error("The browser does not provide shared memory");
  }
  const { default: create } = await import(path);
  const messages = [];
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(Error(`${path} never completed`)), 15_000);
    create({
      print: line => messages.push(line),
      printErr: line => messages.push(line),
      onExit(code) {
        clearTimeout(timeout);
        resolve({ code, messages });
      },
      onAbort(reason) {
        clearTimeout(timeout);
        reject(Error(String(reason)));
      },
    }).catch(error => {
      clearTimeout(timeout);
      reject(error);
    });
  });
}

const browser = await chromium.launch();
try {
  const context = await browser.newContext({ offline: true, serviceWorkers: "block" });
  const unexpected = [];
  const headers = {
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Embedder-Policy": "require-corp",
    "Content-Security-Policy": "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'",
  };
  await context.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && route.request().method() === "GET") {
      if (url.pathname === "/" || url.pathname === "/nonisolated") return route.fulfill({
        body: "<!doctype html><title>Disposable native thread probe</title>", contentType: "text/html",
        headers: url.pathname === "/" ? headers : {},
      });
      const bytes = assets.get(url.pathname.slice(1));
      if (bytes) return route.fulfill({
        body: bytes, headers,
        contentType: url.pathname.endsWith(".wasm") ? "application/wasm" : "text/javascript",
      });
    }
    unexpected.push(url.href);
    return route.abort();
  });
  const page = await context.newPage();
  await page.goto(`${origin}/nonisolated`);
  await assert.rejects(page.evaluate(runProbe, "/prusa.mjs"), /does not provide shared memory/);
  for (const [module, evidence] of [
    ["probe.mjs", "oneTBB dispatched two distinct pthreads"],
    ["prusa.mjs", "PrusaSlicer initialized Boost.Thread and oneTBB locales"],
    ["output.mjs", "PrusaSlicer BGCODE round-trip passed bounded write and CRC controls"],
  ]) {
    // Discard the previous test document and its pool before starting the next.
    await page.goto(`${origin}/`);
    const outcome = await page.evaluate(runProbe, `/${module}`);
    assert.equal(outcome.code, 0, outcome.messages.join("\n"));
    assert.ok(outcome.messages.includes(evidence), outcome.messages.join("\n"));
  }

  // The native executable must enclose the exact sum during the build.
  // Here we require the known WASM mismatch, not a crash or timeout.
  await page.goto(`${origin}/`);
  const rounding = await page.evaluate(runProbe, "/cgal-rounding.mjs");
  assert.deepEqual(rounding, { code: 7, messages: ["pinned CGAL: [1, 1]"] });

  await page.goto(`${origin}/`);
  const geometry = await page.evaluate(runProbe, "/prusa-geometry.mjs");
  assert.equal(geometry.code, 0, `geometry probe: ${geometry.messages.join("\n")}`);
  assert.deepEqual(geometry.messages, nativeGeometry.trimEnd().split("\n"));

  assert.deepEqual(unexpected, []);
  console.log(JSON.stringify({
    scope: "prusa-threaded-probe", chromium: browser.version(),
    separatePthreads: true, prusaThreadInitialization: true, crossOriginIsolationRequired: true,
    boundedBgcodeRoundTrip: true,
    cgalDirectedRounding: { native: "encloses-exact-sum", wasm: "known-failure", bounds: [1, 1] },
    prusaTriangulation: {
      wasmRounding: "CGAL_ALWAYS_ROUND_TO_NEAREST",
      matchesNative: true, observations: geometry.messages, nativeDigest: hash(nativeGeometry),
    },
    artifacts: Object.fromEntries([...assets].map(([file, bytes]) => [file, hash(bytes)])),
  }));
} finally {
  await browser.close();
}
