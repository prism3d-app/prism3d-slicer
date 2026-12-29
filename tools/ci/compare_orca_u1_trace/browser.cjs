// #20 only. Run offline against fresh direction or candidate exports.
const fs = require("node:fs");
const playwright = require("playwright-core");

if (require("playwright-core/package.json").version !== "1.66.1") {
    throw Error("Use playwright-core 1.66.1 with the pinned Chromium image");
}

function positions(name) {
    const channel = name === "south" || name === "west";
    const stl = fs.readFileSync(`${channel ? "channel" : "native"}/${name}.stl`);
    const triangles = channel ? 28 : 12;
    if (stl.length !== 84 + 50 * triangles || stl.readUInt32LE(80) !== triangles) {
        throw Error("Unexpected U1 fixture");
    }
    return Array.from({ length: 9 * triangles }, (_, i) =>
        stl.readFloatLE(84 + 50 * Math.floor(i / 9) + 12 + 4 * (i % 9)));
}

async function slice(page, name) {
    return page.evaluate(xyz => {
        const worker = new Worker("/slice.mjs", { type: "module" });
        let timer;
        return new Promise((resolve, reject) => {
            timer = setTimeout(() => reject(Error("U1 timeout")), 60000);
            worker.onerror = event => reject(Error(event.message));
            worker.onmessage = ({ data }) => {
                if (typeof data !== "number") resolve(data); // Ignore progress.
            };
            worker.postMessage(xyz);
        }).finally(() => {
            worker.terminate();
            clearTimeout(timer);
        });
    }, positions(name));
}

async function main() {
    const browser = await playwright.chromium.launch();
    try {
        console.error(`Chromium ${browser.version()}`);
        const results = {};
        const variants = ["stock", "instrumented"];
        const fixtures = ["original", "moved"];
        if (process.argv[2] === "--candidate") {
            variants.push("candidate", "repeat");
            fixtures.push("south", "west");
        }
        for (const variant of variants) {
            const directory = variant === "repeat" ? "candidate" : variant;
            const page = await browser.newPage({ offline: true });
            await page.route("https://u1.invalid/", route =>
                route.fulfill({ body: "<!doctype html>", contentType: "text/html" }));
            await page.route("https://u1.invalid/slice.mjs", route =>
                route.fulfill({ path: "/probe/slice.mjs" }));
            for (const file of ["browser.mjs", "browser.wasm"]) {
                await page.route(`https://u1.invalid/${file}`, route =>
                    route.fulfill({ path: `${directory}/${file}` }));
            }
            await page.goto("https://u1.invalid/");
            results[variant] = {};
            for (const name of fixtures) {
                results[variant][name] = await slice(page, name);
            }
            await page.close();
        }
        console.log(JSON.stringify(results));
    } finally {
        await browser.close();
    }
}

main();
