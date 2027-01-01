import { execFile, spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { promisify } from "node:util";
import { outputLimit } from "./receipt";

const exec = promisify(execFile);
const socket = "unix:///var/run/docker.sock";
const docker = (args: string[]) => ["--host", socket, ...args];
const maxReply = outputLimit + 16 * 1024 + 4;

export class CleanupError extends Error {
  constructor() { super("Native Orca container cleanup failed"); }
}

function hostArch() {
  if (process.platform === "linux") {
    if (process.arch === "x64") return "amd64";
    if (process.arch === "arm64") return "arm64";
  }
  throw Error("Orca native execution requires Linux AMD64 or ARM64");
}

export async function checkHost(image: string) {
  if (!/^sha256:[0-9a-f]{64}$/.test(image)) throw Error("Expected a trusted local Orca image ID");
  const arch = hostArch();
  const options = { timeout: 5_000, maxBuffer: 16_384 };
  const host = await exec("docker", docker(["info", "--format", "{{.OSType}}/{{.Architecture}}/{{.CgroupVersion}}"]), options);
  const machine = arch === "amd64" ? "x86_64" : "aarch64";
  if (![`linux/${arch}/2`, `linux/${machine}/2`].includes(host.stdout.trim())) {
    throw Error("Orca requires a matching local Docker host with cgroup v2");
  }
  const info = await exec("docker", docker(["image", "inspect", "--format", "{{.Id}} {{.Os}}/{{.Architecture}}", image]), options);
  if (info.stdout.trim() !== `${image} linux/${arch}`) throw Error("Wrong native Orca image identity or architecture");
  return arch;
}

function limits(name: string) {
  return [
    "create", "--interactive", "--pull", "never", "--name", name,
    "--network", "none", "--read-only", "--user", "65534:65534", "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges", "--ipc", "none", "--cgroupns", "private", "--log-driver", "none",
    "--cpus", "2", "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "128",
    "--ulimit", "core=0", "--ulimit", "fsize=524288",
    "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=67108864,mode=1777",
  ];
}

function collect(id: string, input: Uint8Array | undefined, signal: AbortSignal) {
  return new Promise<Buffer>((resolve, reject) => {
    signal.throwIfAborted();
    const child = spawn("docker", docker(["start", "--attach", "--interactive", id]), {
      stdio: ["pipe", "pipe", "ignore"],
    });
    const chunks: Buffer[] = [];
    let size = 0;
    let overflow = false;
    const stop = () => { child.kill("SIGKILL"); };
    signal.addEventListener("abort", stop, { once: true });
    child.on("error", reject);
    child.stdout.on("data", (chunk: Buffer) => {
      size += chunk.length;
      if (size > maxReply) {
        overflow = true;
        stop();
      } else if (!overflow) chunks.push(chunk);
    });
    child.stdin.on("error", () => {}); // Exit status is authoritative if the container refuses input.
    child.stdin.end(input);
    child.on("close", code => {
      signal.removeEventListener("abort", stop);
      if (signal.aborted) reject(signal.reason);
      else if (overflow) reject(Error("Orca response exceeded its byte limit"));
      else if (code !== 0) reject(Error("Native Orca container refused the job"));
      else resolve(Buffer.concat(chunks, size));
    });
  });
}

// Docker creation has no model bytes. Let it finish before cleanup even
// after cancellation, so a late creation cannot start an orphaned job.
export async function runContainer(image: string, mode: "probe" | "slice", input: Uint8Array | undefined,
  signal: AbortSignal, started?: () => void) {
  const name = `prism3d-orca-${randomUUID()}`;
  const options = { timeout: 5_000, maxBuffer: 16_384 };
  signal.throwIfAborted();
  let created = false;
  try {
    const receipt = await exec("docker", docker([...limits(name), image, mode]), options);
    created = true;
    const id = receipt.stdout.trim();
    if (!/^[0-9a-f]{64}$/.test(id)) throw Error("Docker did not return a container ID");
    const running = collect(id, input, signal);
    // Observe both the process and the caller even if cancellation is immediate.
    started?.();
    return await running;
  } finally {
    // This kills the isolated Orca process, not just its attached Docker CLI.
    // If Docker can't remove it, no result can be returned.
    await exec("docker", docker(["rm", "--force", name]), options).catch(() => {
      if (created) throw new CleanupError();
      // Keep the original creation error when no container was confirmed.
    });
  }
}
