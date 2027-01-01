// Ordinary browser consumer. This file builds in a project that has only
// the two installed tarballs, without any of the slicer's test runners.
import { createClient, type SliceEvent } from "@prism3d/slicer";
import { openOrca } from "@prism3d/slicer-orca";

export async function slicePlate(
  base: URL,
  { index, plate, overrides }: { index: number; plate: unknown; overrides: unknown },
  meshes: ReadonlyMap<string, Uint8Array>,
) {
  const signal = AbortSignal.timeout(60_000);
  const { description, source } = await openOrca(base, index, signal);
  const client = createClient(description, source);
  const listed = await client.request('{"protocol":1,"id":"list","op":"describe"}');
  if (listed.op !== "describe") throw Error("Expected description");
  const events: SliceEvent[] = [];
  const options = { meshes, signal, timeoutMs: 60_000, onEvent: (event: SliceEvent) => events.push(event) };
  const job = { protocol: 1, plate, overrides };
  const checked = await client.request(JSON.stringify({
    ...job, id: "prepare", op: "validate", selection: listed.description.selection,
  }), options);
  if (checked.op !== "validate") throw Error("Expected validated plate");
  const done = await client.request(JSON.stringify({
    ...job, id: "slice", op: "slice", recipe: checked.recipe,
  }), options);
  if (done.op !== "slice") throw Error("Expected finished slice");
  try {
    return { file: done.file.download(), result: done.result, estimates: done.estimates, events };
  } finally {
    done.file.dispose();
  }
}
