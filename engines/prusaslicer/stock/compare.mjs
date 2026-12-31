import { createHash } from "node:crypto";
import { isDeepStrictEqual } from "node:util";
import { readPlan } from "../wasm/plan-trace.mjs";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");

// Validate the control independently of byte equality. A repeated center
// plan must not satisfy both placements, even if both planners agree.
function inspect(bytes, x) {
  const layers = readPlan(bytes);
  for (const { walls } of layers) {
    const [px, py] = walls.paths[0][0];
    if (px < x * 1e6 || px > (x + 10) * 1e6 || py < 27e6 || py > 35e6)
      throw Error("incorrect stock placement");
  }
  return layers;
}

function drift(expected, native, output) {
  const first = native.findIndex((byte, i) => output[i] !== byte);
  const firstByte = first < 0 ? native.length : first;
  try {
    const actual = readPlan(output);
    const changed = [];
    for (const [i, layer] of expected.entries()) {
      for (const field of ["walls", "fill"]) {
        if (!isDeepStrictEqual(layer[field], actual[i][field]))
          changed.push(`${i + 1}:${field}`);
      }
    }
    return { firstByte, changed };
  } catch {
    return { firstByte, malformed: true };
  }
}

async function comparePlan(input, run, code, label, x, log) {
  const native = (await input.next()).value;
  if (!native) throw Error(`${label}: missing native plan`);
  const layers = inspect(native, x);
  const output = await run(code);
  if (!Buffer.isBuffer(output)) throw Error(`${label}: ${output}`);
  const exact = native.equals(output);
  const sha256 = hash(output);
  log("stock plan", JSON.stringify({
    label, layers: layers.length, exact, bytes: output.length, sha256,
    ...(!exact && { nativeBytes: native.length, nativeSha256: hash(native), ...drift(layers, native, output) }),
  }));
  return exact ? sha256 : null;
}

// The ordered, newline-terminated list of ten plan hashes from #173.
// An identical regression in both the native and WASM planners must fail.
export function verifyStockDigests(digests) {
  if (hash(digests.join("\n") + "\n") !== "ba44c941376e86b7c79f79f9fa38a3f102156366775e96498162bc14f730b313")
    throw Error("stock plan control differs from #173");
}

export async function compareStock(input, run, selection, log = console.log) {
  const failures = [];
  const digests = [];
  for (let code = 0; code < 12; ++code) {
    const { model, format } = selection(code % 6);
    const x = code < 6 ? 33 : 175;
    const label = `${model} ${format} X=${x}`;
    if (code >= 10) {
      if (model !== "MINIIS" || await run(code) !== "outside bed")
        throw Error(`${label}: expected MINI bed refusal (-3)`);
      log(`stock plan ${label}: outside bed (-3)`);
    } else {
      const digest = await comparePlan(input, run, code, label, x, log);
      if (digest) digests.push(digest);
      else failures.push(label);
    }
  }
  if (failures.length) throw Error(`stock plan drift: ${failures.join(", ")}`);
  return digests;
}
