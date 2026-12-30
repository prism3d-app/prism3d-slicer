import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright";
import { binaryStl, fixtures } from "../../qualification/resources/fixtures.mjs";

const origin = "https://orca.invalid";
const root = "target/orca-adapter";
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const memory = async key => Number(await readFile(`/sys/fs/cgroup/memory.${key}`, "utf8"));
const assets = new Map();
for (const file of ["plate.wasm", "catalog.json", "consumer.js", "test.worker.js"]) {
  assets.set("/" + file, await readFile(`${root}/${file}`));
}
const pins = {
  wasm: hash(assets.get("/plate.wasm")), catalog: hash(assets.get("/catalog.json")),
  worker: hash(assets.get("/test.worker.js")),
};

function channel() {
  const outline = [[53,27], [53,47], [33,47], [33,27], [39,27], [39,41], [47,41], [47,27]];
  const vertices = [0, 3].flatMap(z => outline.map(([x, y]) => [x, y, z]));
  const faces = [
    [0,7,6,1], [1,6,5,2], [2,5,4,3], [8,9,14,15], [9,10,13,14], [10,11,12,13],
    ...outline.map((_, i) => [i, (i + 1) % 8, (i + 1) % 8 + 8, i + 8]),
  ];
  return faces.flatMap(([a,b,c,d]) => [a,b,c,a,c,d].flatMap(i => vertices[i]));
}

const move = x => [1,0,0,x, 0,1,0,0, 0,0,1,0];
const { box, nine } = fixtures();
const base = { index: 0, points: Array.from(box), transforms: [move(0)] };
const fixturesByName = {
  original: {},
  moved: { transforms: [move(30)] },
  south: { points: channel() },
  west: { points: channel(), transforms: [[0,1,0,6, -1,0,0,80, 0,0,1,0]] },
  pair: { index: 1, transforms: [move(0), move(30)] },
  second: { index: 2 },
  fine: { layer: 0.10 },
};

function placedDigest({ points, transforms }) {
  const mesh = new Float32Array(points);
  const m = transforms[0];
  return hash(binaryStl(mesh.map((_, i) => {
    const j = i - i % 3, k = (i % 3) * 4;
    return mesh[j]*m[k] + mesh[j+1]*m[k+1] + mesh[j+2]*m[k+2] + m[k+3];
  })));
}

async function refusals(job, length) {
  const rejected = {};
  const matrix = [
    ["nine", { points: Array.from(nine) }, "limit", false],
    ["nine-fine", { points: Array.from(nine), layer: 0.10 }, "limit", false],
    ["unknown", { mode: "unsupported" }, "unsupported-setting", false],
    ["paint", { mode: "paint" }, "unsupported-feature", false],
    ["outside-height", { layer: 0.24 }, "invalid-setting", false],
    ["stale", { mode: "stale" }, "stale-recipe", false],
    ["wrong-worker", { mode: "wrong-worker" }, "invalid-job", true],
    ["wrong-tool", { mode: "wrong-tool" }, "unsupported", true],
    ["missing-slot", { index: 1 }, "unsupported", true],
    ["outside", { transforms: [move(500)] }, "native", true],
    ["partial", { transforms: [move(0), move(500)] }, "native", true],
    ["floating", { transforms: [[1,0,0,0, 0,1,0,0, 0,0,1,1]] }, "native", true],
    ["many", { transforms: Array(17).fill(move(0)) }, "limit", true],
    ["small", { limit: length - 1 }, "limit", true],
    ["stop", { mode: "cancel" }, "cancelled", true],
  ];
  for (const [name, options, failure, loaded] of matrix) {
    const row = await job(name, options);
    assert.equal(row.failure, failure, name);
    assert.equal(row.loaded, loaded, name);
    assert.equal(row.gcode, undefined);
    if (!loaded) assert.deepEqual(row.events, []);
    rejected[name] = { failure, loaded };
  }
  return rejected;
}

function completed(name, row) {
  assert.equal(row.failure, undefined, name);
  const progress = row.events.filter(e => e.op === "progress").map(e => e.percent);
  assert.equal(progress[0], 5);
  assert.equal(progress.at(-1), 100);
  assert.ok(progress.every((v, i) => !i || v > progress[i - 1]));
  assert.equal(hash(row.gcode), row.result.output.sha256);
  assert.equal(Buffer.byteLength(row.gcode), row.result.output.bytes);
  assert.ok(row.estimates.grams > 0 && row.estimates.seconds > 0);
  assert.ok(row.evidence.capacity <= 512 * 1024 ** 2);
  assert.ok(row.evidence.scratchBytes >= row.result.output.bytes);
  assert.equal(row.evidence.refusedGrowth, 0);
  const expected = name === "second" ? [] : ["orca.1000C001"];
  assert.deepEqual(row.events.filter(e => e.op === "warning").map(e => e.code), expected);
  if (name === "pair") {
    assert.match(row.gcode, /^; filament_map = 1,2$/m);
    assert.match(row.gcode, /^; filament_map_mode = Manual$/m);
    assert.match(row.gcode, /^; total filament change = 15$/m);
    assert.match(row.gcode, /^T1$/m);
    assert.match(row.gcode, /^; enable_prime_tower = 1$/m);
  }
  if (name === "fine") assert.match(row.gcode, /^; layer_height = 0\.1$/m);
  if (name === "second") {
    assert.match(row.gcode, /^; printer_model = Snapmaker A250$/m);
    assert.match(row.gcode, /^; curr_bed_type = High Temp Plate$/m);
  }
}

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ offline: true });
  const closed = [], unexpected = [];
  page.on("worker", w => closed.push(w.waitForEvent("close", { timeout: 65_000 })));
  page.on("pageerror", e => unexpected.push(e.message));
  page.on("websocket", socket => unexpected.push(socket.url()));
  page.on("console", msg => { if (msg.type() === "error") console.error(msg.text().slice(0, 180)); });
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && route.request().method() === "GET") {
      if (url.pathname === "/") return route.fulfill({
        body: '<script type="module" src="/consumer.js"></script>', contentType: "text/html",
      });
      if (assets.has(url.pathname)) return route.fulfill({
        body: assets.get(url.pathname), contentType: url.pathname.endsWith(".js") ? "text/javascript" : "application/octet-stream",
      });
    }
    unexpected.push(url.href);
    return route.abort();
  });
  await page.goto(origin + "/");
  const results = {}, repeat = {};
  let launches = 0;
  async function job(name, options = {}) {
    const example = { ...base, ...options, name };
    const row = await page.evaluate(([pins, input]) => window.attempt(pins, input), [pins, example]);
    if (row.loaded || row.gcode) {
      launches++;
      assert.equal(closed.length, launches);
      await closed.at(-1);
      assert.equal(page.workers().length, 0);
    }
    if (row.gcode && example.transforms.length === 1) row.placed = placedDigest(example);
    console.error(name, row.failure ?? row.result.output.bytes, row.evidence?.conformance ?? "", await memory("current"));
    return row;
  }
  for (const [name, input] of Object.entries(fixturesByName)) {
    const row = await job(name, { ...input, mode: "conformance" });
    completed(name, row);
    assert.equal(row.evidence.conformance, 1, name);
    results[name] = row;
  }
  const length = results.original.result.output.bytes;
  const rejected = await refusals(job, length);
  for (const [name, input] of Object.entries(fixturesByName)) {
    const row = await job(name, name === "original" ? { limit: length } : input);
    completed(name, row);
    assert.deepEqual(row.result.recipe, results[name].result.recipe);
    assert.deepEqual(row.estimates, results[name].estimates);
    repeat[name] = row;
  }
  await Promise.all(closed);
  assert.equal(closed.length, launches);
  assert.equal(page.workers().length, 0);
  assert.deepEqual(unexpected, []);
  const peak = await memory("peak");
  assert.ok(peak > 0 && peak <= await memory("max"));
  assert.match(await readFile("/sys/fs/cgroup/memory.events", "utf8"), /^oom 0$/m);
  console.log(JSON.stringify({ pins, chromium: browser.version(), closed: closed.length, results, repeat, peak, refusals: rejected }));
} finally {
  console.error(await readFile("/sys/fs/cgroup/memory.events", "utf8"));
  await browser.close();
}
