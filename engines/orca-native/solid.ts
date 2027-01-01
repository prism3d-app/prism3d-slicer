import { unpack, type Port } from "../../families/slic3r/worker";
import { parseControl } from "../../packages/protocol/request";

type Job = Awaited<ReturnType<typeof unpack>>;
type Selected = Pick<Port, "description" | "catalog">;

export async function prepareSolid(message: { control: string; meshes: ArrayBuffer[] }, selected: Selected) {
  const job = await unpack(parseControl(message.control), message.meshes, selected);
  return { job, stl: placedSolid(job) };
}

function reflected(m: readonly number[]) {
  const [a, b, c, , d, e, f, , g, h, i] = m as readonly [
    number, number, number, number, number, number, number, number, number, number, number, number,
  ];
  return a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g) < 0;
}

function singleSolid(plate: Job["plate"]) {
  const part = plate.objects[0]?.parts[0];
  if (plate.objects.length !== 1 || plate.objects[0]!.parts.length !== 1 ||
      part?.kind !== "solid" || part.material !== 0 || plate.materials.length !== 1) {
    throw Error("Orca native requires one solid and one material");
  }
  return part;
}

function writeVertex(out: DataView, offset: number, point: readonly number[], m: readonly number[]) {
  let z = 0;
  for (let n = 0; n < 12; n += 4) {
    z = Math.fround(m[n]! * point[0]! + m[n+1]! * point[1]! + m[n+2]! * point[2]! + m[n+3]!);
    if (!(z >= 0 && z <= 250)) throw Error("Solid outside the generic 250 mm volume");
    out.setFloat32(offset + n, z, true);
  }
  return z;
}

/** Convert the single solid to binary STL after applying the plate transform. */
export function placedSolid({ plate, readMesh }: Job) {
  const part = singleSolid(plate);
  const mesh = readMesh(part.mesh);
  const input = new DataView(mesh.buffer, mesh.byteOffset, mesh.byteLength);
  const count = mesh.byteLength / 36;
  const bytes = new Uint8Array(84 + 50 * count);
  const out = new DataView(bytes.buffer);
  out.setUint32(80, count, true);
  const order = reflected(part.transform) ? [0, 2, 1] : [0, 1, 2];
  let nearestZ = Infinity;
  for (let face = 0; face < count; face++) {
    for (const [vertex, original] of order.entries()) {
      const offset = face * 36 + original * 12;
      const point = [0, 4, 8].map(delta => input.getFloat32(offset + delta, true));
      const z = writeVertex(out, 84 + face * 50 + 12 + vertex * 12, point, part.transform);
      nearestZ = Math.min(nearestZ, z);
    }
  }
  if (nearestZ !== 0) throw Error("Solid must touch the build plate");
  return bytes;
}
