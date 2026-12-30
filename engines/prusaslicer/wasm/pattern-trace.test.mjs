import assert from "node:assert/strict";
import { test } from "bun:test";
import { comparePatterns } from "./pattern-trace.mjs";

// Synthetic surface reports with an empty layer, mixed patterns and two
// calls from a single group. Neither suffix is the other target's plan.
const surface = { native: Buffer.of(7, 8, 1), browser: Buffer.of(9, 8, 2) };
const mono = { group: 0, pattern: "monotonic", useArachne: false };
const ensuring = { group: 1, pattern: "ensuring", useArachne: true };
const layouts = [
  { layer: 1, groupSizes: [], calls: [] },
  { layer: 3, groupSizes: [1], calls: [mono] },
  { layer: 14, groupSizes: [1, 1], calls: [mono, ensuring] },
  { layer: 15, groupSizes: [2], calls: [mono, mono] },
];
const inputs = layouts.map(({ layer, ...layout }) => ({
  layer, name: "fixture", plan: layer > 3 ? "fill differs" : "control",
  classified: null, grouped: null, shift: { native: {}, browser: {} },
  native: layout, browser: layout,
}));

function trace(suffix, changes = {}) {
  const bytes = Buffer.alloc(4096);
  let offset = 0;
  const words = (...values) => {
    for (const value of values) offset = bytes.writeInt32LE(value, offset);
  };
  const cost = value => { offset = bytes.writeFloatLE(value, offset); };
  const real = value => { offset = bytes.writeDoubleLE(value, offset); };
  function chain(c) {
    words(1, 1, 3, 1, 5); // Tag, one region, sweep, low and high intersections.
    cost(4);
    cost(3);
    words(1, c.region ?? 0);
    words(c.ordinal ?? 1, c.index ?? 0, c.advanced ?? 1, 0);
    cost(c.cost ?? 4);
    words(2, 0, 1, 1);
    cost(3);
    words(0, c.winner ?? 2);
    cost(3);
    words(1, c.link ?? 0, c.flipped ?? 1);
  }
  function call({ group, useArachne }, polygon, c) {
    words(group, c.polygon ?? polygon, c.pattern ?? (useArachne ? 20 : 1), Number(useArachne));
    const chains = c.chains ?? (useArachne ? 0 : 1);
    for (let i = 0; i < chains; ++i) chain(c);
    words(0, 0);
    real(c.spacing ?? 0.4);
    if (useArachne) {
      words(0, 1, 2, -1, 5, 7, 0, 2);
      real(0.25);
      real(c.width ?? 0.375);
      words(1, c.end ?? 0);
    } else {
      words(1, c.extra ? 3 : 2, c.x ?? -9, 3, 14, -8);
      if (c.extra) words(0, 0);
      words(0);
    }
  }
  for (const { layer, calls } of layouts) {
    const start = offset;
    words(0, calls.length);
    calls.forEach((item, i) => call(item, i - item.group, changes[layer]?.[i] ?? {}));
    bytes.writeUInt32LE(offset - start - 8, start);
  }
  return Buffer.concat([bytes.subarray(0, offset), suffix]);
}

function compare(changes = {}, reports = inputs) {
  return comparePatterns(reports, surface, {
    native: trace(surface.native), browser: trace(surface.browser, changes),
  });
}

test("search-only changes do not hide the first actual output difference or count as one", () => {
  const reports = compare({
    3: [{ advanced: 0 }],
    14: [{ advanced: 0 }, { width: 0.37500000000000006 }],
    15: [{ chains: 2 }, { x: -8, extra: true, flipped: 0 }],
  });
  assert.deepEqual(reports.map(r => r.firstOutputCall), [null, null, 1, 1]);
  assert.deepEqual(reports[0].calls, []);
  const search = reports[1].calls[0];
  assert.equal(search.searchOnly, true);
  assert.equal(search.search.field, "chains[0].history[0].advanced");
  assert.equal(search.winningLinks, null);
  assert.equal(search.native[0].first.flipped, false);
  assert.deepEqual(search.native[0].winner, { trial: 2, cost: 3, region: 0, flipped: true });
  assert.equal(reports[2].calls[1].output.field, "output.widths[0].values[1]");
  const second = reports[3].calls[1];
  assert.equal(second.polygon, 1);
  assert.equal(second.winningLinks.field, "links[0][0].flipped");
  assert.deepEqual(second.output, { field: "output.lines[0][0].x", native: -9, browser: -8 });
});

test("paths, endpoints and adjusted spacing remain exact even when the search agrees", () => {
  const reports = compare({ 3: [{ extra: true }], 14: [{}, { end: 1 }], 15: [{ spacing: 0.5 }] });
  assert.equal(reports[1].calls[0].output.field, "output.lines[0].length");
  assert.equal(reports[2].calls[1].output.field, "output.widths[0].end");
  assert.equal(reports[3].firstOutputCall, null);
  assert.equal(reports[3].calls[0].state.field, "state.spacing");
  assert.equal(reports[3].calls[0].search, null);
});

test("require each entire surface stream, including its plan, and matching inputs", () => {
  const originals = { native: trace(surface.native), browser: trace(surface.browser) };
  for (const side of ["native", "browser"]) {
    for (const offset of [1, 3]) {
      const bad = Buffer.from(originals[side]);
      bad[bad.length - offset] ^= 1;
      assert.throws(() => comparePatterns(inputs, surface, { ...originals, [side]: bad }), /surface stream/);
    }
  }
  for (const field of ["classified", "grouped"])
    assert.throws(() => compare({}, [{ ...inputs[0], [field]: {} }, ...inputs.slice(1)]), /drift/);
  assert.throws(() => compare({ 15: [{}, { polygon: 0 }] }), /expolygon/);
  assert.throws(() => compare({ 14: [{}, { pattern: 1 }] }), /pattern/);
});

test("reject broken framing, impossible queues, trials, costs and winners", () => {
  for (const change of [
    { ordinal: 2 }, { index: 1 }, { region: 1 }, { advanced: 2 }, { chains: 0 },
    { winner: 1 }, { link: 1 }, { cost: NaN }, { cost: 3 }, { spacing: Infinity },
  ]) assert.throws(() => compare({ 3: [change] }));
  for (const [offset, value] of [[0, 10241], [4, 1], [8, 2], [28, 99], [32, 0xffffffff]]) {
    const browser = trace(surface.browser);
    browser.writeUInt32LE(value, offset);
    assert.throws(() => comparePatterns(inputs, surface, { native: trace(surface.native), browser }));
  }
});
