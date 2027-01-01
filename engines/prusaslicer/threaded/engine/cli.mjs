// The checked-in harness hosts the exact build assets on a private origin.
export async function invoke({ args, inputs, output, maxBytes }) {
  if (!crossOriginIsolated || typeof SharedArrayBuffer === "undefined")
    throw Error("Expected isolated Chromium with pthreads");
  const { default: create } = await import(new URL("/prusa-slicer.mjs", location.origin).href);
  const logs = [];
  const append = line => {
    if (logs.length < 64) logs.push(line.slice(0, 300));
  };
  return new Promise((resolve, reject) => {
    let module;
    function finish(code) {
      try {
        if (code !== 0) throw Error(`Prusa CLI exited ${code}:\n${logs.join("\n")}`);
        const fs = module.FS;
        const { mode, size } = fs.stat(output);
        if (!fs.isFile(mode) || size < 1 || size > maxBytes)
          throw Error(`Missing or oversized ${output}`);
        resolve({ bytes: fs.readFile(output), logs });
      } catch (error) { reject(error); }
    }
    create({
      noInitialRun: true, print: append, printErr: append, onExit: finish, onAbort: reject,
    }).then(instance => {
      module = instance;
      const fs = module.FS;
      fs.mkdirTree("/data/vendor");
      fs.mkdirTree("/bin");
      // Boost.DLL uses this Linux path. It only resolves inside MEMFS.
      fs.writeFile("/bin/prusa-slicer", "");
      fs.symlink("/bin/prusa-slicer", "/proc/self/exe");
      for (const [path, bytes] of Object.entries(inputs)) fs.writeFile(path, bytes);
      module.callMain(args);
    }).catch(reject);
  });
}
