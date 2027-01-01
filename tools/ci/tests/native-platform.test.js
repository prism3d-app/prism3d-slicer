import { expect, test } from "bun:test";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const native = [
  { arch: "amd64", runner: "ubuntu-24.04" },
  { arch: "arm64", runner: "ubuntu-24.04-arm" },
];

test("both native SDK and adapter matrices are mandatory inputs to CI passed", async () => {
  const { jobs } = Bun.YAML.parse(await Bun.file(".github/workflows/ci.yml").text());
  for (const id of ["sdk", "adapter"]) {
    const job = jobs[id];
    expect(jobs.verify.needs).toContain(id);
    expect(job.strategy).toEqual({ "fail-fast": false, matrix: { include: native } });
    expect(job["runs-on"]).toBe("${{ matrix.runner }}");
    expect(job["continue-on-error"]).toBeUndefined();
    expect(job.if).toBeUndefined();
    const check = job.steps.find(step => step.run?.includes("native-platform.sh"));
    expect(check.env.EXPECTED_ARCH).toBe("${{ matrix.arch }}");
    expect(check.run).toBe('sh tools/ci/native-platform.sh "$EXPECTED_ARCH"');
  }
  expect(jobs.sdk.steps.map(step => step.run)).toContain("bun run test:browser");
  expect(jobs.adapter.steps.map(step => step.run)).toContain("sh tools/ci/verify-slic3r.sh");
});

// Simulate runner and daemon identities, not successful compilation or execution.
function exercise(machine, daemon, args = []) {
  const cwd = mkdtempSync(join(tmpdir(), "platform-"));
  try {
    const tool = (name, body) => writeFileSync(join(cwd, name), `#!/bin/sh\nset -eu\n${body}\n`, { mode: 0o755 });
    tool("uname", 'test "$1" = -sm; echo "$MACHINE"');
    tool("docker", `
case "$1" in
    info) test "$3" = '{{.OSType}}/{{.Architecture}}'; echo "$DAEMON" ;;
    buildx)
        echo "$*" >> calls
        for arg do
            case "$arg" in type=local,dest=*) out=\${arg#type=local,dest=} ;; esac
        done
        mkdir -p "$out"; echo fixture > "$out/fixture.wasm" ;;
    run) echo "$*" >> calls ;;
    *) exit 2 ;;
esac`);
    tool("bun", 'test "$1" = build');
    const run = script => Bun.spawnSync(["sh", resolve(script), ...args], {
      cwd, env: { PATH: `${cwd}:${process.env.PATH}`, TMPDIR: cwd, MACHINE: machine, DAEMON: daemon },
    });
    const check = run("tools/ci/native-platform.sh");
    if (check.exitCode !== 0) return { error: check.stderr.toString() };
    const adapter = run("tools/ci/verify-slic3r.sh");
    expect(adapter.exitCode).toBe(0);
    return { arch: check.stdout.toString().trim(), calls: readFileSync(join(cwd, "calls"), "utf8").trim().split("\n") };
  } finally {
    rmSync(cwd, { recursive: true, force: true });
  }
}

for (const [arch, machine] of [["amd64", "x86_64"], ["arm64", "aarch64"]]) {
  test(`${arch} uses native compilation and Chromium for every synthetic build`, () => {
    for (const daemon of [arch, machine]) {
      const result = exercise(`Linux ${machine}`, `linux/${daemon}`, daemon === arch ? [arch] : []);
      expect(result.arch).toBe(arch);
      const builds = ["default", "integer", "broken", "rebuilt"];
      expect(result.calls).toHaveLength(builds.length + 1);
      for (const [index, name] of builds.entries()) {
        expect(result.calls[index]).toContain(`buildx build --platform linux/${arch} --network=none --build-arg PORT=${name}`);
      }
      expect(result.calls[builds.length]).toContain(`run --rm --platform linux/${arch} --network none --read-only`);
    }
  });
}

test("a different daemon, missing platform, or mislabeled runner never counts as native", () => {
  for (const input of [
    ["Linux x86_64", "linux/arm64"], ["Linux aarch64", "linux/amd64"],
    ["Darwin arm64", "linux/arm64"], ["Linux riscv64", "linux/riscv64"],
    ["Linux x86_64", "windows/amd64"], ["Linux x86_64", ""],
    ["Linux aarch64", "linux/arm64", ["amd64"]], ["Linux x86_64", "linux/amd64", [""]],
    ["Linux aarch64", "linux/arm64", ["arm64", "amd64"]],
  ]) expect(exercise(...input).error).toContain("matching native Linux");
});
