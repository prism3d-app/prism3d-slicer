import type { EngineSource } from "@prism3d/slicer";
import type { EngineDescription } from "@prism3d/slicer/protocol";

export declare function openNativeOrca(image: string, signal: AbortSignal): Promise<{
  description: EngineDescription;
  source: EngineSource;
  /** Wait for the current container to be removed after cancellation. */
  idle(): Promise<void>;
}>;
