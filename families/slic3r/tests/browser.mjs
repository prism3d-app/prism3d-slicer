import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright";

const root = "https://fixture.invalid";

async function suite(page, variant, loads) {
  const from = loads.length;
  const preflight = await page.evaluate(v => window.preflight(v), variant);
  assert.deepEqual(preflight, {
    features: [],
    failures: ["changed-selection", "invalid-profile", "unsupported-feature", "unsupported-setting"],
  });
  assert.equal(loads.length, from);
  const attempt = mode => page.evaluate(([v, m]) => window.attempt(v, m), [variant, mode]);
  assert.equal((await attempt("small")).failure, "limit");
  const cancelled = await attempt("cancel");
  assert.equal(cancelled.failure, "cancelled");
  assert.deepEqual(cancelled.events.map(e => e.percent), [5, 10, 30]);
  const done = await attempt("normal");
  assert.deepEqual(loads.slice(from), [variant, variant, variant]);
  assert.deepEqual(done.events.filter(e => e.op === "progress").map(e => e.percent), [5, 10, 30, 85, 100]);
  assert.equal(done.events.at(-1).code, "bounds");
  assert.equal(done.recipe.selection.distribution.id, `fixture.${variant}`);
  assert.equal((await attempt("wrong-worker")).failure, "invalid-job");
  return done;
}

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ offline: true });
  const loads = [], closed = [], unexpected = [];
  page.on("worker", worker => closed.push(worker.waitForEvent("close")));
  page.on("pageerror", error => unexpected.push(error.message));
  page.on("websocket", socket => unexpected.push(socket.url()));
  await page.route("**/*", async route => {
    const url = new URL(route.request().url());
    if (url.origin === root && route.request().method() === "GET") {
      if (url.pathname === "/") {
        return route.fulfill({ contentType: "text/html", body: '<script type="module" src="/consumer.js"></script>' });
      }
      const wasm = /^\/(default|integer|broken)\.wasm$/.exec(url.pathname);
      if (wasm) loads.push(wasm[1]);
      if (wasm || ["/consumer.js", "/fixture.worker.js"].includes(url.pathname)) {
        const body = await readFile(`target/slic3r${url.pathname}`);
        return route.fulfill({ body, contentType: wasm ? "application/wasm" : "text/javascript" });
      }
    }
    unexpected.push(url.href);
    return route.abort();
  });
  await page.goto(`${root}/`);
  const results = [];
  for (const variant of ["default", "integer", "broken"]) {
    const done = await suite(page, variant, loads);
    const check = () => assert.deepEqual(done.values, [28250, 30250, variant === "default" ? 200 : 125]);
    if (variant === "broken") {
      assert.deepEqual(done.values, [28, 30, 125]);
      assert.throws(check, assert.AssertionError);
    } else check();
    results.push(done.recipe);
  }
  const [first, second] = results;
  assert.equal(first.plateSha256, second.plateSha256);
  assert.notEqual(first.settingsSha256, second.settingsSha256);
  assert.notEqual(first.selection.build.artifactSha256, second.selection.build.artifactSha256);
  await Promise.all(closed);
  assert.equal(closed.length, 12);
  assert.equal(page.workers().length, 0);
  assert.deepEqual(unexpected, []);
  console.log(`Chromium ${browser.version()}: default and integer ports passed; wrong units detected; 12 workers closed`);
} finally {
  await browser.close();
}
