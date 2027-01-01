import type { EngineDescription, ProfileCatalog } from "@prism3d/slicer/protocol";

export const machine = "Original Prusa MINI & MINI+ Input Shaper";
export const process = "0.20mm SPEED @MINIIS 0.4";
export const filament = "Prusament PLA @MINIIS";
export const upstream = "9d6d12461f0ac466fa3f923a266a6ba818ef464a";
export const vendorPath = "/data/vendor/PrusaResearch.ini";
export const vendorIni = new TextEncoder().encode("[vendor:PrusaResearch]\nmodel:MINIIS = 0.4\n");
export const boxSha = "6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3";
export const catalogSha = "a6155d92471d3b0ae11bed051bb04a4c1157fd6b05fef22416eafd12bce9c839";
export const maxBytes = 512 * 1024;
export const unitTransform = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0] as const;
export type Format = "gcode" | "bgcode";
export type Digests = { wasm: string; glue: string; worker: string; settings: string };
export type Candidate = { pins: Digests; format: Format; settings: string };

export async function digest(bytes: BufferSource | string) {
  const input = typeof bytes === "string" ? new TextEncoder().encode(bytes) : bytes;
  return new Uint8Array(await crypto.subtle.digest("SHA-256", input)).toHex();
}

// Include the entire pinned INI in each preset identity. The stock CLI, not
// this projection, resolves inheritance. No setting override is advertised.
export async function select(pins: Digests, format: Format) {
  const manifestSha256 = await digest(JSON.stringify(["prusa-mini-fixture-v1", upstream, catalogSha, pins]));
  const [m, p, f] = await Promise.all([
    digest(JSON.stringify([catalogSha, "machine", machine])),
    digest(JSON.stringify([catalogSha, "process", process])),
    digest(JSON.stringify([catalogSha, "filament", filament])),
  ]);
  const description: EngineDescription = {
    selection: {
      protocol: 1,
      distribution: { id: "prusa", repository: "https://github.com/prusa3d/PrusaSlicer", release: "2.9.8", commit: upstream },
      build: {
        packageId: "prusa-mini-fixture", packageVersion: "0.0.0",
        manifestSha256, artifactSha256: pins.wasm, adapterSha256: pins.worker, runtime: "chromium-pthreads-fixture",
      },
      profiles: {
        distributionId: "prusa", catalogVersion: "2.9.8", catalogSha256: catalogSha,
        machine: { id: machine, sha256: m }, process: { id: process, sha256: p },
        filaments: [{ id: filament, sha256: f }],
      },
      target: { printer: "MINIIS", nozzleMicrons: 400 },
      format,
    },
    tools: 1, features: [], maxInputBytes: 432, maxOutputBytes: maxBytes, settings: [],
  };
  const catalog: ProfileCatalog = {
    distributionId: "prusa", catalogSha256: catalogSha,
    presets: [
      { scope: "machine", id: machine, sha256: m, values: {} },
      { scope: "process", id: process, sha256: p, values: {} },
      { scope: "filament", id: filament, sha256: f, values: {} },
    ],
  };
  return { description, catalog };
}
