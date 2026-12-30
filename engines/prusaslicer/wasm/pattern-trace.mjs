import assert from "node:assert/strict";
import { first, layers, patterns, prefix, reader } from "./surface-trace.mjs";

// See pattern-trace.hpp. Preserve binary32 search costs independently
// of the binary64 widths and adjusted spacing returned by the filler.
function cost(input) {
  const value = input.take(4).readFloatLE();
  assert.ok(Number.isFinite(value) && value >= 0, "invalid planner cost");
  return value;
}

function trials(input, queue) {
  const result = [];
  for (let ordinal = input.word(); ordinal; ordinal = input.word()) {
    assert.equal(ordinal, result.length + 1, "unexpected trial ordinal");
    assert.ok(ordinal <= 25 * 10, "too many planner trials");
    const index = input.word();
    assert.ok(index < queue.length, "invalid queue index");
    result.push({
      ordinal, index, advanced: input.choice([false, true]),
      flipped: input.choice([false, true]), cost: cost(input),
    });
  }
  assert.ok(result.length > 0, "missing planner trials");
  return result;
}

function checkRegions(indices, count) {
  assert.ok(indices.length > 0 && indices.every(i => i < count), "invalid region index");
  assert.equal(new Set(indices).size, indices.length, "duplicate region index");
}

function chain(input) {
  const regions = input.list(input.word(), () => ({
    sweep: input.word(), low: input.word(), high: input.word(), lowCost: cost(input), highCost: cost(input),
  }));
  const queue = input.list(input.word(), input.word);
  checkRegions(queue, regions.length);
  const history = trials(input, queue);
  const winner = input.word(), bestCost = cost(input);
  // Validate the recorded acceptance, not a new geometry calculation.
  // Prusa swaps only on strict improvement; ties retain the earlier trial.
  const best = history.reduce((a, b) => b.cost < a.cost ? b : a);
  assert.equal(winner, best.ordinal, "invalid winning trial");
  assert.equal(bestCost, best.cost, "invalid winning cost");
  const links = input.list(input.word(), () => ({
    region: input.word(), flipped: input.choice([false, true]),
  }));
  assert.equal(links.length, regions.length, "incomplete winning path");
  checkRegions(links.map(link => link.region), regions.length);
  return { regions, queue, history, winner, bestCost, links };
}

function paths(input) {
  return input.list(input.word(), () => input.list(input.word(), input.point));
}

function output(input) {
  const failed = input.choice([false, true]), spacing = input.real();
  const lines = paths(input), thick = paths(input);
  const widths = thick.map(() => ({
    values: input.list(input.word(), input.real),
    start: input.choice([false, true]), end: input.choice([false, true]),
  }));
  return { paths: { lines, thick, widths }, state: { failed, spacing } };
}

function call(input, expected, polygon) {
  const group = input.word(), index = input.word();
  const pattern = input.choice(patterns), useArachne = input.choice([false, true]);
  assert.equal(group, expected.group, "unexpected group");
  assert.equal(index, polygon, "unexpected expolygon");
  assert.equal(pattern, expected.pattern, "unexpected pattern");
  assert.equal(useArachne, expected.useArachne, "unexpected fill method");
  const chains = [];
  while (input.choice([false, true])) chains.push(chain(input));
  const { paths, state } = output(input);
  assert.equal(useArachne ? paths.lines.length : paths.thick.length, 0, "wrong path kind");
  if (pattern === "monotonic" && paths.lines.length)
    assert.ok(chains.length, "missing monotonic search");
  return { group, polygon, pattern, chains, paths, state };
}

function readLayer(input, expected) {
  const length = input.word(), count = input.word();
  assert.ok(length <= 10 * 1024, "oversized pattern layer");
  assert.equal(count, expected.calls.length, "unexpected pattern call count");
  const record = reader(input.take(length));
  const calls = [];
  for (const size of expected.groupSizes)
    for (let i = 0; i < size; ++i)
      calls.push(call(record, expected.calls[calls.length], i));
  assert.equal(record.remaining(), 0, "extra pattern layer bytes");
  return calls;
}

function readTrace(inputs, surface, capture, side) {
  const input = prefix(capture[side], surface[side], `${inputs[0].name} ${side}`, "surface stream");
  const records = inputs.map(layer => readLayer(input, layer[side]));
  assert.equal(input.remaining(), 0, "extra pattern bytes");
  return records;
}

function summarize({ queue, regions, history, winner, bestCost, links }) {
  const start = history[0], selected = queue[start.index];
  return {
    eligible: queue.length, trials: history.length,
    first: { ...start, region: selected, ...regions[selected] },
    winner: { trial: winner, cost: bestCost, ...links[0] },
  };
}

function compareCall(a, b, index) {
  // Never stop at a different random draw. Compare the entire returned
  // geometry separately, including path boundaries, widths and endpoints.
  const output = first(a.paths, b.paths, "output", true);
  const state = first(a.state, b.state, "state");
  const search = first(a.chains, b.chains, "chains", true);
  const winningLinks = first(a.chains.map(c => c.links), b.chains.map(c => c.links), "links", true);
  return {
    index, group: a.group, polygon: a.polygon, pattern: a.pattern,
    output, state, search, winningLinks,
    searchOnly: !output && !state && !!search,
    native: a.chains.map(summarize), browser: b.chains.map(summarize),
  };
}

export function comparePatterns(inputs, surface, capture) {
  assert.deepEqual(inputs.map(item => item.layer), layers);
  const native = readTrace(inputs, surface, capture, "native");
  const browser = readTrace(inputs, surface, capture, "browser");
  return inputs.map(({ name, layer, plan, shift, classified, grouped }, i) => {
    assert.deepEqual(shift.native, shift.browser, `${name} ${layer}: placement drift`);
    assert.equal(classified, null, `${name} ${layer}: classification drift`);
    assert.equal(grouped, null, `${name} ${layer}: dispatch drift`);
    const calls = native[i].map((a, j) => compareCall(a, browser[i][j], j));
    const firstOutputCall = calls.find(c => c.output)?.index ?? null;
    return { name, layer, plan, firstOutputCall, calls };
  });
}
