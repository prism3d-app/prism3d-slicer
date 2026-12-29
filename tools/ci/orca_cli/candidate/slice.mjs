import create from "./browser.mjs";

const log = [];
console.error = line => log.push(line);
const orca = await create();

function read(start, size) {
    if (!size || size > 524288 || !start || start + size > orca.HEAPU8.length) {
        throw Error("Invalid U1 output");
    }
    return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true })
        .decode(orca.HEAPU8.subarray(start, start + size));
}

self.onmessage = ({ data: xyz }) => {
    if (xyz.length !== 108 && xyz.length !== 252) throw Error("Unexpected U1 fixture");
    new Float32Array(orca.HEAPU8.buffer, orca._mesh(), xyz.length).set(xyz);
    const size = orca._slice(xyz.length / 9);
    const result = { log, gcode: read(orca._gcode(), size) };
    if (orca._settings) {
        result.settings = read(orca._settings(), orca._settings_size());
        result.warnings = orca._warnings();
    }
    postMessage(result);
};
