// The selection ordinal belongs to the harness, not the envelope.
export const capacity = 32 * 1024;
export const planCapacity = 128 * 1024;
const models = ["COREONEL", "MK4S", "MINIIS"];
const formats = ["gcode", "bgcode"];
const encode = text => new TextEncoder().encode(text);

export async function digest(bytes) {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return Array.from(hash, byte => byte.toString(16).padStart(2, "0")).join("");
}

export function selection(index, measurements) {
  if (!Number.isInteger(index) || index < 0 || index >= 6) throw Error("selection");
  const model = models[Math.floor(index / 2)], format = formats[index % 2];
  return { model, format, row: measurements.rows[model] };
}

export function request(op) {
  if (typeof op === "number") return { code: op, index: op, planning: false };
  if (typeof op !== "string" || !/^stock:([0-9]|1[01])$/.test(op)) throw Error("input");
  // Codes 6–11 move the box, never change the selected profile.
  const code = Number(op.slice(6));
  return { code, index: code % 6, planning: true };
}

function profile(chains, kind) {
  const prefix = `${kind}:`;
  const keys = Object.keys(chains).filter(key => key.startsWith(prefix));
  if (keys.length !== 1) throw Error("profile");
  return keys[0].slice(prefix.length);
}

// Reconstruct the exact sorted-key metadata from trusted measurements.
// Never parse candidate JSON for an ID, digest, length or override.
function sorted(_key, value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return value;
  return Object.fromEntries(Object.keys(value).sort().map(key => [key, value[key]]));
}

async function expectedHeader(model, format, row, provenance) {
  const { chains } = row;
  const profiles = {
    printer: profile(chains, "printer"), print: profile(chains, "print"),
    filament: [profile(chains, "filament")],
  };
  const metadata = encode(JSON.stringify({
    provenance, model, format, profiles, chains, nozzleMicrons: 400,
    overrides: {}, overridesSha256: await digest(encode("{}")),
    settingsBytes: row.bytes, settingsSha256: row[format],
  }, sorted));
  const magic = encode("prusa-stock-v1\0");
  const header = new Uint8Array(magic.length + 4 + metadata.length);
  header.set(magic);
  new DataView(header.buffer).setUint32(magic.length, metadata.length, true);
  header.set(metadata, magic.length + 4);
  return header;
}

export async function verify(index, bytes, measurements, snapshots) {
  const { model, format, row } = selection(index, measurements);
  if (!(bytes instanceof Uint8Array) || !bytes.length || bytes.length > capacity) return "input";
  if (await digest(bytes) !== snapshots[model][format]) return "snapshot";
  const header = await expectedHeader(model, format, row, measurements.provenance);
  if (!header.every((value, i) => bytes[i] === value)) return "identity";
  const settings = bytes.subarray(header.length);
  if (settings.length !== row.bytes || await digest(settings) !== row[format]) return "settings";
  return settings;
}

function call(wasm, memory, index, settings, limit) {
  new Uint8Array(memory, wasm.input(), settings.length).set(settings);
  const size = wasm.exercise(index, settings.length, limit);
  const ptr = wasm.output();
  if (memory !== wasm.memory.buffer || size > limit || (size > 0) !== (ptr !== 0))
    throw Error("invalid result");
  if (size === -1) return "refused";
  if (size === -2) return "limit";
  if (size === -3) return "outside bed";
  if (size <= 0) throw Error("unknown status");
  return new Uint8Array(memory, ptr, size).slice();
}

function initialize(wasm) {
  wasm._initialize();
  const memory = wasm.memory.buffer;
  if (!(memory instanceof ArrayBuffer) || memory.byteLength !== 16 * 1024 * 1024)
    throw Error("memory");
  return memory;
}

function identical(first, retry) {
  return retry instanceof Uint8Array && first.length === retry.length &&
    first.every((value, i) => retry[i] === value);
}

// One verified payload per instance. First succeed, then require failures to
// clear stale output and a final exact-limit call to recover in that instance.
export function exercise(wasm, index, settings, planning = false) {
  const memory = initialize(wasm);
  const run = (op, limit) => call(wasm, memory, op, settings, limit);
  const maximum = planning ? planCapacity : capacity;
  const initial = run(index, maximum);
  if (typeof initial === "string") return initial;
  if (run(index ^ 1, maximum) !== "refused") return "format refusal";
  const exact = planning ? initial.length : settings.length;
  for (const limit of [0, exact - 1])
    if (run(index, limit) !== "limit") return "limit refusal";
  const retry = run(index, exact);
  return identical(initial, retry) ? retry : "recovery";
}
