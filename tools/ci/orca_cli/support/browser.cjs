// Distinguish actual warning events received by the page from final metadata.
const fs = require("node:fs");
const playwright = require("playwright-core");

if (require("playwright-core/package.json").version !== "1.66.1") {
    throw Error("Use playwright-core 1.66.1");
}

async function slice(page, xyz, mode) {
    return page.evaluate(input => {
        const worker = new Worker("/slice.mjs", { type: "module" });
        const delivered = [];
        let timer;
        return new Promise((resolve, reject) => {
            timer = setTimeout(() => reject(Error("Ledge timeout")), 60000);
            worker.onerror = event => reject(Error(event.message));
            worker.onmessage = ({ data }) => {
                if (typeof data === "number") return;
                if ("warning" in data) delivered.push(data.warning);
                else resolve({ ...data, delivered });
            };
            worker.postMessage(input);
        }).finally(() => {
            clearTimeout(timer);
            worker.terminate();
        });
    }, { xyz, mode });
}

async function main() {
    const mesh = fs.readFileSync("mesh/ledge.stl");
    const xyz = Array.from({ length: 180 }, (_, i) =>
        mesh.readFloatLE(84 + 50 * Math.floor(i / 9) + 12 + 4 * (i % 9)));
    const browser = await playwright.chromium.launch();
    try {
        const results = { chromium: browser.version() };
        const page = await browser.newPage({ offline: true });
        await page.route("https://u1.invalid/", route =>
            route.fulfill({ body: "<!doctype html>", contentType: "text/html" }));
        await page.route("https://u1.invalid/slice.mjs", route =>
            route.fulfill({ path: "/probe/slice.mjs" }));
        for (const file of ["browser.mjs", "browser.wasm"]) {
            await page.route(`https://u1.invalid/${file}`, route =>
                route.fulfill({ path: `support/${file}` }));
        }
        await page.goto("https://u1.invalid/");
        const cases = ["unsupported", "tree", "supported", "dual"];
        for (const [mode, name] of cases.entries()) {
            results[name] = [await slice(page, xyz, mode), await slice(page, xyz, mode)];
        }
        console.log(JSON.stringify(results));
    } finally {
        await browser.close();
    }
}

main();
