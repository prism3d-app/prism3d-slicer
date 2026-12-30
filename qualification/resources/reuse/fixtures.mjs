import { writeFileSync } from "node:fs";
import { binaryStl, reuseFixtures } from "../fixtures.mjs";

const meshes = reuseFixtures();
for (const name of ["short", "pair", "taper"]) {
  writeFileSync(`${process.argv[2]}/${name}.stl`, binaryStl(meshes[name]));
}
