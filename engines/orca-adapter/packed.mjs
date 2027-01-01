import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { preparedPlateFixture } from "../../qualification/resources/prepared-plate.mjs";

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
    const run = (mode, selected = pins) => page.evaluate(([pins, mode]) => window.attempt(pins, {
      name: "fixture", index: 0, points: [0,0,0, 1,0,0, 0,1,0],
      transforms: [[1,0,0,0, 0,1,0,0, 0,0,1,0]], mode,
    }), [selected, mode]);
    for (const [mode, reason] of [["unsupported", "unsupported-setting"], ["stale", "stale-recipe"]]) {
      const row = await run(mode);
      assert.equal(row.failure, reason);
      assert.equal(row.loaded, false);
      assert.equal(row.result, undefined);
    }
    await assert.rejects(run("conformance"), /Changed adapter input/);
    assert.deepEqual(reads, ["/", "/consumer.js", "/catalog.json", "/catalog.json", "/catalog.json", "/plate.wasm"]
      .map(path => origin + path));
    await checkEngineTimeout(page, origin, pins.catalog, run);
    await checkPrepared(page, origin, pins.catalog);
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

async function checkPrepared(page, origin, catalog) {
  const { input, meshes } = preparedPlateFixture();
  const module = "synthetic prepared plate module";
  const worker = `
    onmessage = async ({ data }) => {
      if (!data.control) return;
      const { id, protocol, plate, recipe, settings } = JSON.parse(data.control);
      const readHeight = mesh => Math.max(...Array.from(new Float32Array(mesh)).filter((_, i) => i % 3 === 2));
      const output = new TextEncoder().encode(
        [plate.id, plate.objects[1].parts[0].transform[3], settings.process.layer_height,
         ...data.meshes.map(readHeight)].join(" "));
      const sha256 = new Uint8Array(await crypto.subtle.digest("SHA-256", output)).toHex();
      const send = (event, output) => {
        const control = JSON.stringify({ id, protocol, ...event });
        postMessage(output ? { control, output } : { control }, output ? [output] : []);
      };
      send({ op: "progress", percent: 100 });
      send({ op: "warning", code: "fixture", message: "Synthetic worker" });
      send({ op: "complete", estimates: { seconds: 3, grams: 0.5 },
             result: { recipe, output: { bytes: output.length, sha256 } } }, output.buffer);
    };`;
  await page.route(`${origin}/test.worker.js`, route => route.fulfill({ body: worker, contentType: "text/javascript" }));
  await page.route(`${origin}/plate.wasm`, route => route.fulfill({ body: module }));
  const sha = bytes => createHash("sha256").update(bytes).digest("hex");
  const pins = { catalog, wasm: sha(module), worker: sha(worker) };
  const run = inputs => page.evaluate(([pins, { plate, overrides }, meshes]) =>
    window.slicePrepared(pins, 0, { plate, overrides },
      new Map(meshes.map(([handle, bytes]) => [handle, new Uint8Array(bytes)]))),
  [pins, input, inputs.map(([handle, bytes]) => [handle, Array.from(bytes)])]);
  assert.deepEqual(await run(meshes.slice(0, 1)), { failure: "invalid-geometry", sdkReason: undefined, events: [] });
  const [row] = await Promise.all([
    run(meshes),
    page.waitForEvent("worker").then(channel => channel.waitForEvent("close")),
  ]);
  assert.equal(row.failure, undefined);
  assert.equal(row.gcode, "two-solids 35 0.15 3 1.5");
  assert.equal(row.result.output.sha256, sha(row.gcode));
  assert.deepEqual(row.estimates, { seconds: 3, grams: 0.5 });
  assert.deepEqual(row.events.map(event => event.op), ["progress", "warning"]);
  assert.equal(page.workers().length, 0);
}
