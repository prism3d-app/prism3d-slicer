// #20 only. Run offline against the fresh `direction` export, not arbitrary files.
const { readFileSync } = require("node:fs");
const { chromium } = require("playwright-core");

if (require("playwright-core/package.json").version !== "1.66.1") {
    throw Error("Use playwright-core 1.66.1 with the pinned Chromium image");
}

function positions(name) {
    const stl = readFileSync(`native/${name}.stl`);
    if (stl.length !== 684 || stl.readUInt32LE(80) !== 12) throw Error("Expected U1 box");
    return Array.from({ length: 108 }, (_, i) =>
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
    const browser = await chromium.launch();
    try {
        console.error(`Chromium ${browser.version()}`);
        const results = {};
        for (const variant of ["stock", "instrumented"]) {
            const page = await browser.newPage({ offline: true });
            await page.route("https://u1.invalid/", route =>
                route.fulfill({ body: "<!doctype html>", contentType: "text/html" }));
            await page.route("https://u1.invalid/slice.mjs", route =>
                route.fulfill({ path: "/probe/slice.mjs" }));
            for (const file of ["browser.mjs", "browser.wasm"]) {
                await page.route(`https://u1.invalid/${file}`, route =>
                    route.fulfill({ path: `${variant}/${file}` }));
            }
            await page.goto("https://u1.invalid/");
            results[variant] = {};
            for (const name of ["original", "moved"]) {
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
