import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { chromium } from "playwright-core";

const pin = readFileSync("mesh.sha256", "utf8").split(" ")[0];
const walls = process.argv[2] === "--walls";
const wallPin = walls ? readFileSync("walls.sha256", "utf8").split("\n")[1].split(" ")[0] : null;
const origin = "https://snapmaker.invalid";
const native = {
  original: "94128fbd54ed67aef9876ef78e537ac15e722abda53a8d64f77c73eecb4421fe",
  moved: "646ede4f626aa2ee2354a1f323d0b55ba888b5e2f5581cb06f77b560a27caf64",
};

async function run(page, input, digest = pin) {
  return page.evaluate(async job => {
    const worker = new Worker("/worker.mjs", { type: "module" });
    let timer;
    try {
      return await new Promise((resolve, reject) => {
        timer = setTimeout(() => reject(Error("mesh timeout")), 5000);
        worker.onerror = event => reject(Error(event.message));
        worker.onmessage = ({ data }) => data.error ? reject(Error(data.error)) : resolve(data);
        worker.postMessage(job);
      });
    } finally {
      clearTimeout(timer);
      worker.terminate();
    }
  }, { input, pin: digest });
}

async function compare(page, name, { vertices, indices, planes, layers }) {
  assert.deepEqual([vertices.length, indices.length, planes.length, layers.length], [8, 12, 15, 15]);
  const input = [...vertices.flat(), ...indices.flat(), ...planes];
  if (name === "original") {
    assert.equal(await run(page, input, "0".repeat(64)), "digest");
    assert.equal(await run(page, input.slice(1)), "input");
    const bad = input.slice();
    bad[vertices.length * 3] = vertices.length;
    assert.deepEqual(await run(page, bad), { words: [], diagnostic: "" });
  }
  const expected = layers.flatMap(points => [points.length, ...points.flat()]);
  const { words, diagnostic } = await run(page, input);
  assert.equal(diagnostic, "debug: slice_mesh to polygons");
  assert.deepEqual(words, expected);
  const digest = createHash("sha256").update(new Int32Array(words)).digest("hex");
  console.log(`${name}: ${diagnostic}; ${layers.length} native rings match (${digest})`);
  return { input, words, diagnostic };
}

async function comparePlate(page, name, { stl, contours, layers, markers }, first, step) {
  const control = await compare(page, name, JSON.parse(contours));
  const job = { name, stl, first, step };
  if (name === "original") {
    await assert.rejects(run(page, { ...job, name: "moved" }), /STL digest/);
    await assert.rejects(run(page, { ...job, first: step }), /unsupported layer heights/);
  }
  // Unlike the control, this worker gets no native mesh, planes or expected results.
  const actual = await run(page, job);
  assert.deepEqual(actual.mesh, control.input);
  assert.deepEqual(actual.words, control.words);
  assert.equal(actual.diagnostic, control.diagnostic);
  assert.deepEqual(actual.layers, layers);
  assert.deepEqual(actual.markers, markers);
  console.log(`${name}: indexed STL, slice planes, ${layers.length} Print areas/Z and layer tags match`);
}

async function compareWalls(page, name, plate, widths) {
  const { checkWalls } = await import("./compare.mjs");
  const input = { name, stl: plate.stl, first, step, widths };
  if (name === "original") {
    assert.equal(await run(page, input, pin), "digest");
    await assert.rejects(run(page, { ...input, widths: widths.toReversed() }, wallPin), /wall plan refused/);
  }
  const { paths, diagnostic } = await run(page, input, wallPin);
  assert.equal(diagnostic, "debug: slice_mesh to polygons");
  checkWalls(paths, plate.walls);
  console.log(`${name}: 29 classic perimeter centerlines and flows match native Print`);
}

const { plates, first, step, widths } = JSON.parse(readFileSync(0, "utf8"));
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ offline: true });
  const unexpected = [], closed = [];
  page.on("worker", worker => closed.push(worker.waitForEvent("close")));
  page.on("pageerror", error => unexpected.push(error.message));
  page.on("websocket", socket => unexpected.push(socket.url()));
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && route.request().method() === "GET") {
      if (url.pathname === "/") return route.fulfill({ contentType: "text/html", body: "<title>U1</title>" });
      if (url.pathname === "/worker.mjs") return route.fulfill({ path: "worker.mjs", contentType: "text/javascript" });
      if (url.pathname === "/plate.mjs") return route.fulfill({ path: "plate.mjs", contentType: "text/javascript" });
      if (url.pathname === "/mesh.wasm") return route.fulfill({ path: "mesh.wasm" });
      if (walls && url.pathname === "/walls.wasm") return route.fulfill({ path: "walls.wasm" });
    }
    unexpected.push(url.href);
    return route.abort();
  });
  await page.goto(`${origin}/`);
  for (const [name, hash] of Object.entries(native)) {
    const reference = plates[name];
    assert.equal(createHash("sha256").update(reference.contours).digest("hex"), hash);
    await comparePlate(page, name, reference, first, step);
    if (walls) await compareWalls(page, name, reference, widths);
  }
  await Promise.all(closed);
  assert.equal(closed.length, walls ? 13 : 9);
  assert.equal(page.workers().length, 0);
  assert.deepEqual(unexpected, []);
  const limit = walls ? "classic walls only" : "no browser toolpaths";
  console.log(`Chromium ${browser.version()}, ${closed.length} workers closed; ${limit} (no-go)`);
} finally {
  await browser.close();
}
