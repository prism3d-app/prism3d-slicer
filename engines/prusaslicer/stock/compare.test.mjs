import { expect, test } from "bun:test";
import { compareStock, verifyStockDigests } from "./compare.mjs";
import { selection } from "../config/verify.mjs";
import measurements from "../config/measurements.json" with { type: "json" };

function plan(code) {
  const x = code < 6 ? 33e6 : 175e6;
  const words = [];
  for (let layer = 1; layer <= 15; ++layer) {
    words.push(layer * 200, 10, 1, 2, x, 27e6, x + 1, 27e6, 0, 0);
  }
  const bytes = Buffer.alloc(words.length * 4);
  words.forEach((value, i) => bytes.writeInt32LE(value, 4 * i));
  return bytes;
}

const select = index => selection(index, measurements);
const controls = () => Array.from({ length: 10 }, (_, i) => plan(i));
const replay = code => code < 10 ? plan(code) : "outside bed";

test("checks all ten complete plans and only the two MINI edge refusals", async () => {
  const log = [];
  const digests = await compareStock(controls().values(), replay, select, (...args) => log.push(args));
  expect(digests).toEqual(log.slice(0, 10).map(([, entry]) => JSON.parse(entry).sha256));
  // Agreement between synthetic native and browser results is not enough.
  expect(() => verifyStockDigests(digests)).toThrow("stock plan control");
  expect(log.length).toBe(12);
  expect(log.slice(0, 10).every(([, entry]) => JSON.parse(entry).exact)).toBe(true);
  expect(log[10][0]).toContain("MINIIS gcode X=175: outside bed (-3)");
  expect(log[11][0]).toContain("MINIIS bgcode X=175: outside bed (-3)");
});

test("require the historical plan for each accepted placement, not just matching planners", () => {
  const center = "63521e11a4f9c8c573ca78dd8c34957728ee483f89f803bd642dff3846a4f5e1";
  const mini = "7a6cb34d27600a44910b4d5fddfb79dbbdd2c7bd3dd6c40f4269d35d75989c58";
  const edge = "4740ca4695139652d12d0eee177f5bd36ee7b26138a830a4f39bcaba6983049e";
  const expected = [center, center, center, center, mini, mini, edge, edge, edge, edge];
  verifyStockDigests(expected);
  for (const bad of [expected.slice(1), [...expected, edge], expected.with(4, center), expected.with(9, center)]) {
    expect(() => verifyStockDigests(bad)).toThrow("stock plan control");
  }
});

test.each(["refused", "limit", "configuration worker failure", plan(6)])(
  "other statuses and a valid plan cannot stand in for a MINI bed refusal",
  async status => {
    const run = code => code === 10 ? status : replay(code);
    await expect(compareStock(controls().values(), run, select, () => {})).rejects.toThrow("expected MINI");
  },
);

test("a bed refusal is not accepted for the larger beds", async () => {
  const run = code => code === 8 ? "outside bed" : replay(code);
  await expect(compareStock(controls().values(), run, select, () => {})).rejects.toThrow("MK4S gcode X=175");
});

test("reject layer count, incorrect placement and missing controls even when both sides agree", async () => {
  for (const bad of [plan(6).subarray(40), plan(0), undefined]) {
    const native = controls();
    native[6] = bad;
    const run = code => code === 6 ? bad : replay(code);
    await expect(compareStock(native.values(), run, select, () => {})).rejects.toThrow();
  }
});

test("report drift across selections without accepting changed bytes or malformed output", async () => {
  const log = [];
  const run = code => {
    const bytes = replay(code);
    if (code === 0) bytes[16] ^= 1;
    if (code === 9) return bytes.subarray(4);
    return bytes;
  };
  await expect(compareStock(controls().values(), run, select, (...args) => log.push(args)))
    .rejects.toThrow("stock plan drift");
  expect(log).toHaveLength(12);
  expect(JSON.parse(log[0][1]).changed).toEqual(["1:walls"]);
  expect(JSON.parse(log[9][1]).malformed).toBe(true);
});
