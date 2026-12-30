import type { EngineDescription, ProfileCatalog } from "@prism3d/slicer/protocol";
import { contentDigest, sha256 } from "../../packages/protocol/wire";

type Preset = { id: string; sha256: string };
interface Target {
  machine: Preset;
  process: Preset;
  filaments: Preset[];
  printer: string;
  nozzleMicrons: number;
  tools: number;
  bed: string;
  layerHeight: number;
}

export interface Pins {
  wasm: string;
  catalog: string;
  worker: string;
}

// Host policies for this offline diagnostic only. A document cannot
// increase a ceiling. Retain the small output budget unless opted in.
export const maxInput = 4096 * 36;
export const defaultOutput = 512 * 1024;
export const maxOutput = 160 * 1024 ** 2;
export const maxScratch = 320 * 1024 ** 2;
const distribution = {
  id: "orca", repository: "https://github.com/OrcaSlicer/OrcaSlicer",
  release: "2.5.5", commit: "3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a",
};

function pin({ id, sha256 }: Preset) {
  return { id, sha256 };
}

/** The test host, never the document, selects a row of the verified native catalog. */
export async function select(pins: Pins, bytes: ArrayBuffer, index: number, limit = defaultOutput) {
  if (await sha256(new Uint8Array(bytes)) !== pins.catalog) throw Error("Unexpected catalog");
  const data: { version: string; targets: Target[] } = JSON.parse(new TextDecoder().decode(bytes));
  const row = data.targets[index];
  if (!row || !Number.isSafeInteger(index) || !Number.isSafeInteger(limit) || limit < 1 || limit > maxOutput) {
    throw Error("Invalid host selection");
  }
  const machine = pin(row.machine), process = pin(row.process), filaments = row.filaments.map(pin);
  const profiles = {
    distributionId: distribution.id, catalogVersion: data.version, catalogSha256: pins.catalog,
    machine, process, filaments,
  };
  const catalog: ProfileCatalog = {
    distributionId: distribution.id, catalogSha256: pins.catalog,
    presets: [
      { ...machine, scope: "machine", values: { curr_bed_type: row.bed } },
      { ...process, scope: "process", values: { layer_height: row.layerHeight } },
      ...filaments.map(p => ({ ...p, scope: "filament" as const, values: {} })),
    ],
  };
  const description: EngineDescription = {
    selection: {
      protocol: 1, distribution, profiles, format: "gcode",
      target: { printer: row.printer, nozzleMicrons: row.nozzleMicrons },
      build: {
        packageId: "orca.plate", packageVersion: "0.2.0", runtime: "wasm32-serial",
        manifestSha256: await contentDigest(pins), adapterSha256: pins.worker, artifactSha256: pins.wasm,
      },
    },
    maxOutputBytes: limit, maxInputBytes: maxInput, tools: row.tools,
    features: filaments.length > 1 ? ["multiMaterial"] : [],
    settings: [
      { scope: "machine", key: "curr_bed_type", type: "choice", choices: [row.bed] },
      { scope: "process", key: "layer_height", type: "number", min: 0.10, max: 0.20, unit: "mm" },
    ],
  };
  return { description, catalog };
}
