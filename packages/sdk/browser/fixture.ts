import type { EngineDescription, ProfileCatalog, SliceRecipe } from "@prism3d/slicer/protocol";

// Synthetic identities. Neither engine is a real package or a printable target.
export function engine(id = "triangle", format = "gcode"): EngineDescription {
  const sha256 = "a".repeat(64);
  const preset = { id: "test", sha256 };
  return {
    selection: {
      protocol: 1,
      distribution: { id, repository: "https://example.invalid/test", release: "1", commit: "b".repeat(40) },
      build: {
        packageId: id, packageVersion: "1", runtime: "test",
        manifestSha256: sha256, adapterSha256: sha256, artifactSha256: sha256,
      },
      profiles: {
        distributionId: id, catalogVersion: "1", catalogSha256: sha256,
        machine: preset, process: preset, filaments: [preset],
      },
      target: { printer: "Test", nozzleMicrons: 400 },
      format,
    },
    features: [], tools: 1, maxInputBytes: 36, maxOutputBytes: 128,
    settings: [{ scope: "process", key: "quality", type: "choice", choices: ["draft", "fine"] }],
  };
}

export function profiles(distributionId: string): ProfileCatalog {
  const sha256 = "a".repeat(64);
  return {
    distributionId, catalogSha256: sha256,
    presets: [
      { scope: "machine", id: "test", sha256, values: {} },
      { scope: "process", id: "test", sha256, values: { quality: "draft" } },
      { scope: "filament", id: "test", sha256, values: {} },
    ],
  };
}

export function fixture(description = engine()) {
  const { selection } = description;
  const mesh = new Uint8Array(new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 0]).buffer);
  const meshes = new Map([["triangle", mesh]]);
  const part = {
    id: "solid", kind: "solid", mesh: "triangle", material: 0, paint: [],
    transform: [1, 0, 0, 30, 0, 1, 0, 0, 0, 0, 1, 0],
  };
  const plate = {
    id: "one", units: "mm", materials: [0], layerHeights: [],
    objects: [{ id: "box", parts: [part] }],
  };
  const overrides = {
    distributionId: selection.distribution.id, machine: {}, process: { quality: "fine" }, filaments: [{}], local: {},
  };
  const validate = () => JSON.stringify({ protocol: 1, op: "validate", id: "check", selection, plate, overrides });
  const slice = (recipe: SliceRecipe, id = "slice") =>
    JSON.stringify({ protocol: 1, op: "slice", id, recipe, plate, overrides });
  return { validate, slice, mesh, overrides, options: { meshes, timeoutMs: 10_000 } };
}
