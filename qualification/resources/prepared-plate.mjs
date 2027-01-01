import { boxFixture } from "./fixtures.mjs";

export function preparedPlateFixture() {
  const box = boxFixture();
  const short = box.map((coordinate, i) => i % 3 === 2 ? coordinate / 2 : coordinate);
  const parts = [["tall", box, 0], ["short", short, 35]];
  const input = {
    index: 3, // Generic Marlin / 0.4 mm / Generic PLA in the pinned catalog.
    plate: {
      id: "two-solids", units: "mm", materials: [0], layerHeights: [],
      objects: parts.map(([handle, , dx], i) => ({
        id: i ? "box1.stl" : "box.stl",
        parts: [{
          id: `${handle}-solid`, kind: "solid", mesh: handle, material: 0, paint: [],
          transform: [1, 0, 0, dx, 0, 1, 0, 0, 0, 0, 1, 0],
        }],
      })),
    },
    overrides: { distributionId: "orca", machine: {}, process: { layer_height: 0.15 }, filaments: [{}], local: {} },
  };
  const meshes = parts.map(([handle, points]) => {
    // Unindexed XYZ triangles, little-endian float32.
    const bytes = Buffer.alloc(points.length * 4);
    points.forEach((value, i) => bytes.writeFloatLE(value, i * 4));
    return [handle, bytes];
  });
  return { input, meshes };
}
