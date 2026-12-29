import { expect, test } from "bun:test";
import { matchesResult, prepareRecipe, RecipeError, type ResolvedSelection, type SliceResult } from "@prism3d/slicer/protocol";

// Synthetic hashes, not qualified builds. Both distributions deliberately
// advertise the same release, target, native preset names and output bytes.
const sha = (digit: string) => digit.repeat(64);
const output = { bytes: 84063, sha256: sha("a") };

function u1(distributionId = "orca") {
  const selection = {
    protocol: 1,
    distribution: {
      id: distributionId,
      repository: distributionId === "orca" ? "https://github.com/OrcaSlicer/OrcaSlicer" : "https://example.org/fork",
      release: "2.5.5",
      commit: "3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a",
    },
    build: {
      packageId: `${distributionId}-browser`,
      packageVersion: "1.2.0",
      manifestSha256: sha("1"),
      adapterSha256: sha("2"),
      artifactSha256: sha("3"),
      runtime: "wasm32-serial",
    },
    profiles: {
      distributionId,
      catalogVersion: "2026.12",
      catalogSha256: sha("4"),
      machine: { id: "Snapmaker U1 (0.4 nozzle)", sha256: sha("5") },
      process: { id: "0.20 Standard @Snapmaker U1 (0.4 nozzle)", sha256: sha("6") },
      filaments: [{ id: "Generic PLA @U1 0.4 nozzle", sha256: sha("7") }],
    },
    target: { printer: "Snapmaker U1", nozzleMicrons: 400 },
    format: "gcode",
  } satisfies ResolvedSelection;
  return { selection, plateSha256: sha("8"), settingsSha256: sha("9"), overridesSha256: sha("0") };
}

test("reopen by exact pins, not JSON member order, and snapshot mutable inputs", () => {
  const original = u1();
  const saved = structuredClone(original);
  saved.selection.target = { nozzleMicrons: 400, printer: "Snapmaker U1" };
  const prepared = prepareRecipe(saved, original.selection);
  saved.selection.profiles.filaments[0]!.id = "Other";
  expect(prepared).toEqual(original);
  expect(Object.isFrozen(prepared.selection.profiles.filaments[0])).toBe(true);
  const result: SliceResult = { recipe: prepared, output };
  expect(matchesResult(JSON.parse(JSON.stringify(result)), prepared, output)).toBe(true);
});

test("same printer, family and preset names cannot authorize a substitution", () => {
  const stock = u1();
  const fork = u1("synthetic-orca");
  const mixed = { ...fork, selection: { ...fork.selection, profiles: stock.selection.profiles } };
  expect(() => prepareRecipe(mixed, fork.selection)).toThrow(new RecipeError("foreign-profile"));
  expect(() => prepareRecipe(stock, undefined)).toThrow(new RecipeError("unavailable"));
  expect(() => prepareRecipe(stock, fork.selection)).toThrow(new RecipeError("changed-selection"));

  // An explicit switch resolves a fresh selection and keeps the previous result intact.
  const oldResult = { recipe: stock, output };
  const next = prepareRecipe(fork, fork.selection);
  expect(matchesResult(oldResult, next, output)).toBe(false);
  expect(prepareRecipe(stock, stock.selection)).toEqual(u1());
});

test("each selection pin must match before execution and before reuse", () => {
  const stored = { recipe: u1(), output };
  const changes: Array<(r: ReturnType<typeof u1>) => void> = [
    ({ selection: s }) => {
      s.distribution.id = "other-orca";
      s.profiles.distributionId = "other-orca";
    },
    ({ selection: s }) => { s.distribution.repository += ".git"; },
    ({ selection: s }) => { s.distribution.release = "2.5.6"; },
    ({ selection: s }) => { s.distribution.commit = "a".repeat(40); },
    ({ selection: s }) => { s.build.packageId = "other"; },
    ({ selection: s }) => { s.build.packageVersion = "2"; },
    ({ selection: s }) => { s.build.manifestSha256 = sha("b"); },
    ({ selection: s }) => { s.build.adapterSha256 = sha("b"); },
    ({ selection: s }) => { s.build.artifactSha256 = sha("b"); },
    ({ selection: s }) => { s.build.runtime = "wasm32-threaded"; },
    ({ selection: s }) => { s.profiles.catalogVersion = "2027.01"; },
    ({ selection: s }) => { s.profiles.catalogSha256 = sha("b"); },
    ({ selection: s }) => { s.profiles.machine.id = "U1"; },
    ({ selection: s }) => { s.profiles.machine.sha256 = sha("b"); },
    ({ selection: s }) => { s.profiles.process.id = "Fine"; },
    ({ selection: s }) => { s.profiles.process.sha256 = sha("b"); },
    ({ selection: s }) => { s.profiles.filaments[0]!.id = "PETG"; },
    ({ selection: s }) => { s.profiles.filaments[0]!.sha256 = sha("b"); },
    ({ selection: s }) => { s.target.printer = "other"; },
    ({ selection: s }) => { s.target.nozzleMicrons = 600; },
    ({ selection: s }) => { s.format = "bgcode"; },
  ];
  for (const change of changes) {
    const next = u1();
    change(next);
    expect(() => prepareRecipe(next, stored.recipe.selection)).toThrow(new RecipeError("changed-selection"));
    const prepared = prepareRecipe(next, next.selection);
    expect(matchesResult(stored, prepared, output)).toBe(false);
  }
});

test.each(["plateSha256", "settingsSha256", "overridesSha256"])("changing %s makes the old result stale", (pin) => {
  const recipe = u1();
  const next = prepareRecipe({ ...recipe, [pin]: sha("b") }, recipe.selection);
  expect(matchesResult({ recipe, output }, next, output)).toBe(false);
});

test("material order is significant even when the set of pins stays the same", () => {
  const original = u1();
  original.selection.profiles.filaments.push({ id: "Second spool", sha256: sha("f") });
  const next = structuredClone(original);
  next.selection.profiles.filaments.reverse();
  expect(() => prepareRecipe(next, original.selection)).toThrow(new RecipeError("changed-selection"));
});

test("missing, malformed, ambiguous and incompatible identities fail before a worker is needed", () => {
  const request = u1();
  const { selection } = request;
  const { build, distribution, profiles } = selection;
  for (const invalid of [
    null, {}, { ...request, plateSha256: "" }, { ...request, extra: true },
    { ...request, selection: { ...selection, distribution: { ...distribution, commit: "3c88cf7" } } },
    { ...request, selection: { ...selection, build: { ...build, runtime: " " } } },
    { ...request, selection: { ...selection, build: { ...build, artifactSha256: sha("g") } } },
    { ...request, selection: { ...selection, profiles: { ...profiles, process: { id: "Standard" } } } },
    { ...request, selection: { ...selection, profiles: { ...profiles, filaments: [] } } },
    { ...request, selection: { ...selection, profiles: { ...profiles, filaments: new Array(1) } } },
  ]) {
    expect(() => prepareRecipe(invalid, selection)).toThrow(new RecipeError("invalid-pin"));
  }
  const newer = { ...request, selection: { ...selection, protocol: 2 } };
  expect(() => prepareRecipe(newer, selection)).toThrow(new RecipeError("protocol"));
  expect(matchesResult({ recipe: newer, output }, prepareRecipe(request, selection), output)).toBe(false);
});

test("a stale, truncated or malformed artifact cannot match an otherwise valid recipe", () => {
  const recipe = u1();
  const prepared = prepareRecipe(recipe, recipe.selection);
  const saved = { recipe, output };
  expect(matchesResult(saved, prepared, { ...output, sha256: sha("b") })).toBe(false);
  expect(matchesResult(saved, prepared, { ...output, bytes: output.bytes - 1 })).toBe(false);
  expect(matchesResult({ recipe }, prepared, output)).toBe(false);
  expect(matchesResult({ ...saved, output: { ...output, bytes: 0 } }, prepared, output)).toBe(false);
});
