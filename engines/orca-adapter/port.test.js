import { expect, test } from "bun:test";
import { bind } from "./port";
import { maxInput, maxOutput } from "./selection";

// Model the mounted MEMFS table and the direct (msync) entry separately.
// The synthetic native call may report success even after a failed close.
function dispatch(execute, scratchLimit = 16, limit = 4, request = {}) {
  const stream = {
    write({ node }, _buffer, _offset, length, position) {
      node.usedBytes = Math.max(node.usedBytes, position + length);
      return length;
    },
  };
  const memfs = {
    stream_ops: stream,
    ops_table: { file: { stream: { ...stream } } },
    resizeFileStorage(node, size) { node.usedBytes = size; },
  };
  const fs = { filesystems: { MEMFS: memfs }, streams: [], ErrnoError: Error };
  const engine = {
    FS: fs, HEAPU8: new Uint8Array(maxInput + 256),
    _no_space: () => 51, _gcode: () => 1, _grams: () => 2, _seconds: () => 3,
    _object_id: () => 8, _transform: () => 144, _mesh: () => 248,
    _add: () => 1,
    _execute(index, height, budget) {
      expect([index, height, budget]).toEqual([0, 0.2, limit]);
      return execute(memfs, fs, engine);
    },
  };
  engine.HEAPU8.set([0, 1, 2, 3, 4]);
  const { run, scratch } = bind(engine, 0, scratchLimit);
  const result = run({
    maxOutputBytes: limit, plate: { objects: [], materials: [] }, settings: { process: { layer_height: 0.2 } },
    ...request,
  }, () => {});
  return { result, scratch };
}

const file = name => ({ node: { name, usedBytes: 0 } });

const transform = [1, 0, 0, 30, 0, 1, 0, 0, 0, 0, 1, 0];
const solid = { kind: "solid", material: 0, mesh: "mesh", transform };
const object = { id: "part.stl", parts: [solid] };

test("stage a placed solid through the actual port before invoking the engine", () => {
  const mesh = new Uint8Array(new Float32Array([1, 2, 3, 4, 5, 6, 7, 8, 9]).buffer);
  const { result } = dispatch((_memfs, _fs, engine) => {
    expect(new TextDecoder().decode(engine.HEAPU8.subarray(8, 17))).toBe("part.stl\0");
    expect([...new Float64Array(engine.HEAPU8.buffer, 144, 12)]).toEqual(transform);
    expect(engine.HEAPU8.slice(248, 248 + mesh.length)).toEqual(mesh);
    return 4;
  }, 16, 4, { plate: { objects: [object], materials: [0] }, readMesh: () => mesh });
  expect(result.bytes).toEqual(new Uint8Array([1, 2, 3, 4]));
});

test("reject unsupported plate projections and count shared meshes for every instance", () => {
  const almostFull = new Uint8Array(maxInput - 36);
  for (const [objects, materials, failure] of [
    [[object], [1], "unsupported"],
    [[{ ...object, parts: [solid, solid] }], [0], "unsupported"],
    [[{ ...object, parts: [{ ...solid, material: null }] }], [0], "unsupported"],
    [Array(17).fill(object), [0], "limit"],
    [[object, object], [0], "limit"],
  ]) {
    const request = { plate: { objects, materials }, readMesh: () => almostFull };
    const { result, scratch } = dispatch(() => { throw Error("called native slicer"); }, 16, 4, request);
    expect(result).toEqual({ failure });
    expect(scratch.scratchBytes).toBe(0);
  }
});

test("invalid host budgets never enter native code", () => {
  for (const limit of [0, 0.5, NaN, maxOutput + 1]) {
    expect(dispatch(() => { throw Error("called native slicer"); }, 16, limit).result).toEqual({ failure: "limit" });
  }
});

test("bound each final rewrite, not first-pass size or cumulative scratch", () => {
  const { result, scratch } = dispatch(memfs => {
    const cached = memfs.ops_table.file.stream;
    cached.write(file("plate.gcode.tmp"), null, 0, 8, 0);
    const post = file("plate.gcode.tmp.postprocess");
    cached.write(post, null, 0, 2, 2); // sparse
    memfs.stream_ops.write(post, null, 0, 2, 0); // overwrite
    memfs.resizeFileStorage(file("plate.gcode.tmp.preheat").node, 4);
    return 4;
  });
  expect(result.bytes).toEqual(new Uint8Array([1, 2, 3, 4]));
  expect(scratch).toEqual({ scratchBytes: 16, firstPassBytes: 8, postBytes: 4, refusedGrowth: 0, refusedOutput: 0 });
});

test("an over-budget final flush is sticky, never charged to scratch or returned as a prefix", () => {
  for (const name of ["plate.gcode.tmp.postprocess", "plate.gcode.tmp.preheat", "plate.gcode"]) {
    const { result, scratch } = dispatch(memfs => {
      const out = file(name);
      memfs.stream_ops.write(out, null, 0, 3, 0);
      out.node.name = "plate.gcode.tmp"; // rename must not reset the cap
      expect(() => memfs.ops_table.file.stream.write(out, null, 0, 2, 3)).toThrow("51");
      expect(() => memfs.stream_ops.write(out, null, 0, 1, 3)).toThrow("51");
      expect(out.node.usedBytes).toBe(3);
      return 3;
    });
    expect(result).toEqual({ failure: "limit" });
    expect(scratch).toMatchObject({ scratchBytes: 3, refusedGrowth: 0, refusedOutput: 5 });
  }
});

test("direct writes, holes and truncate growth cannot bypass the final cap", () => {
  for (const grow of [
    (memfs, out) => memfs.stream_ops.write(out, null, 0, 1, 4),
    (memfs, out) => memfs.resizeFileStorage(out.node, 5),
  ]) {
    const { result, scratch } = dispatch(memfs => {
      const out = file("plate.gcode.tmp.postprocess");
      expect(() => grow(memfs, out)).toThrow("51");
      expect(out.node.usedBytes).toBe(0);
      return 0;
    });
    expect(result).toEqual({ failure: "limit" });
    expect(scratch).toMatchObject({ scratchBytes: 0, refusedGrowth: 0, refusedOutput: 5 });
  }
});

test("a scratch refusal remains distinguishable even if native retries with a larger write", () => {
  const { result, scratch } = dispatch(memfs => {
    const out = file("plate.gcode.tmp.postprocess");
    expect(() => memfs.stream_ops.write(out, null, 0, 4, 0)).toThrow("51");
    expect(() => memfs.resizeFileStorage(out.node, 5)).toThrow("51");
    return 4;
  }, 3);
  expect(result).toEqual({ failure: "limit" });
  expect(scratch).toMatchObject({ scratchBytes: 0, refusedGrowth: 4, refusedOutput: 0 });
});

test("never transfer from a job that left an open file behind", () => {
  const { result } = dispatch((memfs, fs) => {
    memfs.stream_ops.write(file("plate.gcode.tmp.postprocess"), null, 0, 4, 0);
    fs.streams.push({ path: "/tmp/orca-engine/slice-1/out/plate_1.gcode" });
    return 4;
  });
  expect(result).toEqual({ failure: "native" });
});
