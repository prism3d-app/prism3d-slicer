import { expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const workflow = Bun.YAML.parse(await Bun.file(".github/workflows/engine-replay.yml").text());
const commands = {
  "orca-sdk": "engines/orca-adapter/verify.sh",
  "orca-capacity": "engines/orca-adapter/verify.sh --capacity target/app",
  "orca-history": "qualification/resources/run.sh --history",
  "orca-tower": "tools/ci/orca_cli/run.sh target/app --tower",
  bambu: "engines/bambu-studio/run.sh --compare",
  prusa: "engines/prusaslicer/verify.sh --wasm",
  snapmaker: "engines/snapmaker-orca/run.sh --wasm",
  elegoo: "engines/elegoo-slicer/run.sh --paths",
};

// Exercise the real selector without Docker, vendor downloads or an app checkout.
function replay(args, report, exit = 0) {
  const cwd = mkdtempSync(join(tmpdir(), "replay-"));
  try {
    writeFileSync(join(cwd, "docker"), "#!/bin/sh\nexit 0\n", { mode: 0o755 });
    writeFileSync(join(cwd, "sh"), `#!/bin/sh
echo "$*" >&2
echo "$REPORT"
exit "$RESULT"
`, { mode: 0o755 });
    return Bun.spawnSync(["/bin/sh", resolve("tools/ci/replay-engine.sh"), ...args], {
      cwd,
      env: { PATH: `${cwd}:${process.env.PATH}`, TMPDIR: cwd, REPORT: JSON.stringify(report), RESULT: String(exit) },
    });
  } finally {
    rmSync(cwd, { recursive: true, force: true });
  }
}

const short = { status: "blocked", capacity: { pins: { wasm: "fixture" } }, u1: "native comparison not run" };
const full = {
  ...short,
  capacity: { ...short.capacity, native: { pair: "digest" } },
  u1: { status: "blocked", blocked: ["warning"], inputs: "raw capture" },
};

test("each manual option dispatches exactly its fixed experiment", () => {
  expect(Object.keys(workflow.on)).toEqual(["workflow_dispatch"]);
  expect(workflow.permissions).toEqual({ contents: "read" });
  expect(workflow.on.workflow_dispatch.inputs.experiment.options.sort()).toEqual(Object.keys(commands).sort());
  for (const [name, command] of Object.entries(commands)) {
    const result = replay([name], name === "orca-capacity" ? full : short);
    expect(result.exitCode).toBe(0);
    expect(result.stderr.toString().trim()).toBe(command);
    if (name === "orca-capacity") {
      expect(JSON.parse(result.stdout).blocked).toEqual(["warning"]);
      expect(result.stdout.toString()).not.toContain("raw capture");
    }
  }
});

test("unknown inputs, launcher failures and missing independent evidence fail closed", () => {
  for (const args of [[], ["unknown"], ["orca-sdk", "user/path"]]) {
    expect(replay(args, full).exitCode).toBe(2);
  }
  expect(replay(["orca-capacity"], full, 17).exitCode).toBe(17);
  expect(replay(["orca-capacity"], short).exitCode).not.toBe(0);
  expect(replay(["orca-sdk"], { ...short, status: "match" }).exitCode).not.toBe(0);
});
