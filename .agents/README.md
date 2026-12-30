# Checkout setup

`setup` runs before Delta Cloud Runner tasks. It runs [`cloud-tools.sh`](cloud-tools.sh), which does nothing
anywhere else. On a Cloud Runner it installs Docker, Bun, ShellCheck and the system libraries Playwright's Chromium
needs. The engine proofs require ARM64 Docker, so they do not run on these x86-64 runners.

Downloads are pinned by SHA-256 and Debian packages by snapshot. Keep versions in step with CI. A failed install
only warns, so the thread still starts; rerun `.agents/setup` to retry.
