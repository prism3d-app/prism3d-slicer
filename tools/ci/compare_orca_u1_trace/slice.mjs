import create from "./browser.mjs";

const log = [];
console.error = line => log.push(line);
const orca = await create();

self.onmessage = ({ data: xyz }) => {
    if (xyz.length !== 108 && xyz.length !== 252) throw Error("Unexpected U1 fixture");
    new Float32Array(orca.HEAPU8.buffer, orca._mesh(), xyz.length).set(xyz);
    const size = orca._slice(xyz.length / 9);
    if (!size || size > 524288) throw Error("Invalid U1 slice");
    const start = orca._gcode();
    const gcode = new TextDecoder("utf-8", { fatal: true }).decode(orca.HEAPU8.subarray(start, start + size));
    postMessage({ log, gcode });
};
