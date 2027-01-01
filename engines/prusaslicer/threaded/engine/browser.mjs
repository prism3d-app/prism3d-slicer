import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "playwright";

assert.equal(process.argv.length, 3, "expected one built artifact directory");
const root = process.argv[2];
const origin = "https://prusa-headless.invalid";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const inputs = await Promise.all(["PrusaResearch.ini", "box.stl"].map(file => readFile(join(root, file))));
assert.equal(sha(inputs[0]), "a6155d92471d3b0ae11bed051bb04a4c1157fd6b05fef22416eafd12bce9c839");
assert.equal(sha(inputs[1]), "6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3");
const files = {
  "/data/vendor/PrusaResearch.ini": inputs[0].toString("base64"),
  "/data/PrusaSlicer.ini": Buffer.from("[vendor:PrusaResearch]\nmodel:MINIIS = 0.4\n").toString("base64"),
  "/box.stl": inputs[1].toString("base64"),
};
const modules = new Map(await Promise.all(["/prusa-slicer.mjs", "/prusa-slicer.wasm"].map(async name =>
  [name, await readFile(join(root, name.slice(1)))])));

async function invoke({ args, inputs, output }) {
  if (!crossOriginIsolated || typeof SharedArrayBuffer === "undefined")
    throw Error("Expected isolated Chromium with pthreads");
  const { default: create } = await import("/prusa-slicer.mjs");
  let module;
  const logs = [];
  const append = line => { if (logs.length < 64) logs.push(line.slice(0, 300)); };
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(Error(`Prusa CLI timeout: ${logs.join("\n")}`)), 45_000);
    const fail = error => { clearTimeout(timeout); reject(error); };
    const finish = code => {
      clearTimeout(timeout);
      try {
        if (code !== 0) throw Error(`Prusa CLI exited ${code}:\n${logs.join("\n")}`);
        const fs = module.FS;
        const { mode, size } = fs.stat(output);
        if (!fs.isFile(mode) || size < 1 || size > 512 * 1024)
          throw Error(`Missing or oversized ${output}`);
        const text = fs.readFile(output, { encoding: "utf8" });
        if (text.includes("\0")) throw Error(`Unexpected NUL in ${output}`);
        resolve(text);
      } catch (error) { reject(error); }
    };
    create({ noInitialRun: true, print: append, printErr: append, onExit: finish, onAbort: fail }).then(instance => {
      module = instance;
      const fs = module.FS;
      fs.mkdirTree("/data/vendor");
      fs.mkdirTree("/bin");
      // Boost.DLL reads this Linux path to locate the CLI resources.
      // Provide the same layout in the private browser filesystem.
      fs.writeFile("/bin/prusa-slicer", "");
      fs.symlink("/bin/prusa-slicer", "/proc/self/exe");
      for (const [path, data] of Object.entries(inputs))
        fs.writeFile(path, Uint8Array.from(atob(data), char => char.charCodeAt(0)));
      module.callMain(args);
    }).catch(fail);
  });
}

const browser = await chromium.launch();
try {
  const context = await browser.newContext({ offline: true, serviceWorkers: "block" });
  const denied = [];
  const headers = {
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Embedder-Policy": "require-corp",
    "Content-Security-Policy": "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'",
  };
  await context.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && route.request().method() === "GET") {
      if (url.pathname === "/")
        return route.fulfill({ body: "<!doctype html><title>PrusaSlicer CLI test</title>", headers, contentType: "text/html" });
      const bytes = modules.get(url.pathname);
      if (bytes) return route.fulfill({ body: bytes, headers,
        contentType: url.pathname.endsWith(".wasm") ? "application/wasm" : "text/javascript" });
    }
    denied.push(url.href);
    return route.abort();
  });
  const page = await context.newPage();
  await page.goto(`${origin}/`);
  const settings = await page.evaluate(invoke, {
    args: ["--datadir", "/data", "--printer-profile", "Original Prusa MINI & MINI+ Input Shaper",
      "--print-profile", "0.20mm SPEED @MINIIS 0.4", "--material-profile", "Prusament PLA @MINIIS", "--save", "/effective.ini"],
    inputs: files, output: "/effective.ini",
  });
  assert.match(settings, /^printer_model = MINIIS$/m);
  assert.match(settings, /^nozzle_diameter = 0\.4$/m);
  assert.match(settings, /^layer_height = 0\.2$/m);
  assert.match(settings, /^post_process = *(?:"")?$/m);
  await page.goto(`${origin}/`);
  const gcode = await page.evaluate(invoke, {
    args: ["--datadir", "/data", "--load", "/effective.ini", "--dont-arrange",
      "--no-binary-gcode", "--export-gcode", "--output", "/box.gcode", "/box.stl"],
    inputs: { ...files, "/effective.ini": Buffer.from(settings).toString("base64") }, output: "/box.gcode",
  });
  const lines = gcode.split("\n");
  const layers = lines.filter(line => line === ";LAYER_CHANGE").length;
  const estimates = lines.filter(line => line.startsWith("; estimated printing time"));
  assert.match(gcode, /^; generated by PrusaSlicer 2\.9\.8\b/m);
  assert.equal(layers, 15);
  assert.ok(estimates.length);
  assert.ok(gcode.endsWith("\n"));
  assert.match(gcode, /^G1 .* E[0-9.]/m);
  assert.deepEqual(denied, []);
  console.log(JSON.stringify({
    scope: "prusa-headless-wasm-standalone", chromium: browser.version(), layers, estimates,
    catalogSha256: sha(inputs[0]), fixtureSha256: sha(inputs[1]), effectiveSettingsSha256: sha(settings),
    bytes: Buffer.byteLength(gcode), outputSha256: sha(gcode),
    commandSha256: sha(lines.filter(line => line && !line.startsWith(";")).join("\n")),
    wasmSha256: sha(modules.get("/prusa-slicer.wasm")),
  }));
} finally {
  await browser.close();
}
