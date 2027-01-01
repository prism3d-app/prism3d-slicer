// Create a redistributable example for the offline prepared-plate runner.
import { writeFile } from "node:fs/promises";
import { join } from "node:path";
import { preparedPlateFixture } from "../../qualification/resources/prepared-plate.mjs";

const [destination] = process.argv.slice(2);
if (process.argv.length !== 3 || !destination) {
  throw Error("Usage: node engines/orca-adapter/example-plate.mjs EMPTY_DIRECTORY");
}

const { input, meshes } = preparedPlateFixture();
for (const [handle, bytes] of meshes) {
  await writeFile(join(destination, `${handle}.f32`), bytes, { flag: "wx" });
}
await writeFile(join(destination, "plate.json"), JSON.stringify(input, null, 2) + "\n", { flag: "wx" });
