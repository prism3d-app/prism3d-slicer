import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { copyFile, mkdir, mkdtemp, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { run } from "../../../engines/orca-adapter/slice-plate.mjs";

const request = { index: 3, plate: { id: "caller-plate" }, overrides: { distributionId: "orca" } };

async function files(t) {
  const dir = await mkdtemp(join(tmpdir(), "orca-prepared-run-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const json = join(dir, "request.json");
  const mesh = join(dir, "caller=mesh.bin");
  const output = join(dir, "plate.gcode");
  await writeFile(json, JSON.stringify(request));
  await writeFile(mesh, Buffer.alloc(36, 1));
  return { dir, json, mesh, output, args: [json, output, `shell=${mesh}`] };
}

function success(gcode = "; piñata\nG28\n") {
  return {
    gcode,
    result: {
      recipe: { plateSha256: "a".repeat(64) },
      output: { bytes: Buffer.byteLength(gcode), sha256: createHash("sha256").update(gcode).digest("hex") },
    },
    events: [{ op: "progress", percent: 100 }, { op: "warning", code: "example", message: "A warning" }],
    estimates: { grams: null, seconds: 42 },
  };
}

async function noOutput(dir, output) {
  await assert.rejects(readFile(output), { code: "ENOENT" });
  assert.ok((await readdir(dir)).every(name => !name.startsWith(".orca-slice-")));
}

test("forwards separate handles and writes only the verified UTF-8 bytes", async t => {
  const { mesh, output, args } = await files(t);
  const second = Buffer.alloc(4095 * 36, 2);
  await writeFile(`${mesh}.2`, second);
  const completed = success();
  const receipt = await run([...args, `support=${mesh}.2`], async (job, meshes) => {
    assert.deepEqual(job, request);
    assert.deepEqual(meshes, new Map([["shell", Buffer.alloc(36, 1)], ["support", second]]));
    return completed;
  });
  assert.deepEqual(await readFile(output), Buffer.from(completed.gcode));
  assert.deepEqual(receipt, {
    index: request.index, result: completed.result, estimates: completed.estimates,
    warnings: [completed.events[1]],
  });
});

test("rejects invalid control and mesh inputs without launching the SDK", async t => {
  const { dir, json, mesh, output, args } = await files(t);
  const offline = () => assert.fail("must not launch Chromium");
  await assert.rejects(run(args.slice(0, 2), offline), /Usage/);
  for (const [control, expected] of [
    ["{", /UTF-8 JSON/],
    [Buffer.from([0xff]), /UTF-8 JSON/],
    [JSON.stringify({ ...request, index: 0.5 }), /nonnegative catalog row/],
    [JSON.stringify({ ...request, limit: 1 }), /contain index/],
    [Buffer.alloc(1024 ** 2 + 1), /1048576-byte limit/],
  ]) {
    await writeFile(json, control);
    await assert.rejects(run(args, offline), expected);
  }
  await writeFile(json, JSON.stringify(request));
  await assert.rejects(run([...args, `shell=${mesh}`], offline), /Duplicate mesh handle/);
  await assert.rejects(run([json, output, `../shell=${mesh}`], offline), /protocol handle/);
  for (const [size, expected] of [[0, /nonempty regular file/], [37, /whole 36-byte triangles/],
    [4096 * 36 + 1, /147456-byte limit/]]) {
    await writeFile(mesh, Buffer.alloc(size));
    await assert.rejects(run(args, offline), expected);
  }
  await writeFile(mesh, Buffer.alloc(4096 * 36));
  const second = `${mesh}.2`;
  await writeFile(second, Buffer.alloc(36));
  await assert.rejects(run([...args, `support=${second}`], offline), /0-byte limit/);
  await noOutput(dir, output);
});

test("SDK refusal or inconsistent output leaves no destination", async t => {
  const { dir, output, args } = await files(t);
  const lengthMismatch = success();
  lengthMismatch.result.output.bytes--;
  const digestMismatch = success();
  digestMismatch.result.output.sha256 = "0".repeat(64);
  for (const [row, expected] of [
    [{ ...success(), failure: "limit", sdkReason: "engine" }, /Slice refused: limit \(engine\)/],
    [lengthMismatch, /byte length/],
    [digestMismatch, /result digest/],
    [success(" ".repeat(512 * 1024 + 1)), /output limit/],
  ]) {
    await assert.rejects(run(args, async () => row), expected);
    await noOutput(dir, output);
  }
});

test("preserves existing destinations, including a path created during slicing", async t => {
  const { dir, output, args } = await files(t);
  await assert.rejects(run(args, async () => {
    await writeFile(output, "first writer");
    return success();
  }), { code: "EEXIST" });
  assert.equal(await readFile(output, "utf8"), "first writer");
  await assert.rejects(run(args, () => assert.fail("must not launch Chromium")), /Output already exists/);
  assert.equal(await readFile(output, "utf8"), "first writer");
  assert.ok((await readdir(dir)).every(name => !name.startsWith(".orca-slice-")));
});

test("the CLI refuses altered assets before needing a browser", async t => {
  const { dir, output, args } = await files(t);
  const adapter = join(dir, "engines/orca-adapter");
  const target = join(dir, "target/orca-adapter");
  const repo = new URL("../../../", import.meta.url);
  await mkdir(adapter, { recursive: true });
  await mkdir(target, { recursive: true });
  for (const name of ["slice-plate.mjs", "upstream.sha256"]) {
    await copyFile(new URL(`engines/orca-adapter/${name}`, repo), join(adapter, name));
  }
  await writeFile(join(target, "catalog.json"), "altered bytes");
  // Run the real CLI and Python lock reader with no Playwright or generated artifacts.
  await assert.rejects(promisify(execFile)(process.execPath, [join(adapter, "slice-plate.mjs"), ...args], {
    cwd: tmpdir(), env: { ...process.env, PYTHONPATH: fileURLToPath(repo) }, timeout: 15_000,
  }), {
    code: 1, stdout: "", stderr: /^Orca artifact does not match the reviewed lock: catalog\.json\s*$/,
  });
  await noOutput(dir, output);
});
