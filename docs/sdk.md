# Slice with a disposable browser worker

`@prism3d/slicer` is a private, pre-release TypeScript package for browser
bundlers. It has no application or registry dependency. It accepts
[protocol 1](plate-protocol.md) only. An incompatible protocol or a changed
pin is a refusal, not a request to fall back to a different version.

## Host responsibilities

Create a client for each eligible combination from **trusted metadata**.
Do not derive eligibility from the document. The host owns preferences,
grants, qualification and delivery. A description contains settings
definitions and pins, not full catalog or executable bytes.

```ts
import { createClient } from "@prism3d/slicer";

const client = createClient(description, {
  profiles: (selection, signal) => host.verifiedProfiles(selection, signal),
  worker: (selection, signal) => host.openVerifiedWorker(selection, signal),
});
const listed = await client.request('{"protocol":1,"id":"list","op":"describe"}');
if (listed.op !== "describe") throw Error("Unexpected response");
```

`describe` reads neither source. Both `validate` and `slice` check the
complete set of mesh handles and copy referenced views before loading
profiles. Missing or unused handles are refused without an asset request.
Edits to the map or bytes affect only later invocations. `validate` resolves
only the selected profiles. `slice` resolves them again and verifies the resulting recipe
**before** asking for a worker. The source must check current access and
verify all pins on every use, even offline. It must honor the supplied
signal, release pending work on abort and return a fresh `Worker` or
`EngineChannel` per invocation. The signal ends with the invocation, even
on success. A host with an existing isolated runner can implement the
channel using `EventTarget`, forward the request to that runner and stop
it on `terminate()`. The host must still isolate the actual engine.
Keep permission and revision signals live until the request settles:
worker termination precedes final output verification. Recheck permission
and recipe currency before using a retained result.

The worker is **host-owned** code. Do not execute package JavaScript.
The host installs only approved assets, limits WASM imports and enforces
memory, scratch and output budgets during writes. The client checks the
result independently; accepting a message is not a sandbox or proof of
toolpath quality. The synthetic consumer does not establish compatibility
with a real package or authorize one.

## Validate, slice and release

```ts
const options = {
  meshes, // Map<string, Uint8Array>, not transferred out of the editor
  signal: access, // abort on permission loss or a superseding edit
  timeoutMs: budgetMs,
  onEvent: event => showForThisPlate(event),
};
const checked = await client.request(JSON.stringify({
  protocol: 1, id: "check-1", op: "validate", selection: listed.description.selection,
  plate, overrides,
}), options);
if (checked.op !== "validate") throw Error("Unexpected response");
const completed = await client.request(JSON.stringify({
  protocol: 1, id: "slice-1", op: "slice", recipe: checked.recipe, plate, overrides,
}), options);
if (completed.op !== "slice") throw Error("Unexpected response");
try {
  await saveLocally(completed.file.download(), completed.result, completed.estimates);
} finally {
  completed.file.dispose();
}
```

`file.download()` returns a `Blob` of the exact checked bytes. Disposal
releases the handle's reference and forbids further downloads. The caller
owns any Blob or object URL it created. `completed.result` is the serializable
[recipe and output identity](recipe-identity.md), not the file itself.

Use a fresh ID for each job. Send `{"protocol":1,"op":"cancel","id":"slice-1"}`
through `client.request` to cancel that invocation, or abort its external
signal. Do not reuse a signal across jobs unless they share a lifetime.
Cancellation rejects the original request, stops the worker (including
one arriving late), and discards incomplete output. The deadline includes
loading, preparation and output verification. The host should also discard
results for superseded edits that completed before cancellation.

Protocol and pin errors retain their original types. `SliceError.reason`
distinguishes `busy`, `stale`, `cancelled`, `timeout`, `worker`, `engine`,
`invalid-reply` and `disposed`. An engine refusal carries a diagnostic
code and message. Treat diagnostics as text, not markup. Source errors
propagate to the caller. No error switches engines or starts an upload.

## Worker boundary

The client posts `{ control, meshes }` once. `control` is a JSON
`WorkerRequest` with resolved settings and the immutable plate. `meshes`
contains owned `ArrayBuffer` transfers in `plate.meshes` order. Replies
are `{ control }` with a JSON `WorkerReply` carrying the same protocol
and invocation ID. Both directions limit control data to 1 MiB.

- `progress`: `percent` from 0 through 100. `warning`: `code` and `message`.
- `failed`: a terminal `code` and `message`. No bytes.
- `complete`: `result` with the exact recipe, byte count and SHA-256;
  `estimates` with `seconds` and `grams` (null if unknown). Transfer
  one `output` buffer alongside `control`. No chunks, empty files, stale
  IDs or extra fields. The client terminates the worker and checks the
  size, digest and recipe before returning a handle.

Run `bun run test:browser` after installing Chromium. The
[standalone consumer](../packages/sdk/browser/consumer.ts) checks
discovery, unsupported settings, cancellation, failure, recovery and
an actual download. It distinguishes an engine diagnostic named `timeout`
(`reason: "engine"`) from the SDK terminating a stalled worker after
progress (`reason: "timeout"`). The same client retries the validated
plate in a fresh worker. The two-second test deadline is not an engine
performance budget. The [worker](../packages/sdk/browser/triangle.worker.ts)
reports a transformed triangle coordinate, not printable G-code.

The same test also loads the [Orca caller](../engines/orca-adapter/consumer.ts)
against the packed SDK. With a synthetic catalog it rejects an unsupported
setting and an edited plate before requesting the module, then refuses
the wrong module bytes. A separate synthetic worker verifies that an
engine `timeout` diagnostic cannot stand in for SDK termination.
For actual upstream slicing, run the
[headless Orca API replay](../engines/orca-adapter/README.md#reproduce).
It exercises both Snapmaker printer targets in stock OrcaSlicer and
checks complete downloads. It does not install or qualify an engine.
