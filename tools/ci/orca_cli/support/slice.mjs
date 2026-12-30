import create from "./browser.mjs";

const log = [];
console.error = line => log.push(line);
const orca = await create();

function read(start, size) {
    if (!size || size > 524288 || !start || start + size > orca.HEAPU8.length) {
        throw Error("Invalid ledge output");
    }
    return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true })
        .decode(orca.HEAPU8.subarray(start, start + size));
}

self.onmessage = ({ data: { xyz, mode } }) => {
    if (xyz.length !== 180) throw Error("Unexpected ledge mesh");
    new Float32Array(orca.HEAPU8.buffer, orca._mesh(), xyz.length).set(xyz);
    const size = orca._slice(xyz.length / 9, mode);
    postMessage({
        log,
        settings: read(orca._settings(), orca._settings_size()),
        gcode: read(orca._gcode(), size),
        warnings: orca._warnings(),
        messages: JSON.parse(read(orca._messages(), orca._messages_size())),
    });
};
