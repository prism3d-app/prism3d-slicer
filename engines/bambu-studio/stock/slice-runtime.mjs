const root = "/tmp/bambu-h3c";
const maxBytes = 2 * 1024 * 1024;

function takeFile(fs, name) {
  const path = `${root}/${name}`;
  const { mode, size } = fs.stat(path);
  if (!fs.isFile(mode) || size < 1 || size > maxBytes)
    throw Error(`Missing or oversized slice capture: ${name}`);
  const bytes = fs.readFile(path);
  fs.unlink(path);
  return bytes;
}

export function runSlice(create, sdkMesh) {
  const logs = [];
  const log = line => {
    if (logs.length < 100) logs.push(line.slice(0, 400));
  };
  return new Promise((resolve, reject) => {
    let module;
    function onExit(code) {
      try {
        if (code !== 0) throw Error(`Bambu fixture exited ${code}:\n${logs.join("\n")}`);
        const gcode = takeFile(module.FS, "box.gcode");
        const archive = takeFile(module.FS, "box.3mf");
        resolve({ gcode, archive, logs });
      } catch (error) {
        reject(error);
      }
    }
    create({ noInitialRun: true, print: log, printErr: log, onExit, onAbort: reject }).then(instance => {
      module = instance;
      if (sdkMesh) module.FS.writeFile("/sdk-box.mesh", sdkMesh);
      module.callMain(sdkMesh ? ["--sdk-box"] : []);
    }).catch(reject);
  });
}
