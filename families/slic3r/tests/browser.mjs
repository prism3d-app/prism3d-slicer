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

async function identitySuite(page, loads) {
  const from = loads.length;
  const evidence = await page.evaluate(() => window.identity());
  const { first, second, newBuild, newCatalog } = evidence;
  assert.deepEqual(evidence.displayNames, ["Fixture Slicer", "Fixture Slicer"]);
  const a = first.result.recipe.selection;
  const b = second.result.recipe.selection;
  assert.deepEqual([a.distribution.id, b.distribution.id], ["fixture.default", "fixture.integer"]);
  assert.notEqual(a.build.packageId, b.build.packageId);
  assert.notEqual(a.build.artifactSha256, b.build.artifactSha256);
  assert.equal(a.distribution.release, b.distribution.release);
  assert.equal(a.build.packageVersion, b.build.packageVersion);
  assert.equal(a.profiles.catalogVersion, b.profiles.catalogVersion);
  assert.deepEqual(a.target, b.target);
  const presetNames = ({ machine, process, filaments }) => [machine.id, process.id, ...filaments.map(p => p.id)];
  assert.deepEqual(presetNames(a.profiles), presetNames(b.profiles));
  assert.equal(first.result.recipe.plateSha256, second.result.recipe.plateSha256);
  assert.deepEqual(first.values, [28250, 30250, 200]);
  assert.deepEqual(second.values, [28250, 30250, 125]);

  assert.deepEqual(evidence.reopened, first);
  const changed = { reason: "changed-selection", reads: [] };
  assert.deepEqual(evidence.differentDistribution, changed);
  assert.deepEqual(evidence.foreignCatalog, { reason: "invalid-profile", reads: ["foreign-profiles:fixture.integer"] });
  assert.deepEqual(evidence.unavailable, { reason: "unavailable", reads: ["profiles:fixture.default"] });
  assert.deepEqual(evidence.siblingAlone, second);

  const built = newBuild.result.recipe.selection;
  assert.deepEqual(evidence.differentBuild, changed);
  assert.notEqual(built.build.artifactSha256, a.build.artifactSha256);
  assert.equal(built.build.packageVersion, a.build.packageVersion);
  assert.deepEqual(newBuild.result.recipe, { ...first.result.recipe, selection: { ...a, build: built.build } });
  assert.deepEqual(newBuild.result.output, first.result.output);
  assert.deepEqual(newBuild.values, first.values);

  const profiled = newCatalog.result.recipe.selection;
  assert.deepEqual(evidence.differentCatalog, changed);
  assert.notEqual(profiled.profiles.catalogSha256, built.profiles.catalogSha256);
  assert.notEqual(profiled.profiles.process.sha256, built.profiles.process.sha256);
  assert.equal(profiled.profiles.catalogVersion, built.profiles.catalogVersion);
  assert.deepEqual(presetNames(profiled.profiles), presetNames(built.profiles));
  const { settingsSha256 } = newCatalog.result.recipe;
  assert.notEqual(settingsSha256, newBuild.result.recipe.settingsSha256);
  assert.deepEqual(newCatalog.result.recipe, {
    ...newBuild.result.recipe, settingsSha256, selection: { ...built, profiles: profiled.profiles },
  });
  assert.deepEqual(newCatalog.values, [28250, 30250, 250]);
  assert.deepEqual(evidence.siblingAfter, second);
  assert.deepEqual(loads.slice(from), ["default", "integer", "default", "integer", "rebuilt", "rebuilt", "integer"]);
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
      const wasm = /^\/(default|integer|broken|rebuilt)\.wasm$/.exec(url.pathname);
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
  await identitySuite(page, loads);
  await Promise.all(closed);
  assert.equal(closed.length, 19);
  assert.equal(page.workers().length, 0);
  assert.deepEqual(unexpected, []);
  console.log(`Chromium ${browser.version()}: default and integer ports passed; wrong units detected; exact reopen, pin refusal and sibling independence passed; 19 workers closed`);
} finally {
  await browser.close();
}
