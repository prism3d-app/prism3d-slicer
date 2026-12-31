import { readFile } from "node:fs/promises";
import { chromium } from "playwright";
import { runWorker } from "./run-worker.mjs";
import { capacity, digest, planCapacity, selection } from "./verify.mjs";
import measurements from "./measurements.json" with { type: "json" };

const origin = "https://prusa.invalid";
const pin = (await readFile("config.sha256", "utf8")).split(" ")[0];
const planning = process.argv[2] === "--stock-plan";
const arch = process.arch === "x64" ? "amd64" : process.arch;
if (planning && (process.platform !== "linux" || arch !== process.env.EXPECTED_ARCH))
  throw Error("unexpected stock planner host");

function frameSize(pending, index) {
  // Six envelope/control pairs, then only the ten accepted stock plans.
  if (index >= (planning ? 22 : 12)) throw Error("extra private frame");
  const size = pending.readUInt32LE();
  const limit = index < 12 ? capacity : planCapacity;
  if (!size || size > limit) throw Error("invalid private frame size");
  return size;
}

async function* frames(stream) {
  let pending = Buffer.alloc(0);
  let count = 0;
  for await (const chunk of stream) {
    pending = Buffer.concat([pending, chunk]);
    while (pending.length >= 4) {
      const size = frameSize(pending, count);
      if (pending.length < 4 + size) break;
      ++count;
      yield pending.subarray(4, 4 + size);
      pending = pending.subarray(4 + size);
    }
  }
  if (pending.length) throw Error("truncated configuration frame");
}

async function attempt(page, op, envelope, expectedPin = pin) {
  const reply = await page.evaluate(runWorker, { op, base64: envelope.toString("base64"), pin: expectedPin });
  return reply.error ?? Buffer.from(reply.output, "base64");
}

async function refusals(page, envelope) {
  const damaged = Buffer.from(envelope);
  damaged[damaged.length - 1] ^= 1;
  if (await attempt(page, 0, damaged) !== "snapshot") throw Error("accepted modified snapshot");
  if (await attempt(page, 1, envelope) !== "snapshot") throw Error("accepted wrong format");
  if (await attempt(page, 0, envelope, "0".repeat(64)) !== "module") throw Error("accepted wrong module");
}

async function compare(page, index, envelope, native) {
  const { model, format, row } = selection(index, measurements);
  const label = `${model} ${format}`;
  if (native.length !== row.bytes || await digest(native) !== row[format])
    throw Error(`${label}: invalid native control`);
  const output = await attempt(page, index, envelope);
  if (!Buffer.isBuffer(output)) throw Error(`${label}: ${output}`);
  if (!output.equals(native)) {
    const offset = native.findIndex((value, i) => value !== output[i]);
    throw Error(`${label}: settings differ at byte ${offset < 0 ? native.length : offset}`);
  }
  console.log(`${label} exact ${native.length} bytes ${row[format]}, refusal, limits and recovery passed`);
}

async function configurations(page, input) {
  const envelopes = [];
  for (let index = 0; index < 6; ++index) {
    const envelope = (await input.next()).value;
    const native = (await input.next()).value;
    if (!envelope || !native) throw Error("missing stock selection");
    if (index === 0) await refusals(page, envelope);
    await compare(page, index, envelope, native);
    if (planning) envelopes.push(envelope);
  }
  return envelopes;
}

async function replay(page) {
  const input = frames(process.stdin);
  const envelopes = await configurations(page, input);
  if (planning) {
    const { compareStock, verifyStockDigests } = await import("./stock/compare.mjs");
    const stockPin = (await readFile("plan-stock.sha256", "utf8")).split(" ")[0];
    const run = (code, expectedPin = stockPin) =>
      attempt(page, `stock:${code}`, envelopes[code % 6], expectedPin);
    if (await run(0, pin) !== "module") throw Error("accepted configuration pin as planner");
    console.log(`Verified distinct stock planner pin ${stockPin}`);
    const digests = await compareStock(input, run, index => selection(index, measurements));
    verifyStockDigests(digests);
    console.log(`Stock plan controls matched #173 on linux/${arch}`);
  }
  if (!(await input.next()).done) throw Error("extra private frame");
}

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ offline: true });
  const closed = [];
  let unexpected = false;
  page.on("pageerror", () => { unexpected = true; });
  page.on("websocket", () => { unexpected = true; });
  page.on("worker", worker => closed.push(worker.waitForEvent("close")));
  const files = ["worker.mjs", "verify.mjs", "config.wasm", "measurements.json", "snapshots.json"];
  if (planning) files.push("plan-stock.wasm");
  await page.route("**/*", route => {
    const request = route.request();
    if (request.method() === "GET") {
      if (request.url() === `${origin}/`) return route.fulfill({ contentType: "text/html", body: "<title>Config</title>" });
      const path = files.find(file => request.url() === `${origin}/${file}`);
      if (path) return route.fulfill({ path });
    }
    unexpected = true;
    return route.abort();
  });
  await page.goto(`${origin}/`);
  await replay(page);
  await Promise.all(closed);
  if (unexpected || closed.length !== (planning ? 22 : 9) || page.workers().length)
    throw Error("unexpected browser activity");
  console.log(`Chromium ${browser.version()} offline, ${closed.length} workers closed, configuration module ${pin}`);
} finally {
  await browser.close();
}
