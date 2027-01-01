import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright";
import { binaryStl, boxFixture, scaleFixtures } from "../../qualification/resources/fixtures.mjs";
import { inspectOutput } from "../../qualification/resources/full/check.mjs";
import { preparedPlateFixture } from "../../qualification/resources/prepared-plate.mjs";

const platform = `${process.platform}/${process.arch === "x64" ? "amd64" : process.arch}`;
assert.equal(platform, process.argv[2], "wrong Playwright platform");
const suite = process.argv[3];
assert.ok(suite === "smoke" || suite === "diagnostics", "unknown Orca test suite");
const installedBox = process.argv[4] === "--installed-box";
assert.ok(process.argv.length === 4 || (process.argv.length === 5 && installedBox && suite === "smoke"));

const origin = "https://orca.invalid";
const root = "target/orca-adapter";
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const memory = async key => Number(await readFile(`/sys/fs/cgroup/memory.${key}`, "utf8"));
const assets = new Map();
for (const file of ["plate.wasm", "catalog.json", "consumer.js", "test.worker.js"]) {
  assets.set("/" + file, await readFile(`${root}/${file}`));
}
if (suite === "smoke") {
  for (const file of ["handoff.js", "orca-assets/plate.wasm", "orca-assets/catalog.json", "orca-assets/browser.worker.js"]) {
    assets.set("/" + file, await readFile(`${root}/${file}`));
  }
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
const { nine, wide } = suite === "diagnostics" ? scaleFixtures() : {};
const base = { index: 0, points: Array.from(boxFixture()), transforms: [move(0)] };
const fixturesByName = {
  original: {},
  moved: { transforms: [move(30)] },
  south: { points: channel() },
  west: { points: channel(), transforms: [[0,1,0,6, -1,0,0,80, 0,0,1,0]] },
  pair: { index: 1, transforms: [move(0), move(30)] },
  second: { index: 2 },
  fine: { layer: 0.10 },
};

function placedDigest(points, m) {
  const mesh = new Float32Array(points);
  return hash(binaryStl(mesh.map((_, i) => {
    const j = i - i % 3, k = (i % 3) * 4;
    return mesh[j]*m[k] + mesh[j+1]*m[k+1] + mesh[j+2]*m[k+2] + m[k+3];
  })));
}

async function refusals(job, results) {
  const rejected = {};
  const matrix = [
    ["over-input", { points: Array.from(nine).concat(...Array(6).fill(Array.from(box))) }, "limit", false],
    ["over-expanded", { points: Array.from(wide), transforms: [move(0), move(30)] }, "limit", true],
    ["nine-fine", { points: Array.from(nine), layer: 0.10 }, "limit", true],
    ["nine-scaled", { points: Array.from(nine), transforms: [[1,0,0,0, 0,1,0,0, 0,0,2,0]] }, "limit", true],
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
    ["small", { limit: results.original.result.output.bytes - 1 }, "limit", true],
    ["pair-short", { ...fixturesByName.pair, limit: results.pair.result.output.bytes - 1 }, "limit", true],
    ["pair-stop", { ...fixturesByName.pair, mode: "cancel" }, "cancelled", true],
    ["stop", { mode: "cancel" }, "cancelled", true],
  ];
  for (const [name, options, failure, loaded] of matrix) {
    const row = await job(name, options);
    assert.equal(row.failure, failure, name);
    assert.equal(row.loaded, loaded, name);
    assert.equal(row.result, undefined);
    assert.equal(row.gcode, undefined);
    if (!loaded) assert.deepEqual(row.events, []);
    if (name.startsWith("nine-")) {
      assert.equal(row.evidence.scratchBytes, 0);
      assert.deepEqual(row.events, []);
    }
    if (failure === "cancelled") assert.ok(row.events.at(-1).percent >= 40 && row.events.at(-1).percent < 100);
    rejected[name] = { failure, loaded, evidence: row.evidence, budget: row.budget };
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
  assert.equal(row.evidence.refusedOutput, 0);
  if (name !== "generic") {
    const expected = name === "second" ? [] : ["orca.1000C001"];
    assert.deepEqual(row.events.filter(e => e.op === "warning").map(e => e.code), expected);
  }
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

// The SDK validates the recipe and raw bytes and the consumer re-hashes
// its actual Blob. Normalize in the page, not across the debugger channel.
async function invoke(page, example) {
  const handle = await page.evaluateHandle(([pins, input]) => window.attempt(pins, input), [pins, example]);
  try {
    const downloaded = await handle.evaluate(row => row.output !== undefined);
    const inspection = downloaded ? await handle.evaluate(inspectOutput) : null;
    const row = await handle.jsonValue();
    if (["timeout", "cancelled"].includes(row.failure)) {
      assert.equal(row.sdkReason, row.failure, "expected SDK termination, not an engine diagnostic");
    }
    if (inspection) Object.assign(row, inspection);
    return row;
  } finally {
    await handle.dispose();
  }
}

function bulk(points) {
  return { points: Array.from(points), bulk: true, limit: 160 * 1024 ** 2, scratchLimit: 320 * 1024 ** 2 };
}

async function capacity(job) {
  const example = bulk(wide);
  const first = await job("wide", example);
  checkBulk(first, 5);
  const limit = first.result.output.bytes, scratchLimit = first.evidence.scratchBytes;
  const exact = { ...example, limit, scratchLimit };
  // Same fixture and settings, with no expanded limits. Retry on a fresh worker.
  const standard = await job("wide-default", { points: example.points });
  assert.equal(standard.loaded, true);
  assert.equal(standard.result, undefined);
  assert.equal(standard.gcode, undefined);
  const boundaries = await limits(job, exact);
  const repeat = await job("wide", exact);
  checkBulk(repeat, 5);
  assert.deepEqual(repeat.result.recipe, first.result.recipe);
  assert.deepEqual(repeat.estimates, first.estimates);
  assert.equal(repeat.digest, first.digest);
  assert.equal(repeat.result.output.bytes, limit);
  assert.equal(repeat.evidence.settings, first.evidence.settings);
  assert.equal(repeat.evidence.scratchBytes, scratchLimit);
  return { first, repeat, boundaries, standard };
}

async function limits(job, exact) {
  const { limit, scratchLimit } = exact;
  const short = await job("short-output", { ...exact, limit: limit - 1 });
  assert.equal(short.failure, "limit");
  assert.equal(short.evidence.refusedGrowth, 0);
  assert.ok(short.evidence.postBytes > 0 && short.evidence.postBytes < limit);
  const scratch = await job("short-scratch", { ...exact, scratchLimit: scratchLimit - 1 });
  assert.equal(scratch.failure, "limit");
  assert.ok(scratch.evidence.refusedGrowth > 0);
  assert.equal(scratch.evidence.scratchBytes + scratch.evidence.refusedGrowth, scratchLimit);
  return { output: short.evidence, scratch: scratch.evidence };
}

function checkBulk(row, layers) {
  assert.equal(row.failure, undefined);
  assert.equal(row.layers, layers);
  assert.equal(row.printEnd, true);
  assert.equal(row.events.at(-1).percent, 100);
  assert.deepEqual(row.events.filter(e => e.op === "warning").map(e => e.code), ["orca.1000C001"]);
  assert.ok(row.result.output.bytes > 512 * 1024);
  assert.ok(row.evidence.capacity <= 2560 * 1024 ** 2);
  assert.equal(row.evidence.refusedGrowth, 0);
  assert.equal(row.evidence.postBytes, row.result.output.bytes);
}

async function diagnosticCases(job) {
  const results = {}, repeat = {};
  const expanded = await capacity(job);
  for (const [name, input] of Object.entries(fixturesByName)) {
    const row = await job(name, { ...input, mode: "conformance" });
    completed(name, row);
    assert.equal(row.evidence.conformance, 1, name);
    results[name] = row;
  }
  const rejected = await refusals(job, results);
  for (const [name, input] of Object.entries(fixturesByName)) {
    const row = await job(name, { ...input, limit: results[name].result.output.bytes });
    completed(name, row);
    assert.deepEqual(row.result.recipe, results[name].result.recipe);
    assert.deepEqual(row.estimates, results[name].estimates);
    repeat[name] = row;
  }
  return { results, repeat, refusals: rejected, expanded };
}

async function smokeCases(job) {
  // Use Orca's stock single-material Generic Marlin configuration.
  const input = { index: 3 };
  const first = await job("generic", input);
  completed("generic", first);
  const bytes = first.result.output.bytes;
  const refused = await job("generic", { ...input, limit: bytes - 1 });
  const retry = await job("generic", { ...input, limit: bytes });
  completed("generic", retry);
  return { first, refused, retry };
}

function installedSlice(page, input, meshes) {
  return page.evaluate(async ([input, meshes]) => {
    const { slicePlate } = await import("/handoff.js");
    const { file, ...result } = await slicePlate(new URL("/orca-assets/", location.href), input,
      new Map(meshes.map(([handle, bytes]) => [handle, new Uint8Array(bytes)])));
    return { ...result, gcode: new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()) };
  }, [input, meshes.map(([handle, bytes]) => [handle, Array.from(bytes)])]);
}

async function checkPreparedPlate(page) {
  const { input, meshes } = preparedPlateFixture();
  // A missing mesh fails SDK validation without starting a worker or returning a file.
  await assert.rejects(installedSlice(page, input, meshes.slice(0, 1)), /invalid-geometry: short/);
  // A changed worker is not executed. Restoring the exact asset recovers without
  // falling back to the original replay's other asset directory.
  const worker = "/orca-assets/browser.worker.js";
  const reviewed = assets.get(worker);
  assets.set(worker, Buffer.from("throw Error('unexpected worker execution');"));
  try {
    await assert.rejects(installedSlice(page, input, meshes), /Changed Orca asset: browser\.worker\.js/);
  } finally {
    assets.set(worker, reviewed);
  }
  const row = await installedSlice(page, input, meshes);
  assert.equal(row.events.filter(e => e.op === "progress").at(-1)?.percent, 100);
  assert.equal(hash(row.gcode), row.result.output.sha256);
  assert.equal(Buffer.byteLength(row.gcode), row.result.output.bytes);
  assert.equal(row.result.recipe.selection.target.printer, "Generic Marlin Printer");
  assert.equal(row.result.recipe.selection.build.artifactSha256, pins.wasm);
  assert.equal(row.result.recipe.selection.build.adapterSha256, hash(reviewed));
  assert.ok(row.estimates.grams > 0 && row.estimates.seconds > 0);
  assert.match(row.gcode, /^; layer_height = 0\.15$/m);
  assert.match(row.gcode, /^; EXECUTABLE_BLOCK_END$/m);
  assert.match(row.gcode, /^; total layers count = \d+$/m);
  console.error("installed Orca adapter, prepared two-mesh plate",
    row.result.output.bytes, row.result.recipe.selection.build.adapterSha256);
}

async function captureInstalledBox(page) {
  const input = {
    index: 3,
    plate: {
      id: "generic", units: "mm", materials: [0], layerHeights: [],
      objects: [{ id: "box.stl", parts: [{
        id: "part0", kind: "solid", material: 0, transform: move(0), mesh: "input", paint: [],
      }] }],
    },
    overrides: { distributionId: "orca", machine: {}, process: {}, filaments: [{}], local: {} },
  };
  const row = await installedSlice(page, input, [["input", new Uint8Array(boxFixture().buffer)]]);
  assert.equal(row.result.recipe.selection.build.adapterSha256, hash(assets.get("/orca-assets/browser.worker.js")));
  return row;
}

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ offline: true });
  const closed = [], unexpected = [];
  page.on("worker", w => closed.push(w.waitForEvent("close", { timeout: 905_000 })));
  page.on("pageerror", e => unexpected.push(e.message));
  page.on("websocket", socket => unexpected.push(socket.url()));
  page.on("console", msg => { if (msg.type() === "error") console.error(msg.text().slice(0, 180)); });
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && route.request().method() === "GET") {
      if (url.pathname === "/") return route.fulfill({
        body: '<script type="module" src="/consumer.js"></script>', contentType: "text/html",
        headers: {
          "Content-Security-Policy": "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; connect-src 'self'",
        },
      });
      if (assets.has(url.pathname)) return route.fulfill({
        body: assets.get(url.pathname), contentType: url.pathname.endsWith(".js") ? "text/javascript" : "application/octet-stream",
      });
    }
    unexpected.push(url.href);
    return route.abort();
  });
  await page.goto(origin + "/");
  let launches = 0;
  async function workerClosed() {
    launches++;
    assert.equal(closed.length, launches);
    await closed.at(-1);
    assert.equal(page.workers().length, 0);
  }
  async function job(name, options = {}) {
    const example = { ...base, ...options, name };
    const start = performance.now();
    const row = await invoke(page, example);
    row.elapsedMs = performance.now() - start;
    if (row.loaded || row.result) await workerClosed();
    if (row.result) row.placed = example.transforms.map(transform => placedDigest(example.points, transform));
    console.error(name, row.failure ?? row.result.output.bytes, row.evidence?.conformance ?? "", await memory("current"));
    if (example.bulk) console.error("bulk", row.digest, row.layers, row.evidence?.capacity, row.evidence?.scratchBytes);
    return row;
  }
  const cases = await (suite === "smoke" ? smokeCases(job) : diagnosticCases(job));
  if (suite === "smoke") {
    if (installedBox) cases.installed = await captureInstalledBox(page);
    else await checkPreparedPlate(page);
    await workerClosed();
  }
  const peak = await memory("peak");
  assert.ok(peak > 0 && peak <= await memory("max"));
  await Promise.all(closed);
  assert.equal(closed.length, launches);
  assert.equal(page.workers().length, 0);
  assert.deepEqual(unexpected, []);
  assert.match(await readFile("/sys/fs/cgroup/memory.events", "utf8"), /^oom 0$/m);
  const clientSha256 = hash(assets.get("/consumer.js"));
  console.log(JSON.stringify({ suite, platform, pins, clientSha256, chromium: browser.version(), closed: closed.length, peak, ...cases }));
} finally {
  console.error(await readFile("/sys/fs/cgroup/memory.events", "utf8"));
  await browser.close();
}
