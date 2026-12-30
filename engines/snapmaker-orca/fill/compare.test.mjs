import { expect, test } from "bun:test";
import { checkDomains } from "../walls/compare.mjs";

// Synthetic comparator inputs, not a second offset implementation.
const fill = [[0, 0], [12, 0], [12, 8], [0, 8]];
const noOverlap = [[1, 1], [11, 1], [11, 7], [1, 7]];
const native = Array(15).fill({ fill, noOverlap });
const words = native.flatMap(layer => [...layer.fill.flat(), ...layer.noOverlap.flat()]);

test("compare both fill masks in every layer with cyclic starts but no tolerance", () => {
  const rotated = [...fill.slice(1), fill[0]];
  checkDomains(words, [{ fill: rotated, noOverlap }, ...native.slice(1)]);
  for (const i of [0, 7, 8, 15, 112, 232, 239]) {
    const moved = words.slice();
    moved[i] += 1;
    expect(() => checkDomains(moved, native)).toThrow();
  }
  for (const layer of [
    { fill: noOverlap, noOverlap: fill },
    { fill: fill.toReversed(), noOverlap },
    { fill, noOverlap: noOverlap.slice(1) },
  ]) {
    expect(() => checkDomains(words, [...native.slice(1), layer])).toThrow();
  }
  expect(() => checkDomains(words.slice(1), native)).toThrow();
  expect(() => checkDomains([...words, 0], native)).toThrow();
  expect(() => checkDomains(words, native.slice(1))).toThrow();
  checkDomains(words, native);
});
