import assert from "node:assert/strict";

function uint64(high, low) {
  assert.ok([high, low].every(v => v === (v >>> 0)), "invalid draw halves");
  return ((BigInt(high) << 32n) | BigInt(low)).toString();
}

function checkSelection(first, selected, costs, trials) {
  assert.ok(Number.isInteger(trials) && trials >= 1 && trials <= 25);
  assert.ok([0, 1].includes(selected));
  assert.equal(Math.min(...costs), 0);
  if (costs[first] === 0)
    assert.deepEqual([trials, selected], [1, first], "first zero-cost path must win");
}

// Decode the exact first two previews from the copied generator. Never
// generate a replacement stream or infer a direction from path endpoints.
function trace(values, layer, advance) {
  assert.equal(values.length, 15);
  assert.ok(values.every(Number.isFinite));
  const [queue, index, consumed, a, b, c, d, first, id, regions, low, high, trials, advanced, selected] = values;
  assert.deepEqual([id, regions, queue, index], [layer, 1, 1, 0], "not a singleton search");
  assert.ok([0, 1].includes(consumed));
  assert.equal(advanced, advance ? trials : 0);
  const preview = [uint64(a, b), uint64(c, d)];
  const draw = consumed + Number(advance);
  assert.ok(draw < preview.length, "unexpected orientation draw");
  assert.equal(first, Number(BigInt(preview[draw]) >= (1n << 63n)), "initial flip disagrees with draw");
  const costs = [low, high];
  checkSelection(first, selected, costs, trials);
  return { preview, consumed, advanced, first, costs, trials, selected };
}

export function inspectDraw(pin, nativeRows, scanReport) {
  return async (run, name, input, surface, locked) => {
    const { layer } = input;
    if (name === "original" && layer === 0)
      assert.equal(await run({ ...input, advance: false }, "0".repeat(64)), "digest");
    const native = trace(nativeRows[layer], layer, false);
    const baseline = await run({ ...input, advance: false }, pin);
    assert.equal(baseline.diagnostic, "");
    assert.deepEqual(baseline.words, locked, "observing the WASM changed its path stream");
    const browser = trace(baseline.trace, layer, false);
    assert.deepEqual(browser.preview, native.preview, "different generator previews");
    assert.deepEqual([native.consumed, browser.consumed], [1, 0], "singleton draw hypothesis rejected");

    // Fresh worker, same typed input. Only this run advances the live
    // generator once after each skipped singleton index draw.
    const trial = await run({ ...input, advance: true }, pin);
    assert.equal(trial.diagnostic, "");
    const intervention = trace(trial.trace, layer, true);
    assert.deepEqual(intervention.preview, browser.preview);
    assert.deepEqual(intervention.costs, browser.costs);
    const result = scanReport(trial.words, surface, name);
    return {
      native, browser, intervention,
      interventionOrdered: result.ordered,
      interventionDifference: result.firstDifference,
    };
  };
}
