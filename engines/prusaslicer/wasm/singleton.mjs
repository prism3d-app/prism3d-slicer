import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readPlan } from "./plan-trace.mjs";
import { first } from "./surface-trace.mjs";

// Byte equality decides the gate. Decoding is only for locating drift:
// keep the first changed field on every affected layer, including walls.
function differences(reference, candidate) {
  const native = readPlan(reference);
  let actual;
  try {
    actual = readPlan(candidate);
  } catch {
    const index = reference.findIndex((byte, i) => candidate[i] !== byte);
    return { malformed: true, firstByte: index < 0 ? reference.length : index };
  }
  return native.flatMap((expected, i) => {
    const change = first(expected, actual[i], "plan", true);
    return change ? [{ layer: i + 1, ...change }] : [];
  });
}

// Collect valid worker results from every mesh before rejecting drift.
// A timeout, trap or refusal remains an immediate failure.
export async function verifySingleton(controls, run, log = console.log) {
  const failures = [], retries = [];
  function check(name, stage, reference, bytes, initial) {
    if (!Buffer.isBuffer(bytes)) assert.fail(`singleton ${name} ${stage}: ${bytes}`);
    const exact = bytes.equals(reference);
    const matchesInitial = initial === undefined ? null : bytes.equals(initial);
    log("singleton plan", JSON.stringify({
      name, stage, bytes: bytes.length, nativeBytes: reference.length,
      sha256: createHash("sha256").update(bytes).digest("hex"),
      exact, matchesInitial, differences: exact ? [] : differences(reference, bytes),
    }));
    if (!exact || matchesInitial === false) failures.push(`${name} ${stage}`);
  }

  for (const { name, xyz, reference } of controls) {
    const initial = await run("plan", xyz);
    check(name, "initial", reference, initial);
    check(name, "repeat", reference, await run("plan", xyz), initial);
    retries.push({ name, xyz, reference, initial });
  }
  for (const { name, xyz, reference, initial } of retries) {
    log(`${name}: checking singleton conformance and exact retry`);
    const retry = await run("plan_conformance", xyz, initial.length);
    check(name, "conformance", reference, retry, initial);
  }
  assert.equal(failures.length, 0, `singleton plan drift: ${failures.join(", ")}`);
}
