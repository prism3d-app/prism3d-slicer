# Working in Prism3D Slicer

- Verify the checkout, start from `origin/main` and use a PR. Read the
  [README and checks](README.md), [local decisions](docs/adr/README.md)
  and [engine architecture](docs/engine-architecture.md).
- Check the [initiative](https://github.com/prism3d-app/prism3d-architecture/issues/1)
  and the owning issue before starting. Respect pauses. Keep the stock U1
  experiment reproducible; never use it as a production API or qualification.
- [Keep upstream kernels intact](docs/adr/0004-upstream-kernels.md). No local
  slicing, arithmetic, storage, instrumentation or performance changes, even
  to match a reference. Only necessary, reviewed WASM compatibility exceptions.
  Audit generated copies, flags, dependencies and inherited helpers too.
  Fix engine behavior upstream; report blockers here. Never promote old locks.
- Compare [Today and Target](https://github.com/prism3d-app/prism3d-architecture)
  and follow [ecosystem review](https://github.com/prism3d-app/prism3d-architecture/blob/main/CONTRIBUTING.md)
  before changing shared plate, package or runtime contracts. Link decisions,
  affected consumers and evidence. Keep the SDK independent of the app.
- Test with redistributable fixtures, not live printers. A passing comparison
  does not authorize publishing a package or enabling it for users.
- Before pushing, fetch `origin/main` and run
  `repowise health check origin/main...HEAD --fail-on introduced --fail-at medium`
  with Repowise 0.66.0 on the exact candidate commit. Fix blocking findings
  and record the version and result. Do not push if the check cannot run.
