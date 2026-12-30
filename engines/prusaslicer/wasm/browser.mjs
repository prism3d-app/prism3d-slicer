import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright";
import { comparePlans, probeDifferences, probes } from "./plan-trace.mjs";
import { runWorker } from "./run-worker.mjs";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const fixture = name => readFile(`/tmp/data/${name}`);
const pin = (await readFile("module.sha256", "utf8")).split(" ")[0];
const planPin = (await readFile("plan.sha256", "utf8")).split(" ")[0];
const origin = "https://prusa.invalid";
const capacity = 128 * 1024;

async function attempt(page, op, input, limit = capacity, expectedPin = op.startsWith("plan") ? planPin : pin) {
  const reply = await page.evaluate(runWorker, { op, base64: input.toString("base64"), limit, pin: expectedPin });
  if (op === "plan_conformance") console.log(`${op} timing ${JSON.stringify(reply.timing)}`);
  return reply.error ?? Buffer.from(reply.output, "base64");
}

async function compare(page, op, input, expected) {
  for (const limit of [0, expected.length - 1]) {
    assert.equal(await attempt(page, op, input, limit), "limit", `${op} accepted ${limit}`);
  }
  const actual = await attempt(page, op, input, expected.length);
  if (!Buffer.isBuffer(actual)) assert.fail(`${op}: ${actual}`);
  assert.equal(hash(actual), hash(expected), op);
  return actual;
}

// Also check shape and placement without depending on the C++ serializer
// or merely comparing the same bug twice.
function inspect(name, layers) {
  let offset = 0;
  const word = () => {
    const n = layers.readInt32LE(offset);
    offset += 4;
    return n;
  };
  const rectangle = expected => {
    assert.equal(word(), 4);
    const points = Array.from({ length: 4 }, () => [word(), word()]);
    const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    const bounds = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    // Closing on the integer grid can move an edge by a unit relative
    // to ideal geometry. Native vs browser above still compares every byte.
    expected.forEach((mm, i) => assert.ok(Math.abs(bounds[i] - Math.round(mm * 1e6)) <= 1));
  };
  for (let i = 0; i < 15; ++i) {
    assert.equal(word(), 1);
    const inset = (2 * i + 1) / 6;
    rectangle(name === "roof" ? [28 + inset, 23, 38 - inset, 31] : [33, 27, 43, 35]);
    const cavity = name === "hollow" && i >= 3 && i <= 12;
    assert.equal(word(), Number(cavity));
    if (cavity) rectangle([36, 29, 40, 33]);
  }
  assert.equal(offset, layers.length);
}

// The first run alternates axes; on the roof's narrow last layer the
// links between runs are actually longer than the runs themselves.
function inspectLine(name, layer, points) {
  const axis = layer % 2;
  const delta = k => Math.abs(points[1][k] - points[0][k]);
  assert.ok(delta(axis) > delta(1 - axis), `${name} layer ${layer} direction`);
  const inset = (2 * layer + 1) / 6;
  const second = name === "islands" && points[0][0] > 45;
  const left = second ? 47 : 33;
  const [x0, y0, x1, y1] = name === "roof"
    ? [28 + inset, 23, 38 - inset, 31] : [left, 27, left + 10, 35];
  for (const [x, y] of points) {
    assert.ok(x > x0 && y > y0 && x < x1 && y < y1);
  }
  return second;
}

// Each layer contains a path count and each path a point count and signed XY pairs.
function inspectPaths(name, data) {
  let offset = 0, count = 0;
  const word = () => {
    const n = data.readInt32LE(offset);
    offset += 4;
    return n;
  };
  for (let layer = 0; layer < 15; ++layer) {
    const paths = word();
    const cavity = (name === "hollow" || name === "islands") && layer >= 3 && layer <= 12;
    assert.equal(paths, 1 + Number(cavity) + Number(name === "islands"));
    count += paths;
    let second = 0;
    for (let path = 0; path < paths; ++path) {
      const points = word();
      assert.ok(points >= 2 && points <= (data.length - offset) / 8);
      const line = Array.from({ length: points }, () => [word() / 1e6, word() / 1e6]);
      second += Number(inspectLine(name, layer, line));
    }
    assert.equal(second, Number(name === "islands"));
  }
  assert.equal(offset, data.length);
  return count;
}

async function infill(page, name) {
  const xyz = await fixture(`${name}.xyz`);
  const expected = await fixture(`${name}.paths`);
  const paths = await compare(page, "infill", xyz, expected);
  const count = inspectPaths(name, paths);
  const retry = await attempt(page, "infill_conformance", xyz, paths.length);
  assert.deepEqual(retry, paths);
  console.log(`${name}: ${count} infill paths, ${paths.length} bytes ${hash(paths)}`);
}

async function refuseEmptyFill(page, box) {
  // The second island is closed and sliceable but too thin for this
  // spacing. Returning just the first island would look like success.
  const thin = Buffer.from(box);
  for (let i = 0; i < thin.length; i += 12)
    thin.writeFloatLE(14 + thin.readFloatLE(i) / 100, i);
  const islands = Buffer.concat([box, thin]);
  assert.ok(Buffer.isBuffer(await attempt(page, "slice", islands)));
  assert.equal(await attempt(page, "infill", islands), "refused");
}

async function geometry(page) {
  const box = await fixture("box.xyz");
  assert.equal(await attempt(page, "slice", box, capacity, "0".repeat(64)), "digest");
  assert.equal(await attempt(page, "slice", box, 2 ** 32 + 660), "input");
  assert.equal(await attempt(page, "slice", Buffer.alloc(capacity + 1, box)), "input");
  assert.equal(await attempt(page, "slice", box.subarray(4)), "refused");
  assert.equal(await attempt(page, "slice", box.subarray(36)), "refused"); // open shell
  const invalid = Buffer.from(box);
  invalid.writeFloatLE(NaN);
  assert.equal(await attempt(page, "slice", invalid), "refused");
  assert.equal(await attempt(page, "infill", box.subarray(36)), "refused");
  assert.equal(await attempt(page, "infill", invalid), "refused");
  await refuseEmptyFill(page, box);
  for (const name of ["box", "roof", "hollow"]) {
    const xyz = await fixture(`${name}.xyz`);
    const expected = await fixture(`${name}.layers`);
    const layers = await compare(page, "slice", xyz, expected);
    inspect(name, layers);
    const retry = await attempt(page, "conformance", xyz, layers.length);
    assert.deepEqual(retry, layers);
    console.log(`${name}: ${xyz.length / 36} triangles, ${layers.length} contour bytes ${hash(layers)}`);
  }
  for (const name of ["box", "roof", "hollow", "islands"]) await infill(page, name);
}

// Freeze both sides of the negative controls. A changed discrepancy or
// even an unexpected match requires review, not a broader tolerance.
const plans = {
  box: {
    native: "d818861c4d7a072f9a8b355b2068ccf86fb28bc6a1f34e6d2af38a90c0b05109",
    different: [],
  },
  roof: {
    native: "019ad76977621bc2789bd1bfcd50d514fa0154515f786e6fa579640d320d2dae",
    browser: "d28223016baccb5ebe0327566f5ce2c62cb8c31b67311304148ea67a54086232",
    different: [1],
  },
  hollow: {
    native: "a35862e32e689e8a1e31f2fb838f0d65a92b78ca176be2010c71afd9bf3515ef",
    browser: "7fc0c7a75883d8679eedba10434061985a823608ed4fe2a2c1a96aec844e52fc",
    different: [3, 14],
  },
  islands: {
    native: "81970124c89382829588ea972f42bccff388668986718afc80d954f6f8e7e7c9",
    browser: "760693abc7bf4d3134af3b10aa8b66b4d5eb916f3195d1851f93553b4b7a59e8",
    different: [14, 15],
  },
};

async function tracePlan(page, name, xyz, comparison) {
  for (const difference of comparison.differences)
    console.log(`${name}: first fill difference ${JSON.stringify(difference)}`);
  for (const probe of probes(xyz)) {
    const result = await attempt(page, "plan", probe.input);
    if (!Buffer.isBuffer(result)) assert.fail(`${name} ${probe.name}: ${result}`);
    const changes = probeDifferences(comparison, result, probe.undoMm);
    console.log(`${name}: ${probe.name} differing layers ${JSON.stringify(changes)}`);
  }
}

async function checkPlanRefusals(page, expectedPin, wrongPin) {
  const box = await fixture("box.xyz");
  assert.equal(await attempt(page, "plan", box, capacity, wrongPin), "digest");
  assert.equal(await attempt(page, "plan", box.subarray(36), capacity, expectedPin), "refused");
  const outside = Buffer.from(box);
  for (let i = 0; i < outside.length; i += 12)
    outside.writeFloatLE(160 + outside.readFloatLE(i), i);
  assert.equal(await attempt(page, "plan", outside, capacity, expectedPin), "refused"); // X203 on a 200 mm bed
}

async function planning(page) {
  for (const target of ["native", "wasm"]) {
    const choices = await readFile(`${target}-choice.txt`, "utf8");
    for (const choice of choices.trim().split("\n"))
      console.log(`${target}: isolated monotonic first choice ${choice}`);
  }
  await checkPlanRefusals(page, planPin, pin);
  const controls = [];
  for (const [name, expected] of Object.entries(plans)) {
    const xyz = await fixture(`${name}.xyz`);
    const reference = await fixture(`${name}.plan`);
    assert.equal(hash(reference), expected.native);
    const actual = await attempt(page, "plan", xyz);
    if (!Buffer.isBuffer(actual)) assert.fail(`${name} plan: ${actual}`);
    assert.equal(hash(actual), expected.browser ?? expected.native);
    const comparison = comparePlans(reference, actual);
    const different = comparison.differences.map(change => change.layer);
    assert.deepEqual(different, expected.different);
    controls.push({ name, xyz, reference, actual, different });
    const status = different.length ? `BLOCKED: fill differs on layers ${different.join(", ")}` : "exact";
    console.log(`${name}: Print::process ${reference.length} native / ${actual.length} wasm bytes; ${status}`);
    await tracePlan(page, name, xyz, comparison);
  }
  // A single conformance worker runs several complete plans. Keep its
  // five-second gate, but don't lose later meshes' independent traces.
  for (const { name, xyz, actual } of controls) {
    console.log(`${name}: checking plan conformance and exact retry`);
    const retry = await attempt(page, "plan_conformance", xyz, actual.length);
    assert.deepEqual(retry, actual);
  }
  return controls;
}

async function routePlanner(page, kind, lockName) {
  const file = `plan-${kind}.wasm`;
  const lock = await readFile(lockName, "utf8");
  const matches = lock.trim().split("\n").filter(line => line.endsWith(`  ${file}`));
  assert.equal(matches.length, 1);
  const digest = matches[0].split(" ")[0];
  assert.match(digest, /^[0-9a-f]{64}$/);
  assert.notEqual(digest, planPin);
  await page.route(`${origin}/plan.wasm`, route => route.request().method() === "GET"
    ? route.fulfill({ path: file }) : route.fallback());
  return digest;
}

async function observe(page, controls, kind) {
  const observerPin = await routePlanner(page, kind, `${kind}.sha256`);
  const captures = [];
  for (const control of controls) {
    const native = await fixture(`${control.name}.${kind}`);
    const browser = await attempt(page, "plan", control.xyz, capacity, observerPin);
    if (!Buffer.isBuffer(browser)) assert.fail(`${control.name} ${kind} observer: ${browser}`);
    captures.push({ native, browser });
  }
  return { observerPin, captures };
}

async function observeSurfaces(page, controls) {
  const { compareSurfaces } = await import("./surface-trace.mjs");
  const surface = await observe(page, controls, "surface");
  const inputs = surface.captures.map(({ native, browser }, i) => compareSurfaces(controls[i], native, browser));
  console.log(`Verified observer plan suffixes, compiler ${planPin}, observer ${surface.observerPin}`);
  for (const report of inputs.flat()) console.log(`fill inputs ${JSON.stringify(report)}`);
  if (process.env.PRUSA_PATTERN !== "1") return;

  const { comparePatterns } = await import("./pattern-trace.mjs");
  const pattern = await observe(page, controls, "pattern");
  assert.notEqual(pattern.observerPin, surface.observerPin);
  const reports = pattern.captures.flatMap((capture, i) => comparePatterns(inputs[i], surface.captures[i], capture));
  console.log(`Verified complete surface suffixes, pattern ${pattern.observerPin}`);
  for (const report of reports) console.log(`fill outputs ${JSON.stringify(report)}`);
  if (process.env.PRUSA_SINGLETON === "1") await singleton(page, controls);
}

async function singleton(page, controls) {
  const { verifySingleton } = await import("./singleton.mjs");
  const candidatePin = await routePlanner(page, "singleton", "plan-singleton.sha256");
  console.log(`Singleton candidate ${candidatePin}, compiler control ${planPin}`);
  await checkPlanRefusals(page, candidatePin, planPin);
  await verifySingleton(controls, (op, input, limit = capacity) =>
    attempt(page, op, input, limit, candidatePin));
}

function commands(text) {
  return text.split("\n").map(line => line.split(";")[0].trim()).filter(Boolean);
}

async function outputs(page, model) {
  const load = ext => fixture(`${model}.${ext}`);
  const text = await load("gcode");
  const binary = await load("bgcode");
  const damaged = Buffer.from(binary);
  damaged[damaged.length - 1] ^= 1;
  assert.equal(await attempt(page, "decode", damaged), "refused");
  const unchecked = Buffer.from(binary);
  unchecked.writeUInt16LE(0, 8); // CRC32 → None in file header
  assert.equal(await attempt(page, "decode", unchecked), "refused");
  assert.equal(await attempt(page, "decode", binary.subarray(0, -1)), "refused");
  assert.equal(await attempt(page, "decode", text), "refused");
  assert.equal(await attempt(page, "encode", binary), "refused");
  const decoded = await compare(page, "decode", binary, await load("decoded"));
  const encoded = await compare(page, "encode", text, await load("encoded"));
  const roundtrip = await compare(page, "decode", encoded, await load("roundtrip"));
  const original = text.toString();
  const lines = commands(original);
  assert.ok(lines.length > 500);
  const metadata = original.split("\n").filter(line =>
    /^; (printer_settings_id|print_settings_id|filament_settings_id|estimated printing time \(normal mode\)|filament used \[g\]) = /.test(line));
  assert.equal(metadata.length, 5);
  for (const data of [decoded, roundtrip]) {
    const output = data.toString();
    assert.ok(output.includes(`; printer_model = ${model}\n`));
    assert.ok(output.includes(`; binary_gcode = ${data === decoded ? 1 : 0}\n`));
    for (const line of metadata) assert.ok(output.includes(`${line}\n`), line);
    assert.equal(output.match(/^;LAYER_CHANGE$/gm)?.length, 15);
    assert.equal(hash(commands(output).join("\n")), hash(lines.join("\n")), `${model} command drift`);
  }
  console.log(`${model}: ${binary.length} → ${decoded.length}; ${text.length} → ${encoded.length} → ${roundtrip.length}; ${lines.length} commands`);
}

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ offline: true });
  const unexpected = [], closed = [];
  page.on("pageerror", error => unexpected.push(error.message));
  page.on("websocket", socket => unexpected.push(socket.url()));
  page.on("worker", worker => closed.push(worker.waitForEvent("close")));
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && route.request().method() === "GET") {
      if (url.pathname === "/") return route.fulfill({ contentType: "text/html", body: "<title>Prusa test</title>" });
      if (url.pathname === "/worker.mjs") return route.fulfill({ path: "worker.mjs", contentType: "text/javascript" });
      if (url.pathname === "/probe.wasm") return route.fulfill({ path: "probe.wasm" });
      if (url.pathname === "/plan.wasm") return route.fulfill({ path: "plan.wasm" });
    }
    unexpected.push(url.href);
    return route.abort();
  });
  await page.goto(`${origin}/`);
  await geometry(page);
  for (const model of ["COREONEL", "MK4S", "MINIIS"]) await outputs(page, model);
  const controls = await planning(page);
  if (process.env.PRUSA_SURFACE === "1") await observeSurfaces(page, controls);
  await Promise.all(closed);
  assert.equal(page.workers().length, 0);
  assert.deepEqual(unexpected, []);
  console.log(`Chromium ${browser.version()} offline, ${closed.length} workers closed, module ${pin}, planner ${planPin}`);
} finally {
  await browser.close();
}
