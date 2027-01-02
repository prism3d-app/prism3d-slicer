import { expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const workflow = Bun.YAML.parse(await Bun.file(".github/workflows/engine-replay.yml").text());
const singleHost = {
  "orca-generic-comparison": "qualification/comparisons/native-orca/compare.sh",
  "prusa-threaded-probe": "engines/prusaslicer/threaded/run.sh",
  "prusa-headless-wasm": "engines/prusaslicer/threaded/engine/run.sh",
  "prusa-packed-sdk": "engines/prusaslicer/threaded/engine/run.sh --sdk",
  "bambu-stock-3mf": "engines/bambu-studio/stock/run.sh",
  "bambu-stock-cad": "engines/bambu-studio/stock/run.sh --cad",
  "bambu-stock-contours": "engines/bambu-studio/stock/run.sh --contours",
  "bambu-stock-slice": "engines/bambu-studio/stock/run.sh --slice",
  "bambu-stock-chromium": "engines/bambu-studio/stock/run.sh --chromium",
  "bambu-packed-sdk": "engines/bambu-studio/stock/run.sh --sdk",
  "bambu-h3c-native-comparison": "engines/bambu-studio/stock/run.sh --compare-sdk",
  "bambu-release": "engines/bambu-studio/run.sh",
  "snapmaker-release": "engines/snapmaker-orca/run.sh",
  "elegoo-release": "engines/elegoo-slicer/run.sh",
};
const python = {
  "prusa-native-reference": "-B -m engines.prusaslicer.reference.run",
  "prusa-mini-comparison": "-B -m engines.prusaslicer.reference.run --compare-sdk",
};
const native = {
  "orca-sdk": arch => "engines/orca-adapter/verify.sh" + (arch === "amd64" ? " --amd64" : ""),
  "orca-sdk-diagnostics": arch => "engines/orca-adapter/verify.sh" + (arch === "amd64" ? " --amd64" : "") + " --diagnostics",
  "orca-sdk-build": arch => `engines/orca-adapter/build.sh --${arch}`,
  "orca-reference": arch => `engines/orca-adapter/build.sh --${arch}-reference-build`,
  "prusa-stock": arch => `engines/prusaslicer/verify.sh --${arch}-stock-build`,
};

// Exercise the real selectors without Docker, vendor downloads or an app checkout.
function replay(script, args, exit = 0) {
  const cwd = mkdtempSync(join(tmpdir(), "replay-"));
  try {
    writeFileSync(join(cwd, "docker"), "#!/bin/sh\nexit 0\n", { mode: 0o755 });
    writeFileSync(join(cwd, "sh"), `#!/bin/sh
echo "$*" >&2
exit "$RESULT"
`, { mode: 0o755 });
    writeFileSync(join(cwd, "python3"), `#!/bin/sh
echo "$*" >&2
exit "$RESULT"
`, { mode: 0o755 });
    return Bun.spawnSync(["/bin/sh", resolve("tools/ci", script), ...args], {
      cwd,
      env: { PATH: cwd, RESULT: String(exit) },
    });
  } finally {
    rmSync(cwd, { recursive: true, force: true });
  }
}

test("each manual option dispatches exactly its fixed experiment", () => {
  expect(Object.keys(workflow.on)).toEqual(["workflow_dispatch"]);
  expect(workflow.permissions).toEqual({ contents: "read" });
  expect(workflow.on.workflow_dispatch.inputs.experiment.options.sort()).toEqual(
    [...Object.keys(singleHost), ...Object.keys(python), ...Object.keys(native).map(engine => `${engine}-native`)].sort(),
  );
  expect(workflow.jobs.native.uses).toBe("./.github/workflows/native-engines.yml");
  expect(workflow.jobs.native.if).toBe("endsWith(inputs.experiment, '-native')");
  expect(workflow.jobs.native.with.engine).toBe("${{ inputs.experiment }}");
  expect(workflow.jobs.replay.if).toBe("!endsWith(inputs.experiment, '-native')");
});

test("single-host comparisons use the fixed AMD64 runner and selector", () => {
  const { steps } = workflow.jobs.replay;
  expect(workflow.jobs.replay["runs-on"]).toBe("ubuntu-24.04");
  expect(steps.some(step => step.run?.includes("sh tools/ci/native-platform.sh amd64"))).toBe(true);
  expect(steps.at(-1).env.EXPERIMENT).toBe("${{ inputs.experiment }}");
  expect(steps.at(-1).run).toBe('sh tools/ci/replay-engine.sh "$EXPERIMENT"');
  for (const step of steps) {
    expect(step.uses ?? "").not.toContain("qemu");
    expect(step.with?.repository).toBeUndefined();
  }
  for (const [name, command] of Object.entries({ ...singleHost, ...python })) {
    for (const code of [0, 17]) {
      const result = replay("replay-engine.sh", [name], code);
      expect(result.exitCode).toBe(code);
      expect(result.stderr.toString().trim()).toBe(command);
    }
    expect(replay("replay-engine.sh", [name, "--factory"]).exitCode).toBe(2);
    expect(replay("native-replay.sh", [name, "arm64"]).exitCode).toBe(2);
  }
});

test("native replay schedules both architectures without translation, an app checkout or a worker fallback", async () => {
  const paired = Bun.YAML.parse(await Bun.file(".github/workflows/native-engines.yml").text());
  const ci = Bun.YAML.parse(await Bun.file(".github/workflows/ci.yml").text());
  expect(ci.jobs.native.uses).toBe("./.github/workflows/native-engines.yml");
  expect(ci.jobs.native.if).toBe("needs.plan.outputs.engines != '[]'");
  expect(ci.jobs.native.strategy.matrix.engine).toBe("${{ fromJSON(needs.plan.outputs.engines) }}");
  expect(ci.jobs.native.with.engine).toBe("${{ matrix.engine }}");
  expect(ci.jobs.verify.needs).toContain("native");
  const { build, compare } = paired.jobs;
  expect(paired.permissions).toEqual({ contents: "read" });
  expect(build.strategy.matrix.arch).toEqual(["amd64", "arm64"]);
  expect(build.strategy.matrix.replica).toContain(`'workflow_dispatch' && '["first","repeat"]'`);
  expect(build["runs-on"]).toContain("'arm64' && 'ubuntu-24.04-arm' || 'ubuntu-24.04'");
  expect(build.strategy["fail-fast"]).toBe(false);
  expect(compare.needs).toBe("build");
  expect(compare.if).toBe("always()");
  expect(compare.steps.at(-1).env.BUILDS).toBe("${{ needs.build.result }}");
  expect(compare.steps.at(-1).env.RECEIPTS).toBe("${{ toJSON(needs.build.outputs) }}");
  expect(compare.steps.at(-1).run).toContain('test "$BUILDS" = success');
  for (const step of build.steps) {
    expect(step.uses ?? "").not.toContain("qemu");
    expect(step.with?.repository).toBeUndefined();
  }
  const measure = build.steps.find(step => step.id === "measure");
  expect(measure.run).toContain("ENGINE=${ENGINE%-native}");
  expect(measure.run).toContain('sh tools/ci/native-replay.sh "$ENGINE" "$ARCH"');
  expect(measure.run).toContain('python3 -B -m tools.ci.native_engines record "$ENGINE" "$ARCH" "$REPLICA"');
  for (const arch of ["amd64", "arm64"]) {
    for (const replica of ["first", "repeat"]) {
      const key = `${arch}_${replica}`;
      expect(build.outputs[key]).toBe("${{ steps.measure.outputs." + key + " }}");
    }
  }
});

test.each(Object.entries(native))("%s requires its exact native command and host", (engine, command) => {
  expect(replay("replay-engine.sh", [engine]).exitCode).toBe(2);
  expect(replay("replay-engine.sh", [`${engine}-native`]).exitCode).toBe(2);
  expect(replay("native-replay.sh", [engine, "other"]).exitCode).toBe(2);
  for (const arch of ["amd64", "arm64"]) {
    expect(replay("native-replay.sh", [`${engine}-native`, arch]).exitCode).toBe(2);
    const result = replay("native-replay.sh", [engine, arch], 23);
    expect(result.stderr.toString().trim()).toBe(command(arch));
    expect(result.exitCode).toBe(23);
    expect(replay("native-replay.sh", [engine, arch, "APP"]).exitCode).toBe(2);
  }
});

test.each([
  "orca-contraction-build", "orca-contraction-replay", "orca-fma-build", "orca-fma-replay",
  "orca-portable-build", "orca-portable-replay", "orca-reference-amd64", "orca-reference-arm64",
  "orca-motion-amd64", "orca-capacity", "orca-compact-build", "orca-compact-capacity",
  "orca-extent-build", "orca-extent-capacity", "orca-sections-build", "orca-sections-capacity",
  "orca-history", "orca-paths-build", "orca-paths", "orca-tower",
  "orca-sdk-full", "orca-sdk-sections", "orca-sdk-full-native", "orca-sdk-sections-native",
  "bambu", "bambu-core", "bambu-observer", "elegoo", "elegoo-print-build",
  "prusa", "prusa-optimized-build", "prusa-optimized", "prusa-compiler-build", "prusa-compiler",
  "prusa-surface-build", "prusa-surface", "prusa-pattern-build", "prusa-pattern",
  "prusa-singleton-build", "prusa-singleton", "prusa-config-build", "prusa-config", "prusa-snapshot",
  "prusa-config-wasm-build", "prusa-config-wasm", "prusa-stock-plan-build", "prusa-stock-plan",
  "prusa-export-link", "snapmaker", "snapmaker-walls-build", "snapmaker-walls",
  "snapmaker-fill-build", "snapmaker-fill", "snapmaker-scan-build", "snapmaker-scan",
  "snapmaker-draw-build", "snapmaker-draw", "snapmaker-singleton-build", "snapmaker-singleton",
])("retired experiment %s cannot launch through either selector", name => {
  expect(replay("replay-engine.sh", [name]).exitCode).toBe(2);
  for (const arch of ["amd64", "arm64"]) {
    expect(replay("native-replay.sh", [name, arch]).exitCode).toBe(2);
  }
});

test("unknown inputs and extra arguments fail closed", () => {
  for (const args of [[], ["unknown"], ["orca-sdk", "user/path"], ["prusa-export"]]) {
    expect(replay("replay-engine.sh", args).exitCode).toBe(2);
  }
  for (const args of [[], ["orca-sdk"], ["unknown", "amd64"], ["orca-reference", "arm64", "--reference"]]) {
    expect(replay("native-replay.sh", args).exitCode).toBe(2);
  }
});
