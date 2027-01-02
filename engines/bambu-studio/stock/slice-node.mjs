import { writeFile } from "node:fs/promises";
import create from "./slice.mjs";
import { runSlice } from "./slice-runtime.mjs";

const { gcode, archive, logs } = await runSlice(create);
for (const line of logs) console.log(line);
await Promise.all([writeFile("h3c.gcode", gcode), writeFile("h3c.3mf", archive)]);
