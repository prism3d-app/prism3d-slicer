// Opt-in local protocol-1 client. No application route or package installation.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { prepareRequest, type EngineDescription, type PreparedRequest } from "@prism3d/slicer/protocol";
import { repeatPair } from "./repeat";
import { fixtureMesh, placedBox } from "./stock/sdk-fixture";

type Pin = { id: string; sha256: string };
type Metadata = {
  commit: string; release: string; artifact: string; catalog: string; catalogSha256: string;
  targets: { H3C: { machine: Pin; process: Pin; basic: Pin; matte: Pin } };
};
type Mode = "single" | "pair" | "retarget" | "sdk-single";
const sha = (bytes: Uint8Array | string) => createHash("sha256").update(bytes).digest("hex");

function launch(image: string, command: string[], input = "") {
  assert.match(image, /^sha256:[a-f0-9]{64}$/);
  const result = spawnSync("docker", [
    "run", "-i", "--rm", "--pull", "never", "--platform", "linux/amd64", "--network", "none", "--read-only",
    "--user", "65534:65534", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
    "--cpus", "2", "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "128", "--ulimit", "core=0",
    "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777",
    image, "timeout", "-k", "2", "60", ...command,
  ], { input, timeout: 75_000, maxBuffer: 1024 * 1024 });
  if (result.stderr) process.stderr.write(result.stderr);
  if (result.error) throw result.error;
  return result;
}

function sandbox(image: string, command: string[], input = "") {
  const result = launch(image, command, input);
  assert.equal(result.status, 0, "Bambu sandbox failed");
  return result.stdout;
}

function target(image: string, mode: Mode, metadata: Metadata, adapterSha256: string) {
  const { machine, process, basic, matte } = metadata.targets.H3C;
  const filaments = mode === "pair" ? [basic, matte] : [basic];
  const distributionId = "bambu-studio";
  const catalogSha256 = metadata.catalogSha256;
  const description: EngineDescription = {
    selection: {
      protocol: 1,
      distribution: {
        id: distributionId, repository: "https://github.com/bambulab/BambuStudio",
        release: metadata.release, commit: metadata.commit,
      },
      build: {
        packageId: "bambu-studio.probe", packageVersion: metadata.release,
        runtime: "linux-amd64-test", adapterSha256, artifactSha256: metadata.artifact,
        manifestSha256: sha(JSON.stringify({ image, mode, metadata, adapterSha256 })),
      },
      profiles: { distributionId, catalogVersion: metadata.catalog, catalogSha256, machine, process, filaments },
      target: { printer: "Bambu Lab H3C", nozzleMicrons: 400 }, format: "3mf",
    },
    features: mode === "pair" ? ["multiMaterial"] : [],
    tools: 1, settings: [], maxInputBytes: 432, maxOutputBytes: 512 * 1024,
  };
  const presets = [
    { ...machine, scope: "machine" as const, values: {} },
    { ...process, scope: "process" as const, values: {} },
    ...filaments.map(pin => ({ ...pin, scope: "filament" as const, values: {} })),
  ];
  return { description, catalog: { distributionId, catalogSha256, presets } };
}

function box() {
  const vertices = [0, 1].flatMap(z => [[0, 0, z], [8, 0, z], [8, 8, z], [0, 8, z]]);
  const faces = [[3,2,1,0], [4,5,6,7], [0,1,5,4], [1,2,6,5], [2,3,7,6], [3,0,4,7]] as const;
  const points = faces.flatMap(([a, b, c, d]) => [a,b,c,a,c,d].flatMap(i => vertices[i]!));
  return new Uint8Array(new Float32Array(points).buffer);
}

async function prepare(mode: Mode, { description, catalog }: ReturnType<typeof target>) {
  const selection = description.selection;
  const slots = selection.profiles.filaments;
  const objects = slots.map((_, i) => ({
    id: `box${i}`, parts: [{
      id: `part${i}`, kind: "solid", material: i, mesh: "box", paint: [],
      transform: mode === "sdk-single" ? placedBox : [1,0,0,124 + i * 18, 0,1,0,128, 0,0,1,0],
    }],
  }));
  const plate = { id: mode, units: "mm", materials: slots.map(() => 0), layerHeights: [], objects };
  const overrides = { distributionId: catalog.distributionId, machine: {}, process: {}, filaments: slots.map(() => ({})), local: {} };
  const common = { protocol: 1, plate, overrides };
  const inputs = { meshes: new Map([["box", mode === "sdk-single" ? fixtureMesh() : box()]]), catalog };
  const check = JSON.stringify({ ...common, op: "validate", id: "check", selection });
  const checked = await prepareRequest(check, description, inputs);
  assert.equal(checked.op, "validate");
  const control = JSON.stringify({ ...common, op: "slice", id: mode, recipe: checked.recipe });
  const job = await prepareRequest(control, description, inputs);
  assert.equal(job.op, "slice");
  return job;
}

function input(job: Extract<PreparedRequest, { op: "slice" }>) {
  const rows = job.plate.objects.map(({ parts }) => {
    assert.equal(parts.length, 1);
    const part = parts[0]!;
    assert.equal(part.kind, "solid");
    const points = new Float32Array(job.readMesh(part.mesh).buffer);
    return [part.material, ...part.transform, ...points].join(" ");
  });
  return [`${job.plate.id} ${rows.length}`, ...rows].join("\n");
}

function inspected(reply: Buffer, job: Extract<PreparedRequest, { op: "slice" }>) {
  const end = reply.indexOf(10);
  assert.ok(end > 0 && end <= 4096);
  const evidence = JSON.parse(reply.subarray(0, end).toString());
  const archive = reply.subarray(end + 1);
  assert.equal(archive.readUInt32LE(), 0x04034b50);
  assert.ok(archive.length <= job.maxOutputBytes);
  assert.equal(evidence.model, "N10");
  assert.ok(evidence.diagnostics.includes("invalid-T65535"));
  const output = { bytes: archive.length, sha256: sha(archive) };
  return { archive, evidence, output };
}

function inspect(reply: Buffer, job: Extract<PreparedRequest, { op: "slice" }>) {
  const { evidence, output } = inspected(reply, job);
  // The archive stays in memory. The test emits only evidence and an identity.
  console.log(JSON.stringify({ mode: job.plate.id, decision: "blocked", evidence, result: { recipe: job.recipe, output } }));
  return evidence.commands;
}

async function exercise(image: string, capture?: string) {
  const pins = sandbox(image, ["cat", "/in/profiles.json"]);
  assert.equal(sha(pins), "acee5bccfa8d821678008dab3b707967ae9bc538321b39e8e7a138eaf8ed6561");
  const metadata: Metadata = JSON.parse(pins.toString());
  const files = ["/binding", "/release.py", "/evidence.py", "/presets.py"];
  const adapter = sha(sandbox(image, ["sha256sum", ...files]));
  if (capture !== undefined) {
    const job = await prepare("sdk-single", target(image, "sdk-single", metadata, adapter));
    const { archive, evidence } = inspected(sandbox(image, ["/binding"], input(job)), job);
    const result = spawnSync("python3", ["-B", "-m", "engines.bambu-studio.compare-sdk", capture], {
      input: JSON.stringify({ archive: archive.toString("base64"), evidence, recipe: job.recipe }),
      stdio: ["pipe", "inherit", "inherit"],
    });
    if (result.error) throw result.error;
    process.exitCode = result.status ?? 1;
    return;
  }
  for (const mode of ["single", "pair", "retarget"] as const) {
    const job = await prepare(mode, target(image, mode, metadata, adapter));
    const plate = input(job);
    if (mode === "pair") {
      repeatPair("reference", () => launch(image, ["/binding"], plate), reply => inspect(reply, job));
    } else {
      inspect(sandbox(image, ["/binding"], plate), job);
    }
  }
}

const [, , image, capture] = process.argv;
assert.ok(image && process.argv.length <= 4, "Expected a release image ID and optional internal SDK capture");
await exercise(image, capture);
