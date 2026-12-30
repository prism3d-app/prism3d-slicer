// Executed in the offline page, not the Playwright driver.
export async function trial({ session, fixture, cancelAt, deadlineMs, limits, full }) {
  const mesh = session.meshes[fixture];
  const before = mesh.slice();
  const start = performance.now();
  const worker = new Worker(session.url, { type: "module" });
  const result = await new Promise((resolve) => {
    const stats = { progress: 0, outputBytes: 0 };
    let ready;
    const deadline = setTimeout(() => finish("deadline"), deadlineMs);

    function finish(outcome) {
      clearTimeout(deadline);
      worker.onmessage = null;
      worker.terminate();
      resolve({ ...stats, elapsedMs: performance.now() - start, outcome });
    }

    worker.onerror = worker.onmessageerror = () => finish("worker-error");
    worker.onmessage = ({ data }) => {
      if (typeof data === "number") {
        stats.progress = data;
        if (cancelAt !== null && data >= cancelAt) finish("cancelled");
        return;
      }
      if ("loadMs" in data) {
        ready = data.ready;
        stats.startupMs = performance.now() - start;
        stats.loadMs = data.loadMs;
        stats.initialHeapBytes = data.initialHeapBytes;
        return;
      }
      if ("walls" in data) {
        const { at, ...sample } = data.walls;
        (stats.walls ??= []).push({ ms: at - ready, progress: stats.progress, ...sample });
        return;
      }
      if (full && "capacity" in data) {
        (stats.memory ??= []).push({ ms: data.at - ready, progress: data.percent, bytes: data.capacity });
        return;
      }
      if (full && "moves" in data) {
        stats.moves = data.moves;
        return;
      }
      stats.sliceMs = data.sliceMs;
      stats.heapBytes = data.heapBytes;
      if (data.evidence) stats.evidence = data.evidence;
      if (data.output instanceof ArrayBuffer) {
        stats.outputBytes = data.output.byteLength;
        if (full) {
          session.output = new Uint8Array(data.output);
          return finish(data.outcome);
        }
        const compare = limits?.reuse !== undefined;
        const text = new TextDecoder("utf-8", { fatal: compare, ignoreBOM: compare }).decode(data.output);
        if (compare) stats.gcode = text;
        stats.layers = Number(/^; total layers count = (\d+)$/m.exec(text)?.[1]);
        stats.printEnd = /^PRINT_END\b/m.test(text);
      }
      finish(data.outcome);
    };
    worker.postMessage({ points: mesh, limits }); // clone, never transfer the retained fixture
  });
  result.retained = before.length === mesh.length && before.every((n, i) => mesh[i] === n);
  return result;
}
