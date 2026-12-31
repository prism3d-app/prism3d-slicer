import { expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const workflow = Bun.YAML.parse(await Bun.file(".github/workflows/engine-replay.yml").text());
const commands = {
  "orca-contraction-build": "engines/orca-adapter/contraction-build.sh",
  "orca-contraction-replay": "engines/orca-adapter/contraction-replay.sh",
  "orca-fma-build": "engines/orca-adapter/fma-build.sh",
  "orca-fma-replay": "engines/orca-adapter/fma-replay.sh",
  "orca-portable-build": "engines/orca-adapter/portable-build.sh",
  "orca-portable-replay": "engines/orca-adapter/portable-replay.sh",
  "orca-sdk": "engines/orca-adapter/verify.sh",
  "orca-reference-amd64": "engines/orca-adapter/verify-reference.sh --amd64",
  "orca-reference-arm64": "engines/orca-adapter/verify-reference.sh --arm64",
  "orca-motion-amd64": "engines/orca-adapter/verify.sh --motion-amd64",
  "orca-capacity": "engines/orca-adapter/verify.sh --capacity target/app",
  "orca-compact-build": "engines/orca-adapter/build.sh --compact",
  "orca-compact-capacity": "engines/orca-adapter/verify.sh --compact --capacity target/app",
  "orca-extent-build": "engines/orca-adapter/extent-build.sh",
  "orca-extent-capacity": "engines/orca-adapter/verify.sh --extent --capacity target/app",
  "orca-sections-build": "engines/orca-adapter/build.sh --sections",
  "orca-sections-capacity": "engines/orca-adapter/verify.sh --sections --capacity target/app",
  "orca-history": "qualification/resources/run.sh --history",
  "orca-paths-build": "qualification/resources/run.sh --paths-build",
  "orca-paths": "qualification/resources/run.sh --paths",
  "orca-tower": "tools/ci/orca_cli/run.sh target/app --tower",
  bambu: "engines/bambu-studio/run.sh --compare",
  "bambu-core": "engines/bambu-studio/run.sh --core",
  "bambu-observer": "engines/bambu-studio/run.sh --observer",
  "bambu-release": "engines/bambu-studio/run.sh",
  prusa: "engines/prusaslicer/verify.sh --wasm",
  "prusa-optimized-build": "engines/prusaslicer/verify.sh --optimized-build",
  "prusa-optimized": "engines/prusaslicer/verify.sh --optimized",
  "prusa-compiler-build": "engines/prusaslicer/verify.sh --compiler-build",
  "prusa-compiler": "engines/prusaslicer/verify.sh --compiler",
  "prusa-surface-build": "engines/prusaslicer/verify.sh --surface-build",
  "prusa-surface": "engines/prusaslicer/verify.sh --surface",
  "prusa-pattern-build": "engines/prusaslicer/verify.sh --pattern-build",
  "prusa-pattern": "engines/prusaslicer/verify.sh --pattern",
  "prusa-singleton-build": "engines/prusaslicer/verify.sh --singleton-build",
  "prusa-singleton": "engines/prusaslicer/verify.sh --singleton",
  "prusa-config-build": "engines/prusaslicer/verify.sh --config-build",
  "prusa-config": "engines/prusaslicer/verify.sh --config",
  "prusa-snapshot": "engines/prusaslicer/verify.sh --snapshot",
  "prusa-config-wasm-build": "engines/prusaslicer/verify.sh --config-wasm-build",
  "prusa-config-wasm": "engines/prusaslicer/verify.sh --config-wasm",
  "prusa-stock-plan-build": "engines/prusaslicer/verify.sh --stock-plan-build",
  "prusa-stock-plan": "engines/prusaslicer/verify.sh --stock-plan",
  "prusa-export-link": "engines/prusaslicer/verify.sh --export-link",
  snapmaker: "engines/snapmaker-orca/run.sh --wasm",
  "snapmaker-release": "engines/snapmaker-orca/run.sh",
  "snapmaker-walls-build": "engines/snapmaker-orca/run.sh --walls-build",
  "snapmaker-walls": "engines/snapmaker-orca/run.sh --walls",
  "snapmaker-fill-build": "engines/snapmaker-orca/run.sh --fill-build",
  "snapmaker-fill": "engines/snapmaker-orca/run.sh --fill",
  "snapmaker-scan-build": "engines/snapmaker-orca/run.sh --scan-build",
  "snapmaker-scan": "engines/snapmaker-orca/run.sh --scan",
  "snapmaker-draw-build": "engines/snapmaker-orca/run.sh --draw-build",
  "snapmaker-draw": "engines/snapmaker-orca/run.sh --draw",
  "snapmaker-singleton-build": "engines/snapmaker-orca/run.sh --singleton-build",
  "snapmaker-singleton": "engines/snapmaker-orca/run.sh --singleton",
  elegoo: "engines/elegoo-slicer/run.sh --paths",
  "elegoo-release": "engines/elegoo-slicer/run.sh",
  "elegoo-print-build": "engines/elegoo-slicer/print/run.sh",
};

// Exercise the real selector without Docker, vendor downloads or an app checkout.
function replay(args, report, exit = 0, script = "replay-engine.sh") {
  const cwd = mkdtempSync(join(tmpdir(), "replay-"));
  try {
    writeFileSync(join(cwd, "docker"), "#!/bin/sh\nexit 0\n", { mode: 0o755 });
    writeFileSync(join(cwd, "sh"), `#!/bin/sh
echo "$*" >&2
echo "$REPORT"
exit "$RESULT"
`, { mode: 0o755 });
    return Bun.spawnSync(["/bin/sh", resolve("tools/ci", script), ...args], {
      cwd,
      env: { PATH: `${cwd}:${process.env.PATH}`, TMPDIR: cwd, REPORT: JSON.stringify(report), RESULT: String(exit) },
    });
  } finally {
    rmSync(cwd, { recursive: true, force: true });
  }
}

const short = {
  status: "blocked", variant: "segmented", artifacts: { "plate.wasm": "fixture", "test.worker.js": "worker" },
  clientSha256: "a".repeat(64),
  jobs: {
    pair: {
      bedTrigger: { affectedSlots: ["0", "1"] }, warnings: [{ code: "orca.1000C001", message: "raw capture" }],
      recipe: { selection: { target: { printer: "U1" }, format: "gcode" } },
      raw: [{ bytes: 42, sha256: "first" }, { bytes: 42, sha256: "repeat" }],
      resources: {
        first: { firstProgressMs: 2, downloadMs: 58, scratchBytes: 60, capacity: 256 },
        repeat: { firstProgressMs: 1, downloadMs: 47, scratchBytes: 55, capacity: 128 },
      },
      estimates: { grams: 0.5, seconds: 12 }, normalized: "commands",
    },
    second: { bedTrigger: null },
  },
  capacity: { pins: { wasm: "fixture", worker: "worker" } }, u1: "native comparison not run",
};
const full = {
  ...short,
  capacity: { ...short.capacity, native: { pair: "digest" } },
  u1: { status: "blocked", blocked: ["warning"], inputs: "raw capture" },
};
const sections = {
  nine: { calls: 12591, checks: 18, hits: 12528, generations: 63 },
  wide: { calls: 81, checks: 18, hits: 18, generations: 63 },
};
const sectionReport = { ...full, variant: "sections", capacity: { ...full.capacity, sections } };

test("each manual option dispatches exactly its fixed experiment", () => {
  expect(Object.keys(workflow.on)).toEqual(["workflow_dispatch"]);
  expect(workflow.permissions).toEqual({ contents: "read" });
  expect(workflow.on.workflow_dispatch.inputs.experiment.options.sort()).toEqual(
    [...Object.keys(commands), "orca-sdk-native", "orca-sdk-full-native", "orca-sdk-sections-native",
      "orca-sdk-envelope-native", "prusa-stock-native", "orca-reference-native"].sort(),
  );
  for (const [name, command] of Object.entries(commands)) {
    const report = name.endsWith("-capacity") ? full : short;
    const variant = { "orca-compact-capacity": "compact", "orca-extent-capacity": "extent" }[name];
    const selected = name === "orca-sections-capacity" ? sectionReport : report;
    const result = replay([name], variant ? { ...selected, variant } : selected);
    expect(result.exitCode).toBe(0);
    expect(result.stderr.toString().trim()).toBe(command);
    if (name === "orca-capacity") {
      expect(JSON.parse(result.stdout).blocked).toEqual(["warning"]);
      expect(JSON.parse(result.stdout).bedTriggers).toEqual({
        pair: { affectedSlots: ["0", "1"] }, second: null,
      });
      expect(result.stdout.toString()).not.toContain("raw capture");
    }
    if (name === "orca-sdk") {
      const summary = JSON.parse(result.stdout);
      expect(summary.clientSha256).toBe(short.clientSha256);
      expect(summary.downloads.pair).toEqual({
        printer: "U1", format: "gcode", files: short.jobs.pair.raw, resources: short.jobs.pair.resources,
        estimates: { grams: 0.5, seconds: 12 }, normalized: "commands", warningCodes: ["orca.1000C001"],
      });
      expect(result.stdout.toString()).not.toContain("raw capture");
    }
  }
});

test.each(["build", "replay"])("the contraction matrix %s requires ARM64 without translation or an app", mode => {
  const { strategy, steps } = workflow.jobs.replay;
  const name = `orca-contraction-${mode}`;
  expect(strategy.matrix.arch).not.toContain(name);
  expect(strategy.matrix.arch).toContain(`|| '["arm64"]'`);
  expect(steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@")).if).not.toContain("contraction");
  expect(steps.find(step => step.with?.repository).if).not.toContain("contraction");
  expect(replay([name, "APP"], {}).exitCode).toBe(2);
  expect(replay([name], {}, 17).exitCode).toBe(17);
});

test.each(["build", "replay"])("the reverse FMA %s requires native AMD64", mode => {
  const { strategy, steps } = workflow.jobs.replay;
  const name = `orca-fma-${mode}`;
  expect(strategy.matrix.arch).toContain(`inputs.experiment == '${name}' && '["amd64"]'`);
  expect(steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@")).if).not.toContain("orca-fma");
  expect(steps.find(step => step.with?.repository).if).not.toContain("orca-fma");
  expect(replay([name, "APP"], {}).exitCode).toBe(2);
  expect(replay([name], {}, 17).exitCode).toBe(17);
});

test("portable rounding builds and replays on both native CPUs without translation or a host app", () => {
  const { strategy, steps } = workflow.jobs.replay;
  expect(steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@")).if).not.toContain("orca-portable");
  expect(steps.find(step => step.with?.repository).if).not.toContain("orca-portable");
  for (const name of ["orca-portable-build", "orca-portable-replay"]) {
    expect(strategy.matrix.arch).toContain(`inputs.experiment == '${name}' && '["amd64","arm64"]'`);
    expect(replay([name, "APP"], {}).exitCode).toBe(2);
    expect(replay([name], {}, 17).exitCode).toBe(17);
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
  expect(workflow.jobs.native.uses).toBe("./.github/workflows/native-engines.yml");
  expect(workflow.jobs.native.if).toBe("endsWith(inputs.experiment, '-native')");
  expect(workflow.jobs.replay.if).toBe("!endsWith(inputs.experiment, '-native')");
  expect(workflow.jobs.native.with.engine).toBe("${{ inputs.experiment }}");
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
  for (const step of build.steps) {
    expect(step.uses ?? "").not.toContain("qemu");
    expect(step.with?.repository).toBeUndefined();
  }
  for (const arch of ["amd64", "arm64"]) {
    for (const replica of ["first", "repeat"]) {
      const key = `${arch}_${replica}`;
      expect(build.outputs[key]).toBe("${{ steps.measure.outputs." + key + " }}");
    }
    for (const [engine, command] of [
      ["orca-sdk", "engines/orca-adapter/verify.sh" + (arch === "amd64" ? " --amd64" : "")],
      ["orca-sdk-full", `engines/orca-adapter/verify.sh --sdk-full ${arch}`],
      ["orca-sdk-sections", `engines/orca-adapter/verify.sh --sdk-sections ${arch}`],
      ["orca-sdk-envelope", `engines/orca-adapter/verify.sh --sdk-envelope ${arch}`],
      ["orca-reference", `engines/orca-adapter/build.sh --${arch}-reference-build`],
      ["prusa-stock", `engines/prusaslicer/verify.sh --${arch}-stock-build`],
    ]) {
      const result = replay([engine, arch], {}, 23, "native-replay.sh");
      expect(result.stderr.toString().trim()).toBe(command);
      expect(result.exitCode).toBe(23);
    }
  }
  for (const args of [["orca-sdk", "other"], ["prusa-stock", "amd64", "path"], ["bambu-release", "arm64"],
    ["orca-reference", "arm64", "--reference"], ["orca-reference", "x86"],
    ["orca-sdk-full", "other"], ["orca-sdk-full", "amd64", "APP"],
    ["orca-sdk-envelope", "other"], ["orca-sdk-envelope", "amd64", "APP"],
    ["orca-sdk-sections", "other"], ["orca-sdk-sections", "amd64", "APP"]]) {
    expect(replay(args, {}, 0, "native-replay.sh").exitCode).toBe(2);
  }
});

test("a compact run cannot report the baseline or another worker's evidence", () => {
  expect(replay(["orca-sdk"], { ...short, clientSha256: undefined }).exitCode).not.toBe(0);
  expect(replay(["orca-compact-capacity"], full).exitCode).not.toBe(0);
  const other = { ...full, variant: "compact", artifacts: { "plate.wasm": "other" } };
  expect(replay(["orca-compact-capacity"], other).exitCode).not.toBe(0);
  expect(replay(["orca-compact-build"], full, 17).exitCode).toBe(17);
});

test("section replay requires its own worker, checked work and full capacity evidence", () => {
  expect(replay(["orca-sections-build"], full, 17).exitCode).toBe(17);
  expect(replay(["orca-sections-build", "--capacity"], full).exitCode).toBe(2);
  const command = ["orca-sections-capacity"];
  expect(JSON.parse(replay(command, sectionReport).stdout).sections).toEqual(sections);
  for (const change of [
    { variant: "extent" }, { capacity: full.capacity }, { u1: "native comparison not run" },
    { artifacts: { ...full.artifacts, "test.worker.js": "extent" } },
    { artifacts: { ...full.artifacts, "plate.wasm": "extent" } },
  ]) expect(replay(command, { ...sectionReport, ...change }).exitCode).not.toBe(0);
  expect(replay(command, sectionReport, 17).exitCode).toBe(17);
  for (const args of [[], ["--capacity"], ["--capacity", ""], ["--extent", "--capacity", "APP"]])
    expect(Bun.spawnSync(["sh", "engines/orca-adapter/verify.sh", "--sections", ...args]).exitCode).toBe(2);
});

test("extent build and capacity are separate; equal WASM cannot substitute the compact worker", () => {
  expect(replay(["orca-extent-build"], full, 17).exitCode).toBe(17);
  expect(replay(["orca-extent-build", "--capacity"], full).exitCode).toBe(2);
  const command = ["orca-extent-capacity"];
  expect(replay(command, { ...full, variant: "compact" }).exitCode).not.toBe(0);
  const nine = { normalized: "digest", runs: [{ releasedBytes: 123, memory: { transfer: {} } }] };
  const report = { ...full, variant: "extent", capacity: { ...full.capacity, nine } };
  expect(JSON.parse(replay(command, report).stdout)).toMatchObject(nine);
  const artifacts = { ...full.artifacts, "test.worker.js": "control" };
  expect(replay(command, { ...report, artifacts }).exitCode).not.toBe(0);
  expect(replay(command, report, 17).exitCode).toBe(17);
  for (const args of [["--extent"], ["--extent", "--capacity"], ["--extent", "--compact", "--capacity", "APP"]]) {
    expect(Bun.spawnSync(["sh", "engines/orca-adapter/verify.sh", ...args]).exitCode).toBe(2);
  }
});

test("motion diagnostics run only on native AMD64 and propagate the exact export failure", () => {
  const { strategy, steps } = workflow.jobs.replay;
  expect(strategy.matrix.arch).toContain(`inputs.experiment == 'orca-motion-amd64' && '["amd64"]'`);
  expect(steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@")).if).not.toContain("orca-motion");
  expect(steps.find(step => step.with?.repository).if).not.toContain("orca-motion");
  expect(replay(["orca-motion-amd64"], {}, 17).exitCode).toBe(17);
  expect(replay(["orca-motion-amd64", "APP"], {}).exitCode).toBe(2);
});

test.each(["amd64", "arm64"])("the %s reference cannot select a browser, release, app or alternate CPU", cpu => {
  const name = `orca-reference-${cpu}`;
  const { strategy, steps } = workflow.jobs.replay;
  expect(strategy.matrix.arch).toContain(`inputs.experiment == 'orca-reference-amd64' && '["amd64"]'`);
  expect(strategy.matrix.arch).not.toContain("orca-reference-arm64");
  const qemu = steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@"));
  expect(qemu.if).not.toContain(name);
  const checkout = steps.find(step => step.with?.repository);
  expect(checkout.if).not.toContain(name);
  const failed = replay([name], {}, 17);
  expect(failed.exitCode).toBe(17);
  expect(failed.stderr.toString().trim()).toBe(commands[name]);
  for (const arg of ["--capacity", "--reference", "--arm64", "APP"]) {
    expect(replay([name, arg], {}).exitCode).toBe(2);
  }
});

test("release-only comparisons run the pinned AMD64 CLI without a translated source probe", () => {
  const { strategy, steps } = workflow.jobs.replay;
  const qemu = steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@"));
  expect(strategy.matrix.arch).toContain(`endsWith(inputs.experiment, '-release') && '["amd64"]'`);
  expect(steps.find(step => step.run?.includes("native-platform.sh")).env.ARCH).toBe("${{ matrix.arch }}");
  for (const vendor of ["snapmaker", "elegoo", "bambu"]) {
    const selector = `${vendor}-release`;
    expect(qemu.if).not.toContain(selector);
    const result = replay([selector], short, 17);
    expect(result.exitCode).toBe(17);
    expect(result.stderr.toString().trim()).toBe(commands[selector]);
    expect(replay([selector, "--factory"], short).exitCode).toBe(2);
  }
});

test("ELEGOO partial link is separate from release translation and cannot request execution", () => {
  const qemu = workflow.jobs.replay.steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@"));
  expect(qemu.if).toContain("inputs.experiment == 'elegoo'");
  expect(qemu.if).not.toContain("elegoo-print-build");
  expect(replay(["elegoo-print-build"], short, 17).exitCode).toBe(17);
  expect(replay(["elegoo-print-build", "--paths"], short).exitCode).toBe(2);
  expect(Bun.spawnSync(["sh", "engines/elegoo-slicer/print/run.sh", "--run"]).exitCode).toBe(2);
});

test("Bambu core stays independent of release translation and propagates failures", () => {
  const qemu = workflow.jobs.replay.steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@"));
  expect(qemu.if).toContain("inputs.experiment == 'bambu'");
  for (const mode of ["bambu-core", "bambu-observer"]) {
    expect(qemu.if).not.toContain(mode);
    expect(replay([mode], short, 17).exitCode).toBe(17);
    expect(replay([mode, "--compare"], short).exitCode).toBe(2);
  }
});

test("Snapmaker wall replay requires release translation and propagates comparison failure", () => {
  const qemu = workflow.jobs.replay.steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@"));
  expect(qemu.if).toContain("inputs.experiment == 'snapmaker-walls'");
  expect(qemu.if).not.toContain("snapmaker-walls-build");
  expect(replay(["snapmaker-walls"], short, 17).exitCode).toBe(17);
  expect(replay(["snapmaker-walls", "--walls-build"], short).exitCode).toBe(2);
});

test("Snapmaker fill comparison needs translation but digest collection cannot execute it", () => {
  const qemu = workflow.jobs.replay.steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@"));
  expect(qemu.if).toContain("inputs.experiment == 'snapmaker-fill'");
  expect(qemu.if).not.toContain("snapmaker-fill-build");
  expect(replay(["snapmaker-fill"], short, 17).exitCode).toBe(17);
  expect(replay(["snapmaker-fill-build"], short, 17).exitCode).toBe(17);
  expect(replay(["snapmaker-fill-build", "--fill"], short).exitCode).toBe(2);
});

test("Snapmaker solid scan comparison and digest collection are distinct", () => {
  const qemu = workflow.jobs.replay.steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@"));
  expect(qemu.if).toContain("inputs.experiment == 'snapmaker-scan'");
  expect(qemu.if).not.toContain("snapmaker-scan-build");
  expect(replay(["snapmaker-scan"], short, 17).exitCode).toBe(17);
  expect(replay(["snapmaker-scan-build"], short, 17).exitCode).toBe(17);
  expect(replay(["snapmaker-scan-build", "--scan"], short).exitCode).toBe(2);
});

test("only the Snapmaker draw replay can launch the traced probe", () => {
  const qemu = workflow.jobs.replay.steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@"));
  expect(qemu.if).toContain("inputs.experiment == 'snapmaker-draw'");
  expect(replay(["snapmaker-draw"], short, 17).exitCode).toBe(17);
  expect(qemu.if).not.toContain("snapmaker-draw-build");
  expect(replay(["snapmaker-draw-build"], short, 17).exitCode).toBe(17);
  expect(replay(["snapmaker-draw-build", "--draw"], short).exitCode).toBe(2);
});

test("Snapmaker singleton candidate cannot fall back to a scan or a digest build", () => {
  const qemu = workflow.jobs.replay.steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@"));
  expect(qemu.if).toContain("inputs.experiment == 'snapmaker-singleton'");
  expect(qemu.if).not.toContain("snapmaker-singleton-build");
  expect(replay(["snapmaker-singleton-build"], short, 17).exitCode).toBe(17);
  expect(replay(["snapmaker-singleton-build", "--scan"], short).exitCode).toBe(2);
  expect(replay(["snapmaker-singleton"], short, 17).exitCode).toBe(17);
  expect(replay(["snapmaker-singleton", "--scan"], short).exitCode).toBe(2);
});

test("Snapmaker wall digest collection propagates failures without a release replay", () => {
  const result = replay(["snapmaker-walls-build"], short, 17);
  expect(result.exitCode).toBe(17);
  expect(result.stderr.toString().trim()).toBe("engines/snapmaker-orca/run.sh --walls-build");
});

test("Prusa digest collection and replay are separate and propagate failures", () => {
  for (const name of ["prusa-optimized-build", "prusa-optimized", "prusa-compiler-build", "prusa-compiler"]) {
    expect(replay([name], full, 17).exitCode).toBe(17);
    expect(replay([name, "--wasm"], full).exitCode).toBe(2);
  }
});

function prusaLauncher(docker, check, python = "exit 0", machine = "aarch64") {
  const temp = mkdtempSync(join(tmpdir(), "prusa-"));
  try {
    writeFileSync(join(temp, "curl"), "#!/bin/sh\nexit 0\n", { mode: 0o755 });
    writeFileSync(join(temp, "python3"), `#!/bin/sh\nset -eu\n${python}`, { mode: 0o755 });
    writeFileSync(join(temp, "uname"), `#!/bin/sh\necho 'Linux ${machine}'\n`, { mode: 0o755 });
    writeFileSync(join(temp, "docker"), `#!/bin/sh
set -eu
if [ "$1" = info ]; then echo linux/${machine}; exit; fi
${docker}`, { mode: 0o755 });
    const env = { ...process.env, TMPDIR: temp, PATH: `${temp}:${process.env.PATH}` };
    const script = resolve("engines/prusaslicer/verify.sh");
    const launch = cwd => (...args) => Bun.spawnSync(["sh", script, ...args], { cwd, env });
    check(launch(process.cwd()), launch(temp));
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
}

test("Prusa pattern replay cannot substitute the surface controls or digest collection", () => {
  expect(replay(["prusa-pattern"], full, 17).exitCode).toBe(17);
  expect(replay(["prusa-pattern", "--pattern-build"], full).exitCode).toBe(2);
  expect(replay(["prusa-surface"], full, 19).exitCode).toBe(19);
  expect(replay(["prusa-surface", "--surface-build"], full).exitCode).toBe(2);
  prusaLauncher("exit 17", run => {
    expect(run("--pattern", "--surface").exitCode).toBe(2);
    expect(run("--pattern-build", "--surface").exitCode).toBe(2);
  });
});

test.each(["surface", "pattern", "stock-plan"])("Prusa %s proposes both digests without executing or accepting a partial build", pair => {
  const flag = `--${pair}-build`;
  expect(replay([`prusa-${pair}-build`], full, 17).exitCode).toBe(17);
  const build = `
test "$1 $2 $3 $4" = "build --platform linux/arm64 --target"
case "$5" in
    ${pair}-native-digest) path=native ;;
    ${pair}-wasm-digest)
        test "$6 $7" = "--build-arg PLANNER_CXX_OPT=-O2"
        shift 2
        path=wasm-proposal
        test -s "$8/native/proposed.sha256"
        ;;
    *) exit 2 ;;
esac
test "$6 $7" = "--output type=local,dest=$8/$path"
if [ "${pair}" = stock-plan ]; then
    for file in stock/reference.cpp stock/fixture.hpp stock/wasm.hpp config/observer.cpp config/module.cpp config-reference.sha256 config/config.sha256 wasm/plan-singleton.sha256; do
        test -s "$8/$file"
    done
    test ! -d "$8/node_modules"
fi
mkdir "$8/$path"
echo "$path" > "$8/$path/proposed.sha256"
`;
  prusaLauncher(build, run => {
    const result = run(flag);
    expect(result.exitCode).toBe(0);
    expect(result.stdout.toString()).toBe("native\nwasm-proposal\n");
    expect(run("--surface", flag).exitCode).toBe(2);
    expect(run(flag, "--compiler").exitCode).toBe(2);
  });
  prusaLauncher(`${build}if [ "$path" = wasm-proposal ]; then exit 17; fi`, run => {
    const result = run(flag);
    expect(result.exitCode).toBe(17);
    expect(result.stdout.toString()).toBe("");
  });
});

test("Prusa export dependency check only collects the static report", () => {
  expect(replay(["prusa-export-link"], full, 17).exitCode).toBe(17);
  expect(replay(["prusa-export"], full).exitCode).toBe(2);
  prusaLauncher(`
test "$1 $2 $3 $4 $5" = "build --platform linux/arm64 --target export-link-report"
test "$6 $7" = "--build-arg PLANNER_CXX_OPT=-O2"
shift 2
test "$6 $7" = "--output type=local,dest=$8/report"
for file in wasm/export_link.py stock/plan-stock.sha256 stock/wasm.hpp config/module.cpp config/config.sha256; do
    test -s "$8/$file"
done
test ! -e "$8/node_modules"
test ! -e "$8/stock/run.sh"
mkdir "$8/report"
echo inventory > "$8/report/export-link.txt"
`, run => {
    const answer = run("--export-link");
    expect(answer.exitCode).toBe(0);
    expect(answer.stdout.toString()).toBe("inventory\n");
    expect(run("--export-link", "--stock-plan").exitCode).toBe(2);
    expect(run("--export").exitCode).toBe(2);
  });
  prusaLauncher("exit 17", run => {
    expect(run("--export-link").exitCode).toBe(17);
  });
});

test("stock planner proposal and locked replay cannot substitute one another", () => {
  expect(replay(["prusa-stock-plan"], full, 17).exitCode).toBe(17);
  const { strategy, steps } = workflow.jobs.replay;
  expect(strategy["fail-fast"]).toBe(false);
  expect(strategy.matrix.arch).toContain(`'prusa-stock-plan' && '["amd64","arm64"]'`);
  expect(strategy.matrix.arch).toContain(`'["amd64"]' || '["arm64"]'`);
  expect(steps.find(step => step.uses?.startsWith("docker/setup-qemu-action@")).if).not.toContain("prusa");
  prusaLauncher("exit 17", (run, withoutLock) => {
    expect(withoutLock("--stock-plan").exitCode).toBe(1);
    expect(run("--stock-plan").exitCode).toBe(17);
    expect(run("--stock-plan", "--stock-plan-build").exitCode).toBe(2);
    expect(run("--stock-plan-build", "--config-wasm").exitCode).toBe(2);
    expect(run("--stock-plan-build").exitCode).toBe(17);
  });
});

test.each([["x86_64", "amd64"], ["aarch64", "arm64"]])(
  "stock replay stages only the native %s controls and the common reviewed modules",
  (machine, cpu) => {
    prusaLauncher(`
case "$1" in
  build)
    test "$2 $3" = "--platform linux/${cpu}"
    for context do :; done
    src=engines/prusaslicer
    if [ "${cpu}" = amd64 ]; then
      cmp "$src/stock/amd64/candidate.sha256" "$context/candidate.sha256"
      cmp "$src/stock/amd64/config-reference.sha256" "$context/config-reference.sha256"
      cmp "$src/stock/amd64/stock-reference.sha256" "$context/stock/stock-reference.sha256"
      ! cmp -s "$src/candidate.sha256" "$context/candidate.sha256" || exit 3
    else
      cmp "$src/candidate.sha256" "$context/candidate.sha256"
      cmp "$src/config/config-reference.sha256" "$context/config-reference.sha256"
      cmp "$src/stock/stock-reference.sha256" "$context/stock/stock-reference.sha256"
    fi
    for file in config/config.sha256 config/measurements.json config/snapshots.json stock/plan-stock.sha256; do
      cmp "$src/$file" "$context/$file"
    done
    case "$5" in
      browser-stock) echo "$5" > "$9" ;;
      stock-replay) echo "$5" > "$7" ;;
      *) exit 4 ;;
    esac ;;
  run)
    case "$*" in
      *"--platform linux/${cpu} "*"--log-driver none stock-replay") exit 31 ;;
      *) exit 5 ;;
    esac ;;
  image) test "$2" = rm ;;
  *) exit 6 ;;
esac
`, run => {
      expect(run("--stock-plan").exitCode).toBe(31);
    }, "exit 0", machine);
  },
);

test.each(["surface", "pattern", "singleton"])("%s replay runs both locked images and transfers native fixtures", pair => {
  const native = pair === "singleton" ? "pattern" : pair;
  prusaLauncher(`
case "$1" in
    build)
        image=$5
        if [ "$image" = browser-${pair} ]; then
            test "$6 $7" = "--build-arg PLANNER_CXX_OPT=-O2"
            shift 2
        fi
        test "$6" = --iidfile
        echo "$image" > "$7"
        ;;
    run)
        for image do :; done
        echo "$image" >&2
        case "$image" in
            ${native}-fixtures) echo fixtures ;;
            browser-${pair}) test "$(cat)" = fixtures ;;
            *) exit 2 ;;
        esac
        ;;
    image) test "$2" = rm ;;
    *) exit 2 ;;
esac
`, run => {
    const result = run(`--${pair}`);
    expect(result.exitCode).toBe(0);
    expect(result.stderr.toString()).toBe(`${native}-fixtures\nbrowser-${pair}\n`);
  });
});

test("Prusa singleton replay and digest collection are distinct and propagate failure", () => {
  expect(replay(["prusa-singleton-build"], full, 17).exitCode).toBe(17);
  expect(replay(["prusa-singleton-build", "--pattern"], full).exitCode).toBe(2);
  expect(replay(["prusa-singleton"], full, 19).exitCode).toBe(19);
  expect(replay(["prusa-singleton", "--singleton-build"], full).exitCode).toBe(2);
  prusaLauncher("exit 17", run => {
    expect(run("--singleton", "--pattern").exitCode).toBe(2);
    expect(run("--singleton-build", "--compiler").exitCode).toBe(2);
  });
});

test("Prusa config replay requires its own lock and cannot fall back to the proposal", () => {
  expect(replay(["prusa-config-build"], full, 17).exitCode).toBe(17);
  expect(replay(["prusa-config"], full, 17).exitCode).toBe(17);
  expect(replay(["prusa-snapshot"], full, 17).exitCode).toBe(17);
  expect(replay(["prusa-config", "--config-build"], full).exitCode).toBe(2);
  prusaLauncher("exit 17", (run, withoutLock) => {
    expect(withoutLock("--config").stderr.toString()).toContain("Missing reviewed config-reference.sha256");
    expect(withoutLock("--snapshot").stderr.toString()).toContain("Missing reviewed config-reference.sha256");
    expect(run("--snapshot", "--config").exitCode).toBe(2);
    expect(run("--config").exitCode).toBe(17);
    expect(run("--config-build").exitCode).toBe(17);
    expect(run("--config", "--config-build").exitCode).toBe(2);
    expect(run("--config-build", "--config").exitCode).toBe(2);
  });
});

test.each([
  ["config", 0], ["config", 1], ["config", 2],
  ["snapshot", 0], ["snapshot", 1], ["snapshot", 2],
])("Prusa %s isolates both private streams and stops on failure %i", (mode, failure) => {
  prusaLauncher(`
case "$1" in
    build)
        test "$5 $6" = "config-replay --iidfile"
        for context do :; done
        test -s "$context/config-reference.sha256"
        test -s "$context/run.sh"
        echo config-image > "$7"
        ;;
    run)
        case "$*" in
            *"--network none --read-only --tmpfs "*"--log-driver none config-image") ;;
            *) exit 2 ;;
        esac
        n=1
        if [ -e "$TMPDIR/ran" ]; then n=2; fi
        touch "$TMPDIR/ran"
        echo "run $n" >&2
        echo "private $n"
        if [ "$n" = ${failure} ]; then exit 23; fi
        ;;
    image) test "$2" = rm ;;
    *) exit 2 ;;
esac
`, run => {
    const result = run(`--${mode}`);
    expect(result.exitCode).toBe(failure ? 23 : 19);
    expect(result.stdout.toString()).toBe("");
    expect(result.stderr.toString()).toBe(failure === 1 ? "run 1\n" : "run 1\nrun 2\n");
  }, `
if [ "$2" = -m ]; then
    test "$3" = engines.prusaslicer.config.${mode === "config" ? "replay" : "snapshot"}
    if [ "$3" = engines.prusaslicer.config.snapshot ]; then
        test "$4" = "$(dirname "$5")/source.tgz"
        shift
    fi
    test "$(cat "$4")" = "private 1"
    test "$(cat "$5")" = "private 2"
    exit 19
fi
`);
});

test("Prusa configuration WASM requires the locked replay, without native fallback", () => {
  expect(replay(["prusa-config-wasm"], full, 17).exitCode).toBe(17);
  expect(replay(["prusa-config-wasm-build"], full, 17).exitCode).toBe(17);
  prusaLauncher("exit 17", (run, withoutLock) => {
    expect(withoutLock("--config-wasm").exitCode).toBe(1);
    expect(run("--config-wasm").exitCode).toBe(17);
    expect(run("--config-wasm", "--config-wasm-build").exitCode).toBe(2);
    expect(run("--config-wasm-build", "--snapshot").exitCode).toBe(2);
    expect(run("--config-wasm-build").exitCode).toBe(17);
  });
});

test.each([
  ["config-wasm", 0], ["config-wasm", 19],
  ["stock-plan", 0], ["stock-plan", 19], ["stock-plan", 23],
])("Prusa %s passes private frames to Chromium only after successful controls (%i)", (mode, code) => {
  prusaLauncher(`
case "$1" in
    build)
        target=$5
        if [ "$target" = browser-config ] || [ "$target" = browser-stock ]; then
            test "$6 $7" = "--build-arg PLANNER_CXX_OPT=-O2"
            shift 2
        fi
        for context do :; done
        for file in config.sha256 measurements.json snapshots.json browser.mjs verify.mjs worker.mjs observer.cpp module.cpp; do
            test -s "$context/config/$file"
        done
        if [ "$target" = stock-replay ] || [ "$target" = browser-stock ]; then
            for file in stock-reference.sha256 plan-stock.sha256 run.sh compare.mjs; do
                test -s "$context/stock/$file"
            done
        fi
        echo "$target" > "$7"
        ;;
    run)
        for image do :; done
        echo "$image" >&2
        case "$image" in
            config-replay) echo private ;;
            browser-config) test "$(cat)" = frames ;;
            stock-replay)
                case "$*" in
                    *"--log-driver none --entrypoint /stock.sh stock-replay")
                        echo plans
                        if [ ${code} = 23 ]; then exit 23; fi ;;
                    *"--log-driver none stock-replay") echo private ;;
                    *) exit 2 ;;
                esac ;;
            browser-stock)
                case "$*" in
                    *"--platform linux/arm64 "*"--network none --read-only "*"EXPECTED_ARCH=arm64 "*) ;;
                    *) exit 25 ;;
                esac
                test "$(cat)" = "frames
plans" ;;
            *) exit 2 ;;
        esac
        ;;
    image) test "$2" = rm ;;
    *) exit 2 ;;
esac
`, run => {
    const result = run(`--${mode}`);
    expect(result.exitCode).toBe(code);
    expect(result.stdout.toString()).toBe("");
    const kind = mode === "stock-plan" ? "stock" : "config";
    const runs = kind === "stock" && code !== 19 ? 3 : 2;
    const host = kind === "stock" ? "Native stock comparison: linux/arm64\n" : "";
    expect(result.stderr.toString()).toBe(host + `${kind}-replay\n`.repeat(runs) + (code ? "" : `browser-${kind}\n`));
  }, `
if [ "$2" = -m ]; then
    test "$3" = engines.prusaslicer.config.snapshot
    test "$(cat "$5")" = private
    test "$(cat "$6")" = private
    test "$7" = --browser
    echo frames > "$(dirname "$5")/transfer"
    exit ${code === 19 ? 19 : 0}
fi
`);
});

test("single-binary proposals use the selected compiler flags without running a container", () => {
  prusaLauncher(`
echo "$1 $5" >&2
test "$1 $2 $3 $4" = "build --platform linux/arm64 --target"
if [ "$5" = config-digest ]; then
    test -s "$8/config/observer.cpp"
    test -s "$8/config/options.hpp"
    test -s "$8/config/record.hpp"
    test ! -d "$8/wasm"
fi
if [ "$5" = compiler-digest ] || [ "$5" = singleton-digest ] || [ "$5" = config-wasm-digest ]; then
    test "$6 $7" = "--build-arg PLANNER_CXX_OPT=-O2"
    shift 2
fi
if [ "$3" = config-wasm-digest ]; then
    for file in selection.hpp config/module.cpp config/options.hpp config/reader.hpp config/record.hpp wasm/plan-compiler.sha256; do
        test -s "$8/$file"
    done
    test ! -e "$8/config/observer.cpp"
    test ! -e "$8/node_modules"
fi
test "$6 $7" = "--output type=local,dest=$8/proposal"
mkdir "$8/proposal"
echo 'proposal' > "$8/proposal/proposed.sha256"
`, run => {
    for (const mode of ["optimized", "compiler", "singleton", "config", "config-wasm"]) {
      const flag = `--${mode}-build`;
      const result = run(flag);
      expect(result.exitCode).toBe(0);
      expect(result.stderr.toString()).toBe(`build ${mode}-digest\n`);
      expect(result.stdout.toString()).toBe("proposal\n");
      expect(run(flag, "--wasm").exitCode).toBe(2);
      expect(run("--wasm", flag).exitCode).toBe(2);
      expect(run("--optimized", flag).exitCode).toBe(2);
      expect(run("--compiler", flag).exitCode).toBe(2);
    }
    expect(run("--compiler", "--optimized").exitCode).toBe(2);
  });
});

test("Prusa requires the selected lock and compiler flags, with no fallback on build failure", () => {
  prusaLauncher(`
echo "$1 $5" >&2
if [ "$5" = browser-compiler ] || [ "$5" = browser-surface ] || [ "$5" = browser-pattern ] || [ "$5" = browser-singleton ]; then
    test "$6 $7" = "--build-arg PLANNER_CXX_OPT=-O2"
    shift 2
fi
test "$6" = --iidfile
exit 17
`, (run, withoutLock) => {
    expect(withoutLock("--surface").stderr.toString()).toContain("Missing reviewed surface.sha256");
    expect(withoutLock("--pattern").stderr.toString()).toContain("Missing reviewed pattern.sha256");
    for (const mode of ["optimized", "compiler", "singleton"]) {
      const missing = withoutLock(`--${mode}`);
      expect(missing.exitCode).toBe(1);
      expect(missing.stderr.toString()).toContain(`Missing reviewed plan-${mode}.sha256`);
    }
    for (const [flag, image] of [
      ["--wasm", "browser"], ["--optimized", "browser-optimized"], ["--compiler", "browser-compiler"],
      ["--surface", "browser-surface"], ["--pattern", "browser-pattern"], ["--singleton", "browser-singleton"],
    ]) {
      const result = run(flag);
      expect(result.exitCode).toBe(17);
      expect(result.stderr.toString()).toBe(`build ${image}\n`);
    }
  });
});

test("path digest collection and replay are separate, limited BuildKit jobs", () => {
  const builder = workflow.jobs.replay.steps.find(step => step.run?.includes("docker buildx create"));
  for (const name of ["orca-history", "orca-paths-build", "orca-paths"])
    expect(builder.if).toContain(`inputs.experiment == '${name}'`);
  expect(replay(["orca-paths-build"], full, 17).exitCode).toBe(17);
  expect(replay(["orca-paths"], full, 19).exitCode).toBe(19);
  expect(replay(["orca-paths", "--paths-build"], full).exitCode).toBe(2);
  expect(replay(["orca-paths-build", "--paths"], full).exitCode).toBe(2);
});

test("unknown inputs, launcher failures and missing independent evidence fail closed", () => {
  for (const args of [[], ["unknown"], ["orca-sdk", "user/path"]]) {
    expect(replay(args, full).exitCode).toBe(2);
  }
  expect(replay(["orca-capacity"], full, 17).exitCode).toBe(17);
  expect(replay(["orca-capacity"], short).exitCode).not.toBe(0);
  expect(replay(["orca-sdk"], { ...short, status: "match" }).exitCode).not.toBe(0);
});
