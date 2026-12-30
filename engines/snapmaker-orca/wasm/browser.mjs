import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { chromium } from "playwright-core";

const pin = readFileSync("mesh.sha256", "utf8").split(" ")[0];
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
}

const contours = JSON.parse(readFileSync(0, "utf8"));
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
      if (url.pathname === "/mesh.wasm") return route.fulfill({ path: "mesh.wasm" });
    }
    unexpected.push(url.href);
    return route.abort();
  });
  await page.goto(`${origin}/`);
  for (const [name, hash] of Object.entries(native)) {
    const reference = contours[name];
    assert.equal(createHash("sha256").update(reference).digest("hex"), hash);
    await compare(page, name, JSON.parse(reference));
  }
  await Promise.all(closed);
  assert.equal(page.workers().length, 0);
  assert.deepEqual(unexpected, []);
  console.log(`Chromium ${browser.version()}, ${closed.length} workers closed; geometry only (no-go)`);
} finally {
  await browser.close();
}
