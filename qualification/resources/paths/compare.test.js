import { expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

function arm(target, paths) {
  const times = { elapsedMs: 600, sliceMs: 500, cpu: { usageMs: 510 } };
  return [
    { event: "ready", chromium: "161.0" },
    {
      event: "nine", expected: "returned", outcome: "returned", digest: "a".repeat(64),
      walls: [{ pathsMs: paths }], ...times,
    },
    { event: "nine", expected: "output-limit", outcome: "output-limit", walls: [{ pathsMs: 1 }] },
    { event: "costs", exclusiveMs: { paths }, ...times },
    { event: "closed" },
  ].map((event) => ({ ...event, target, suite: "--paths", browser: "chromium" }));
}

function compare(candidate) {
  const directory = mkdtempSync(join(tmpdir(), "compare-paths-"));
  try {
    function write(name, events) {
      const path = join(directory, name);
      writeFileSync(path, events.map((event) => JSON.stringify(event)).join("\n"));
      return path;
    }
    return Bun.spawnSync([
      "node", "qualification/resources/paths/compare.mjs",
      write("history", arm("history", 100)), write("paths", candidate),
    ]);
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

test("compare first successful plates; show regressions as well as improvements", () => {
  for (const paths of [90, 100, 115]) {
    const result = compare(arm("paths", paths));
    expect(result.exitCode).toBe(0);
    expect(JSON.parse(result.stdout).changePercent).toEqual({
      paths: paths - 100, slice: 0, elapsed: 0, containerCpu: 0,
    });
  }
});

test("reject mixed workers, export drift, missing closure or mismatched clocks", () => {
  const records = arm("paths", 80);
  for (const events of [
    arm("history", 80), arm("paths", 0), records.slice(0, -1), records.toSpliced(3, 1),
    records.toSpliced(1, 0, records[1]),
    records.with(0, { ...records[0], chromium: "162.0" }),
    records.with(1, { ...records[1], digest: "b".repeat(64) }),
    records.with(3, { ...records[3], exclusiveMs: { paths: 40 } }),
    records.with(3, { ...records[3], sliceMs: 80 }),
  ]) expect(compare(events).exitCode).not.toBe(0);
});
