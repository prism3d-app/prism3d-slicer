import type { EngineSource } from "@prism3d/slicer";
import type { EngineDescription } from "@prism3d/slicer/protocol";

export declare function openOrca(base: URL, index: number, signal: AbortSignal): Promise<{
  description: EngineDescription;
  source: EngineSource;
}>;
