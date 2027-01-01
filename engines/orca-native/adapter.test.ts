import { describe, expect, test } from "bun:test";
import { placedSolid } from "./solid";
import { outputLimit, readReceipt } from "./receipt";

describe("native geometry handoff", () => {
  function triangle(transform: number[]) {
    const mesh = new Uint8Array(new Float32Array([0,0,0, 1,0,0, 0,1,0]).buffer);
    return {
      plate: { objects: [{ parts: [{ kind: "solid", material: 0, mesh: "in", transform }] }], materials: [0] },
      readMesh: () => mesh,
    } as unknown as Parameters<typeof placedSolid>[0];
  }

  test("applies placement and preserves winding under reflection", () => {
    const solid = triangle([-1,0,0,10, 0,1,0,20, 0,0,1,0]);
    const stl = placedSolid(solid);
    const view = new DataView(stl.buffer);
    expect(view.getUint32(80, true)).toBe(1);
    expect(stl.length).toBe(134);
    expect(Array.from({ length: 9 }, (_, i) => view.getFloat32(96 + i * 4, true)))
      .toEqual([10,20,0, 10,21,0, 9,20,0]);
  });

  test("refuses undeclared geometry and placement", () => {
    expect(() => placedSolid(triangle([1,0,0,250, 0,1,0,20, 0,0,1,0])))
      .toThrow("outside");
    expect(() => placedSolid(triangle([1,0,0,10, 0,1,0,20, 0,0,1,1])))
      .toThrow("touch");
  });
});

describe("native result envelope", () => {
  function frame(data: unknown, result: Buffer) {
    const header = Buffer.from(JSON.stringify(data));
    const length = Buffer.alloc(4);
    length.writeUInt32LE(header.length);
    return Buffer.concat([length, header, result]);
  }
  const status = { warnings: [], estimates: { seconds: 30, grams: 0.5 } };

  test("preserves output bytes and estimates", () => {
    const bytes = Buffer.from("; output\n");
    const reply = readReceipt(frame(status, bytes));
    expect(reply.estimates).toEqual(status.estimates);
    expect(Buffer.from(reply.output)).toEqual(bytes);
  });

  test("refuses empty, oversized and malformed outputs", () => {
    expect(() => readReceipt(Buffer.alloc(3))).toThrow("Truncated");
    expect(() => readReceipt(frame(status, Buffer.alloc(0)))).toThrow("bounds");
    expect(() => readReceipt(frame(status, Buffer.alloc(outputLimit + 1)))).toThrow("bounds");
    expect(() => readReceipt(frame({ ...status, warnings: [{ code: "", message: "" }] }, Buffer.from("x"))))
      .toThrow("Invalid Orca receipt");
  });
});
