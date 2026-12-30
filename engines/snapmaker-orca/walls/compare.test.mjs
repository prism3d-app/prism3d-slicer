import { expect, test } from "bun:test";
import { checkWalls } from "./compare.mjs";

// Synthetic paths for the comparator, not predictions of the manufacturer's XY.
const inner = { role: 1, width: 0.5, height: 0.25, mm3PerMm: 0.11,
  points: [[1, 1], [9, 1], [9, 8], [1, 8], [1, 1]] };
const outer = { ...inner, role: 2, points: [[0, 0], [10, 0], [10, 9], [0, 9], [0, 0]] };
const layers = [...Array(14).fill([inner, outer]), [outer]];
const words = layers.flatMap(loops => [loops.length, ...loops.flatMap(
  path => [path.role, path.width, path.height, path.mm3PerMm, ...path.points.flat()],
)]);

test("allow a cyclic pre-seam start change, not winding or a one-nm move", () => {
  const shifted = [[9, 1], [9, 8], [1, 8], [1, 1], [9, 1]];
  const check = points => checkWalls(words, [[{ ...inner, points }, outer], ...layers.slice(1)]);
  check(shifted);
  expect(() => check(shifted.toReversed())).toThrow();
  expect(() => check([shifted[0], [10, 8], ...shifted.slice(2)])).toThrow();
  expect(() => check([...shifted.slice(0, 4), [1, 1]])).toThrow();
  expect(() => check([...shifted, [9, 1]])).toThrow();
  checkWalls(words, layers);
});

test("require complete ordered wall counts, roles, dimensions and volume per length", () => {
  for (const index of [0, 1, 2, 3, 4, 19, 406, 407]) {
    const changed = words.slice();
    changed[index] += 1;
    expect(() => checkWalls(changed, layers)).toThrow();
  }
  expect(() => checkWalls(words.slice(0, -1), layers)).toThrow();
  expect(() => checkWalls([...words, 0], layers)).toThrow();
  expect(() => checkWalls(words, layers.slice(1))).toThrow();
  expect(() => checkWalls(words, [...layers.slice(0, -1), [inner, outer]])).toThrow();
});
