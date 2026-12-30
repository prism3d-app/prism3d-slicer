import { expect, test } from "bun:test";
import { capacity, digest, exercise, planCapacity, request, selection, verify } from "./verify.mjs";

const settings = Uint8Array.of(1, 2, 3, 4);
const chains = { "filament:F": "f", "print:P": "p", "printer:M": "m" };
const provenance = { catalog: "catalog", source: "source" };
const row = { chains, bytes: settings.length, gcode: await digest(settings) };
const measurements = { provenance, rows: { COREONEL: row } };

async function fixture(change = {}) {
  const metadata = Buffer.from(JSON.stringify({
    chains, format: "gcode", model: "COREONEL", nozzleMicrons: 400,
    overrides: {}, overridesSha256: await digest(Buffer.from("{}")),
    profiles: { filament: ["F"], print: "P", printer: "M" }, provenance,
    settingsBytes: row.bytes, settingsSha256: row.gcode, ...change,
  }));
  const size = Buffer.alloc(4);
  size.writeUInt32LE(metadata.length);
  return Buffer.concat([Buffer.from("prusa-stock-v1\0"), size, metadata, settings]);
}

async function pins(envelope) {
  return { COREONEL: { gcode: await digest(envelope) } };
}

test("configuration worker verifies exact selection and independent envelope and payload pins", async () => {
  const envelope = await fixture();
  const expected = await pins(envelope);
  const output = await verify(0, envelope, measurements, expected);
  expect([...output]).toEqual([...settings]);
  expect(await verify(1, envelope, measurements, expected)).toBe("snapshot");
  expect(await verify(0, new Uint8Array(capacity + 1), measurements, expected)).toBe("input");
  for (const index of [-1, 0.5, 6, 2 ** 32]) expect(() => selection(index, measurements)).toThrow();
  envelope[envelope.length - 1] ^= 1;
  expect(await verify(0, envelope, measurements, expected)).toBe("snapshot");
  expect(await verify(0, envelope, measurements, await pins(envelope))).toBe("settings");
});

test("an envelope digest alone cannot authorize substituted provenance or settings", async () => {
  for (const change of [
    { model: "MK4S" }, { format: "bgcode" }, { nozzleMicrons: 600 }, { overrides: { speed: 1 } },
    { provenance: { ...provenance, source: "other" } }, { chains: { ...chains, "print:P": "other" } },
    { profiles: { filament: ["Prusament PLA @HF0.4"], print: "P", printer: "M" } },
    { settingsBytes: 3 }, { settingsSha256: "other" }, { extra: true },
  ]) {
    const envelope = await fixture(change);
    expect(await verify(0, envelope, measurements, await pins(envelope))).toBe("identity");
  }
});

function moduleFixture() {
  const memory = { buffer: new ArrayBuffer(16 * 1024 * 1024) };
  const calls = [];
  let ptr = 0;
  return {
    calls, memory, input: () => 8, output: () => ptr, _initialize() {},
    exercise(index, size, limit) {
      const input = new Uint8Array(memory.buffer, 8, size);
      expect([...input]).toEqual([...settings]);
      input.fill(0);
      calls.push([index, limit]);
      ptr = 0;
      if (index !== 2) return -1;
      if (limit < size) return -2;
      ptr = 1024;
      new Uint8Array(memory.buffer, ptr, size).set(settings);
      return size;
    },
  };
}

test("same-instance recovery requires fresh copies, refusal, two limits and an exact retry", () => {
  const wasm = moduleFixture();
  expect(exercise(wasm, 2, settings)).toEqual(settings);
  expect(wasm.calls).toEqual([[2, capacity], [3, capacity], [2, 0], [2, 3], [2, 4]]);
});

test("the stock operation selects only the requested placement and profile", () => {
  for (let i = 0; i < 6; ++i) {
    expect(request(i)).toEqual({ code: i, index: i, planning: false });
    for (const code of [i, i + 6])
      expect(request(`stock:${code}`)).toEqual({ code, index: i, planning: true });
  }
  for (const op of ["stock:12", "stock:01", "stock:-1", "1", null]) expect(() => request(op)).toThrow();
});

test("stock plans use their own length and 128 KiB cap, not the settings length", () => {
  const wasm = moduleFixture();
  const size = capacity + 1;
  wasm.exercise = (code, _bytes, limit) => {
    wasm.calls.push([code, limit]);
    if (code !== 8) return -1;
    return limit < size ? -2 : size;
  };
  wasm.output = () => wasm.calls.at(-1)[0] === 8 && wasm.calls.at(-1)[1] >= size ? 1024 : 0;
  expect(exercise(wasm, 8, settings, true)).toHaveLength(size);
  expect(wasm.calls).toEqual([[8, planCapacity], [9, planCapacity], [8, 0], [8, size - 1], [8, size]]);
});

test("only -3 with a null output pointer is outside the bed", () => {
  const wasm = moduleFixture();
  for (const [code, expected] of [[-1, "refused"], [-2, "limit"], [-3, "outside bed"]]) {
    wasm.exercise = () => code;
    expect(exercise(wasm, 10, settings, true)).toBe(expected);
  }
  wasm.output = () => 1024;
  expect(() => exercise(wasm, 10, settings, true)).toThrow("invalid result");
});

test("reject stale outputs, memory drift and changed retries", () => {
  const stale = moduleFixture();
  stale.output = () => 1024;
  expect(() => exercise(stale, 2, settings)).toThrow("invalid result");
  const changed = moduleFixture();
  const run = changed.exercise;
  changed.exercise = (...args) => {
    const size = run(...args);
    if (changed.calls.length === 5) new Uint8Array(changed.memory.buffer)[1024] ^= 1;
    return size;
  };
  expect(exercise(changed, 2, settings)).toBe("recovery");
  const small = moduleFixture();
  small.memory.buffer = new ArrayBuffer(4096);
  expect(() => exercise(small, 2, settings)).toThrow("memory");
});
