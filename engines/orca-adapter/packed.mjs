import assert from "node:assert/strict";
import { createHash } from "node:crypto";

// Exercise the exact packed caller without an engine build. A valid request
// must reach the module pin check, but no fixture can load a worker here.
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
    const run = mode => page.evaluate(([pins, mode]) => window.attempt(pins, {
      name: "fixture", index: 0, points: [0,0,0, 1,0,0, 0,1,0],
      transforms: [[1,0,0,0, 0,1,0,0, 0,0,1,0]], mode,
    }), [pins, mode]);
    for (const [mode, reason] of [["unsupported", "unsupported-setting"], ["stale", "stale-recipe"]]) {
      const row = await run(mode);
      assert.equal(row.failure, reason);
      assert.equal(row.loaded, false);
      assert.equal(row.result, undefined);
    }
    await assert.rejects(run("conformance"), /Changed adapter input/);
    assert.deepEqual(reads, ["/", "/consumer.js", "/catalog.json", "/catalog.json", "/catalog.json", "/plate.wasm"]
      .map(path => origin + path));
    console.log("Packed Orca client: refused unsupported setting, stale recipe and wrong module offline");
  } finally {
    await page.close();
  }
}
