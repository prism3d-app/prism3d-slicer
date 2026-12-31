import assert from "node:assert/strict";
import { createHash } from "node:crypto";

// Exercise the packed caller without an engine build. The only permitted
// worker is a synthetic refusal after the wrong-module check.
export async function checkOrcaClient(browser) {
  const origin = "https://orca.invalid";
  const preset = id => ({ id, sha256: "a".repeat(64) });
  const catalog = JSON.stringify({ version: "fixture", targets: [{
    machine: preset("machine"), process: preset("process"), filaments: [preset("PLA")],
    printer: "fixture", nozzleMicrons: 400, tools: 1, bed: "bed", layerHeight: 0.2,
  }] });
  const pins = {
    catalog: createHash("sha256").update(catalog).digest("hex"),
    wasm: "b".repeat(64), worker: "c".repeat(64),
  };
  const page = await browser.newPage({ offline: true });
  const reads = [];
  try {
    await page.route("**/*", route => {
      const url = route.request().url();
      reads.push(url);
      if (url === `${origin}/`) return route.fulfill({ body: '<script type="module" src="/consumer.js"></script>', contentType: "text/html" });
      if (url === `${origin}/consumer.js`) return route.fulfill({ path: "target/sdk-browser/orca/consumer.js" });
      if (url === `${origin}/catalog.json`) return route.fulfill({ body: catalog });
      if (url === `${origin}/plate.wasm`) return route.fulfill({ body: "not the pinned module" });
      return route.abort();
    });
    await page.goto(origin + "/");
    const run = (mode, selected = pins, bulk) => page.evaluate(([pins, mode, bulk]) => window.attempt(pins, {
      name: "fixture", index: 0, points: [0,0,0, 1,0,0, 0,1,0],
      transforms: [[1,0,0,0, 0,1,0,0, 0,0,1,0]], mode, bulk,
    }), [selected, mode, bulk]);
    for (const [mode, reason] of [["unsupported", "unsupported-setting"], ["stale", "stale-recipe"]]) {
      const row = await run(mode);
      assert.equal(row.failure, reason);
      assert.equal(row.budget.timeoutMs, 60_000);
      assert.equal(row.loaded, false);
      assert.equal(row.result, undefined);
    }
    for (const [bulk, timeoutMs] of [["expanded", 900_000], ["workload", 120_000]]) {
      const row = await run("unsupported", pins, bulk);
      assert.equal(row.budget.timeoutMs, timeoutMs);
      assert.equal(row.loaded, false);
    }
    await assert.rejects(run("conformance"), /Changed adapter input/);
    assert.deepEqual(reads, ["/", "/consumer.js", ...Array(5).fill("/catalog.json"), "/plate.wasm"]
      .map(path => origin + path));
    await checkEngineTimeout(page, origin, pins.catalog, run);
    console.log("Packed Orca client: verified refusals and distinguished engine diagnostics from SDK deadlines offline");
  } finally {
    await page.close();
  }
}

async function checkEngineTimeout(page, origin, catalog, run) {
  const worker = `
    onmessage = ({ data }) => {
      if (!data.control) return; // Host initialization is not the slice.
      const { id, protocol } = JSON.parse(data.control);
      postMessage({ control: JSON.stringify({ id, protocol, op: "failed", code: "timeout", message: "Fixture" }) });
    };`;
  await page.route(`${origin}/test.worker.js`, route => route.fulfill({ body: worker, contentType: "text/javascript" }));
  const module = "synthetic module bytes";
  await page.route(`${origin}/plate.wasm`, route => route.fulfill({ body: module }));
  const [row] = await Promise.all([
    run("conformance", {
      catalog, wasm: createHash("sha256").update(module).digest("hex"),
      worker: createHash("sha256").update(worker).digest("hex"),
    }),
    page.waitForEvent("worker").then(channel => channel.waitForEvent("close")),
  ]);
  assert.equal(row.loaded, true);
  assert.equal(page.workers().length, 0);
  assert.equal(row.result, undefined);
  assert.equal(row.sdkReason, "engine");
  assert.equal(row.failure, "timeout");
}
