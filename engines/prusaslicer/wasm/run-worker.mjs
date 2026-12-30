// Serialized by page.evaluate. Keep the deadline on the page, independent
// of the worker's clock and of how often progress messages arrive.
export async function runWorker(job) {
  const bytes = Uint8Array.fromBase64(job.base64);
  const worker = new Worker("/worker.mjs", { type: "module" });
  const started = performance.now();
  const phases = job.op === "plan_conformance"
    ? ["fetch", "digest", "compile", "instantiate", "execution", "reply"] : [];
  const ms = {};
  let phase = "startup", at, received = started, timer;
  function timing() {
    const now = performance.now();
    return { ms, phase, elapsedMs: now - started, sinceMessageMs: now - received };
  }
  function record(mark) {
    if (!phases.length || mark?.phase !== phases[0] || !Number.isFinite(mark.at) || mark.at < (at ?? 0))
      return false;
    if (at !== undefined) ms[phase] = mark.at - at;
    phase = phases.shift();
    at = mark.at;
    received = performance.now();
    return true;
  }
  try {
    return await new Promise((resolve, reject) => {
      timer = setTimeout(() => reject(Error(`${job.op} worker timeout ${JSON.stringify(timing())}`)), 5000);
      worker.onerror = event => reject(Error(event.message));
      worker.onmessage = ({ data }) => {
        if (typeof data === "string") return resolve({ error: data, timing: timing() });
        if (data instanceof Uint8Array) {
          if (phases.length) return reject(Error("missing worker phase"));
          return resolve({ output: data.toBase64(), timing: timing() });
        }
        if (!record(data)) reject(Error("invalid worker phase"));
      };
      worker.postMessage({ op: job.op, bytes, limit: job.limit, pin: job.pin }, [bytes.buffer]);
    });
  } finally {
    clearTimeout(timer);
    worker.terminate();
  }
}
