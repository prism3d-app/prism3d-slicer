import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { constants } from "node:fs";
import { link, lstat, mkdtemp, open, rm, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath, pathToFileURL } from "node:url";
import { promisify } from "node:util";

const root = fileURLToPath(new URL("../../", import.meta.url));
const origin = "https://orca.invalid";
const usage = "Usage: node engines/orca-adapter/slice-plate.mjs <request.json> <output.gcode> <mesh-handle>=<path>...";
// Protocol control limit and the Orca selection's default input/output limits.
const maxControl = 1024 ** 2;
const triangleBytes = 36;
const maxMesh = 4096 * triangleBytes;
const maxOutput = 512 * 1024;
const maxAsset = 128 * 1024 ** 2; // Separate ceiling for generated local assets.
const hash = bytes => createHash("sha256").update(bytes).digest("hex");

async function readBounded(path, limit, label) {
  // A caller path can be a pipe. Check the opened descriptor without waiting
  // for a writer, then read at most the observed size plus one byte.
  const file = await open(path, constants.O_RDONLY | constants.O_NONBLOCK);
  try {
    const stat = await file.stat();
    const { size } = stat;
    if (!stat.isFile() || size < 1 || size > limit) {
      throw Error(`${label} must be a nonempty regular file within the ${limit}-byte limit`);
    }
    const buffer = Buffer.alloc(size + 1);
    let length = 0;
    while (length < buffer.length) {
      const { bytesRead } = await file.read(buffer, length, buffer.length - length);
      if (!bytesRead) break;
      length += bytesRead;
    }
    if (length !== size) throw Error(`${label} changed size while reading`);
    return buffer.subarray(0, size);
  } finally {
    await file.close();
  }
}

const object = value => value !== null && typeof value === "object" && !Array.isArray(value);

async function readRequest(path) {
  const bytes = await readBounded(path, maxControl, "Request");
  let request;
  try {
    request = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  } catch {
    throw Error("Request must be UTF-8 JSON");
  }
  if (!object(request) || Object.keys(request).length !== 3 ||
      !Number.isSafeInteger(request.index) || request.index < 0 ||
      !object(request.plate) || !object(request.overrides)) {
    throw Error("Request must contain index (a nonnegative catalog row), plate and overrides");
  }
  return request;
}

async function readMeshes(args) {
  const meshes = new Map();
  let remaining = maxMesh;
  for (const arg of args) {
    const split = arg.indexOf("=");
    const handle = arg.slice(0, split);
    if (split < 1 || split === arg.length - 1 || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(handle)) {
      throw Error("Each mesh argument must be a protocol handle followed by =<path>");
    }
    if (meshes.has(handle)) throw Error(`Duplicate mesh handle: ${handle}`);
    const bytes = await readBounded(arg.slice(split + 1), remaining, `Mesh ${handle}`);
    if (bytes.length % triangleBytes) throw Error(`Mesh ${handle} must contain whole 36-byte triangles`);
    meshes.set(handle, bytes);
    remaining -= bytes.length;
  }
  return meshes;
}

async function offlineAssets() {
  const { stdout } = await promisify(execFile)("python3", ["-B", "-m", "engines.orca-adapter.artifacts"], {
    cwd: root, timeout: 10_000, maxBuffer: 16 * 1024,
  });
  const lock = new Map(stdout.trim().split(/\r?\n/).map(row => row.split("  ").reverse()));
  const assets = new Map([[origin + "/", {
    body: '<script type="module" src="/consumer.js"></script>', contentType: "text/html",
  }]]);
  const pins = {};
  for (const [file, pin, contentType] of [
    ["catalog.json", "catalog", "application/json"],
    ["plate.mjs"], // Bundled into test.worker.js; check the lock but don't serve it.
    ["plate.wasm", "wasm", "application/wasm"],
    ["test.worker.js", "worker", "text/javascript"],
  ]) {
    const bytes = await readBounded(join(root, "target/orca-adapter", file), maxAsset, file);
    const digest = lock.get(file);
    if (hash(bytes) !== digest) throw Error(`Orca artifact does not match the reviewed lock: ${file}`);
    if (pin) {
      pins[pin] = digest;
      assets.set(`${origin}/${file}`, { body: bytes, contentType });
    }
  }
  const bundle = await readBounded(join(root, "target/sdk-browser/orca/consumer.js"), maxAsset, "Packed SDK bundle");
  assets.set(origin + "/consumer.js", { body: bundle, contentType: "text/javascript" });
  return { assets, pins };
}

async function sliceOffline({ index, plate, overrides }, meshes) {
  const { assets, pins } = await offlineAssets();
  const { chromium } = await import("playwright");
  const browser = await chromium.launch();
  const deadline = new AbortController();
  try {
    const context = await browser.newContext({ offline: true, serviceWorkers: "block", acceptDownloads: false });
    let unexpected = false;
    await context.route("**/*", route => {
      const asset = assets.get(route.request().url());
      if (asset && route.request().method() === "GET") return route.fulfill(asset);
      unexpected = true;
      return route.abort();
    });
    await context.routeWebSocket("**/*", socket => {
      unexpected = true;
      return socket.close();
    });
    const page = await context.newPage();
    await page.goto(origin + "/");
    // Transfer mesh bytes separately from the plate, without exposing any paths.
    const encoded = Array.from(meshes, ([handle, bytes]) => [handle, bytes.toString("base64")]);
    const evaluation = page.evaluate(([pins, index, job, encoded]) =>
      window.slicePrepared(pins, index, job, new Map(encoded.map(([handle, bytes]) =>
        [handle, Uint8Array.from(atob(bytes), c => c.charCodeAt(0))]))),
    [pins, index, { plate, overrides }, encoded]);
    // Leave the SDK's 60-second job deadline time to dispose of its worker.
    const row = await Promise.race([evaluation, delay(75_000, undefined, { signal: deadline.signal, ref: false }).then(() => {
      throw Error("Browser did not finish the slice before its deadline");
    })]);
    if (unexpected) throw Error("Browser attempted to access an unexpected resource");
    return row;
  } finally {
    deadline.abort();
    await browser.close();
  }
}

async function commitFile(output, bytes) {
  // Publish a complete file atomically; link refuses an existing destination,
  // even if it appeared while slicing. The staging file is on the same volume.
  const staging = await mkdtemp(join(dirname(output), ".orca-slice-"));
  try {
    const file = join(staging, "output");
    await writeFile(file, bytes, { flag: "wx", mode: 0o600 });
    await link(file, output);
  } finally {
    await rm(staging, { recursive: true, force: true });
  }
}

function outputBytes(row) {
  if (row?.failure !== undefined) {
    throw Error(`Slice refused: ${row.failure}${row.sdkReason ? ` (${row.sdkReason})` : ""}`);
  }
  const length = typeof row?.gcode === "string" ? Buffer.byteLength(row.gcode) : 0;
  if (length < 1 || length > maxOutput || length !== row?.result?.output?.bytes) {
    throw Error("G-code does not match the SDK result byte length or output limit");
  }
  const bytes = Buffer.from(row.gcode);
  if (hash(bytes) !== row.result.output.sha256) throw Error("G-code does not match the SDK result digest");
  return bytes;
}

async function requireNewOutput(output) {
  await lstat(output).then(
    () => { throw Error("Output already exists"); },
    error => { if (error.code !== "ENOENT") throw error; },
  );
}

// Only an importing test can substitute the runner. The CLI always uses Chromium.
export async function run([requestPath, outputPath, ...meshArgs], slice = sliceOffline) {
  if (!requestPath || !outputPath || !meshArgs.length) throw Error(usage);
  const output = resolve(outputPath);
  await requireNewOutput(output);
  const request = await readRequest(requestPath);
  const meshes = await readMeshes(meshArgs);
  const row = await slice(request, meshes);
  const bytes = outputBytes(row);
  const receipt = {
    index: request.index, result: row.result, estimates: row.estimates,
    warnings: row.events.filter(event => event.op === "warning"),
  };
  await commitFile(output, bytes);
  return receipt;
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    console.log(JSON.stringify(await run(process.argv.slice(2))));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
