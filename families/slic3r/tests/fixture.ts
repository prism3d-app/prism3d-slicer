import { engine, profiles } from "../../../packages/sdk/browser/fixture";
import artifacts from "./artifacts.json";
import { contentDigest } from "../../../packages/protocol/wire";

export type Variant = keyof typeof artifacts;

// Same U1, release, setting and preset names. Different inherited defaults.
export async function fixturePort(variant: Variant, limit: number) {
  const id = `fixture.${variant}`;
  const base = engine(id, "bounds");
  const spacing = variant === "default" ? 200 : 125;
  const parent = { id: "base", scope: "process" as const, values: { spacing } };
  const inherited = { ...parent, sha256: await contentDigest(parent) };
  const child = { id: "test", scope: "process" as const, parent: "base", values: {} };
  const process = { ...child, sha256: await contentDigest([inherited, child]) };
  const presets = [...profiles(id).presets.filter(p => p.scope !== "process"), inherited, process];
  const catalog = { distributionId: id, presets, catalogSha256: await contentDigest({ id, presets }) };
  const { selection } = base;
  const build = { ...selection.build, runtime: "fixture", artifactSha256: artifacts[variant] };
  const description = {
    ...base, maxOutputBytes: limit,
    selection: {
      ...selection, build, target: { printer: "U1", nozzleMicrons: 400 },
      profiles: { ...selection.profiles, catalogSha256: catalog.catalogSha256, process: { id: process.id, sha256: process.sha256 } },
    },
    settings: [{ scope: "process" as const, key: "spacing", type: "number" as const, min: 1, max: 500, unit: "µm" }],
  };
  return { description, catalog };
}
