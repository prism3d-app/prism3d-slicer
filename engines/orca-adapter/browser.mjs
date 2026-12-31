import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright";
import { binaryStl, scaleFixtures } from "../../qualification/resources/fixtures.mjs";
import { inspectOutput } from "../../qualification/resources/full/check.mjs";
import { checkScratchProbe, nineAttempt, profile } from "./memory.mjs";
import { compareMotion, copyDownload } from "./motion.mjs";

const platform = `${process.platform}/${process.arch === "x64" ? "amd64" : process.arch}`;
assert.equal(platform, process.argv[3], "wrong Playwright platform");
const motion = process.argv[2] === "--motion";
const envelope = process.argv[2] === "--envelope";
if (motion) assert.equal(platform, "linux/amd64");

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
const { box, nine, wide } = scaleFixtures();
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

// The SDK validates the recipe and raw bytes and the consumer re-hashes
// its actual Blob. Normalize in the page, not across the debugger channel.
async function invoke(page, example, enter) {
  const handle = await page.evaluateHandle(([pins, input]) => window.attempt(pins, input), [pins, example]);
  try {
    enter?.("inspect");
    const downloaded = await handle.evaluate(row => row.output !== undefined);
    // inspectOutput consumes the original buffer. Copy it only for the
    // separate motion experiment, never during the capacity measurements.
    const copy = motion && downloaded ? await copyDownload(handle) : null;
    const inspection = downloaded ? await handle.evaluate(inspectOutput) : null;
    const row = await handle.jsonValue();
    if (["timeout", "cancelled"].includes(row.failure)) {
      assert.equal(row.sdkReason, row.failure, "expected SDK termination, not an engine diagnostic");
    }
    if (inspection) Object.assign(row, inspection);
    if (motion && row.result) {
      const control = copy ?? Buffer.from(row.gcode);
      assert.equal(hash(control), row.result.output.sha256);
      const native = await readFile(`${root}/${example.name}.gcode`);
      row.nativeSha256 = hash(native);
      row.motion = compareMotion(control, native);
    }
    return row;
  } finally {
    await handle.dispose();
  }
}

function bulk(points) {
  return { points: Array.from(points), bulk: "expanded", limit: 160 * 1024 ** 2, scratchLimit: 320 * 1024 ** 2 };
}

async function capacity(job, points, layers) {
  const name = layers === 700 ? "nine" : "wide";
  const workload = envelope && layers === 700;
  const example = workload
    ? { points: Array.from(points), bulk: "workload", limit: 144 * 1024 ** 2, scratchLimit: 288 * 1024 ** 2 }
    : bulk(points);
  const first = await job(name, example);
  checkBulk(first, layers);
  const limit = first.result.output.bytes, scratchLimit = first.evidence.scratchBytes;
  const exact = { ...example, limit, scratchLimit };
  // The separate workload trial tests the two final-write boundaries,
  // not a race between the historical 60 s watchdog and 8 MiB scratch.
  const standard = workload ? null : await standardRefusal(job, layers, example.points);
  // Check the large-plate watchdog after recovery so a changed refusal
  // cannot hide the exact-budget retry or the independent scratch probe.
  const boundaries = workload || layers === 5 ? await limits(job, exact) : null;
  const repeat = await job(name, exact);
  checkBulk(repeat, layers);
  assert.deepEqual(repeat.result.recipe, first.result.recipe);
  assert.deepEqual(repeat.estimates, first.estimates);
  assert.equal(repeat.digest, first.digest);
  assert.equal(repeat.result.output.bytes, limit);
  assert.equal(repeat.evidence.settings, first.evidence.settings);
  assert.equal(repeat.evidence.scratchBytes, scratchLimit);
  return { first, repeat, boundaries, standard };
}

async function standardRefusal(job, layers, points) {
  const row = await job(layers === 5 ? "wide-default" : "nine-deadline", { points });
  assert.equal(row.loaded, true);
  assert.equal(row.result, undefined);
  assert.equal(row.gcode, undefined);
  return row;
}

function deadline(row) {
  // Exercise the real SDK watchdog, not a synthetic refusal or shorter timer.
  assert.equal(row.failure, "timeout");
  assert.ok(row.elapsedMs >= 60_000);
  const { lastProgress } = nineAttempt(row);
  assert.ok(lastProgress >= 30);
  return { reason: row.failure, elapsedMs: row.elapsedMs, lastProgress };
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
  if (exact.bulk === "workload") return { output: short, scratch };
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

async function motionCases(job) {
  const pair = await job("pair", fixturesByName.pair);
  completed("pair", pair);
  const large = await job("nine", bulk(nine));
  checkBulk(large, 700);
  return { pair, nine: large };
}

async function standardCases(job) {
  const results = {}, repeat = {};
  const large = envelope || process.argv[2] === "--capacity" ? await capacity(job, nine, 700) : null;
  const expanded = await capacity(job, wide, 5);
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
  return { results, repeat, refusals: rejected, large, expanded };
}

function logAttempt(example, row, current) {
  const { name, bulk } = example;
  console.error(name, row.failure ?? row.result.output.bytes, row.evidence?.conformance ?? "", current);
  if (bulk === "workload" || ["nine", "nine-deadline", "nine-scratch"].includes(name)) {
    console.error(name, "attempt", JSON.stringify(nineAttempt(row)));
  }
  if (bulk) console.error("bulk", row.digest, row.layers, row.evidence?.capacity, row.evidence?.scratchBytes);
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
  async function job(name, options = {}) {
    const example = { ...base, ...options, name };
    const start = performance.now();
    const row = name === "nine" && !motion
      ? await profile(page, enter => invoke(page, example, enter))
      : await invoke(page, example);
    row.elapsedMs = performance.now() - start;
    if (row.loaded || row.result) {
      launches++;
      assert.equal(closed.length, launches);
      await closed.at(-1);
      assert.equal(page.workers().length, 0);
    }
    if (row.result) row.placed = example.transforms.map(transform => placedDigest(example.points, transform));
    logAttempt(example, row, await memory("current"));
    return row;
  }
  const cases = await (motion ? motionCases(job) : standardCases(job));
  // In a paired run sample the peak before the additional scratch probe.
  const peak = await memory("peak"), memoryLimit = await memory("max");
  assert.ok(peak > 0 && peak <= memoryLimit);
  if (process.argv[4] === "--scratch-probe") {
    assert.equal(launches, 36);
    // Only bulk's longer timeout: leave both byte budgets at their defaults.
    const probe = await job("nine-scratch", { points: Array.from(nine), bulk: "expanded" });
    cases.scratchProbe = checkScratchProbe(probe, cases.large.first);
    console.error("scratch probe peak", await memory("peak"));
  }
  if (cases.large && !envelope) cases.large.boundaries = deadline(cases.large.standard);
  await Promise.all(closed);
  assert.equal(closed.length, launches);
  assert.equal(page.workers().length, 0);
  assert.deepEqual(unexpected, []);
  assert.match(await readFile("/sys/fs/cgroup/memory.events", "utf8"), /^oom 0$/m);
  const clientSha256 = hash(assets.get("/consumer.js"));
  console.log(JSON.stringify({ platform, pins, clientSha256, chromium: browser.version(), closed: closed.length, peak, memoryLimit, ...cases }));
} finally {
  console.error(await readFile("/sys/fs/cgroup/memory.events", "utf8"));
  await browser.close();
}
