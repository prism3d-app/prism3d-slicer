import type { EngineDescription, ProfileCatalog } from "@prism3d/slicer/protocol";

type Preset = { id: string; sha256: string };
export type CatalogPins = {
  commit: string;
  release: string;
  catalog: string;
  catalogSha256: string;
  targets: { H3C: { machine: Preset; process: Preset; basic: Preset } };
};
export type Pins = { wasm: string; glue: string; runtime: string; worker: string };
export type Candidate = { pins: Pins; profiles: CatalogPins };
export const placedBox = [1, 0, 0, 128, 0, 1, 0, 132, 0, 0, 1, 0] as const;
export const meshBytes = 12 * 36;
export const artifactBytes = 2 * 1024 * 1024;

export async function digest(bytes: BufferSource | string) {
  const data = typeof bytes === "string" ? new TextEncoder().encode(bytes) : bytes;
  return new Uint8Array(await crypto.subtle.digest("SHA-256", data)).toHex();
}

export function fixtureMesh() {
  // The native probe compares every coordinate with its stock make_cube mesh.
  const vertices = [[8, 8, 0], [8, 0, 0], [0, 0, 0], [0, 8, 0], [8, 8, 1], [0, 8, 1], [0, 0, 1], [8, 0, 1]];
  const corners = [0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7, 0, 4, 7, 0, 7, 1,
    1, 7, 6, 1, 6, 2, 2, 6, 5, 2, 5, 3, 4, 0, 3, 4, 3, 5];
  const bytes = new Uint8Array(meshBytes);
  const view = new DataView(bytes.buffer);
  corners.flatMap(index => vertices[index]!).forEach((value, index) => view.setFloat32(index * 4, value, true));
  return bytes;
}

export async function select({ profiles, pins }: Candidate) {
  const { machine, process, basic } = profiles.targets.H3C;
  const manifestSha256 = await digest(JSON.stringify([
    "bambu-h3c-fixture-v1", profiles.commit, profiles.catalogSha256, machine, process, basic, pins,
  ]));
  const description: EngineDescription = {
    selection: {
      protocol: 1,
      distribution: { id: "bambu-studio", repository: "https://github.com/bambulab/BambuStudio",
        release: profiles.release, commit: profiles.commit },
      build: { packageId: "bambu-h3c-fixture", packageVersion: "0.0.0", manifestSha256,
        artifactSha256: pins.wasm, adapterSha256: pins.worker, runtime: "chromium-pthreads-fixture" },
      profiles: { distributionId: "bambu-studio", catalogVersion: profiles.catalog,
        catalogSha256: profiles.catalogSha256, machine, process, filaments: [basic] },
      target: { printer: "Bambu Lab H3C", nozzleMicrons: 400 },
      format: "3mf",
    },
    tools: 1, features: [], maxInputBytes: meshBytes, maxOutputBytes: artifactBytes, settings: [],
  };
  const catalog: ProfileCatalog = {
    distributionId: "bambu-studio", catalogSha256: profiles.catalogSha256,
    presets: [
      { scope: "machine", ...machine, values: {} },
      { scope: "process", ...process, values: {} },
      { scope: "filament", ...basic, values: {} },
    ],
  };
  return { description, catalog };
}
