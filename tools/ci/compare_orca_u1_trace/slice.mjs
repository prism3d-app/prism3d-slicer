import create from "./browser.mjs";

const log = [];
console.error = line => log.push(line);
const orca = await create();

self.onmessage = ({ data: xyz }) => {
    new Float32Array(orca.HEAPU8.buffer, orca._mesh(), 108).set(xyz);
    const size = orca._slice(12);
    if (!size || size > 524288) throw Error("Invalid U1 slice");
    const start = orca._gcode();
    const gcode = new TextDecoder("utf-8", { fatal: true }).decode(orca.HEAPU8.subarray(start, start + size));
    postMessage({ log, gcode });
};
