# Checkout setup

`setup` runs before Delta Cloud Runner tasks. It runs [`cloud-tools.sh`](cloud-tools.sh), which does nothing
anywhere else. On a Cloud Runner it installs Docker, Bun, ShellCheck, the Repowise CLI and the system libraries Playwright's Chromium
needs. The engine proofs require ARM64 Docker, so they do not run on these x86-64 runners.

Downloads are pinned by SHA-256 and Debian packages by snapshot. Keep versions in step with CI. A failed install
only warns, so the thread still starts; rerun `.agents/setup` to retry.

Repowise runs locally without an API key. The [wheel lock](repowise-requirements.txt)
targets Debian 12 x86-64 and system Python 3.11. To update it, copy the reviewed
[Prism3D lock](https://github.com/prism3d-app/prism3d/blob/c390c28f0881b6845f00952f519f8d7cda03ce6d/.agents/repowise-requirements.txt)
from the new revision and update this link and the version in `AGENTS.md`.
Setup uses the checked-in copy, not a sibling checkout or a live branch.
