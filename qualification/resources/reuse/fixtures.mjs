import { writeFileSync } from "node:fs";
import { binaryStl, reuseFixtures } from "../fixtures.mjs";

const meshes = reuseFixtures();
const names = ["short", "pair", "taper"];
if (process.argv[3] === "--full") names.push("nine");
for (const name of names) {
  writeFileSync(`${process.argv[2]}/${name}.stl`, binaryStl(meshes[name]));
}
