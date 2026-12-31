"""Only an independently reviewed upstream worker can enter the SDK replay."""

from . import upstream

FILES = ("catalog.json", "plate.mjs", "plate.wasm", "test.worker.js")
LOCK = upstream.HERE / "upstream.sha256"
# The historical segmented, compact/extent and section-cache kernels may
# never be relabeled as a new upstream worker.
RETIRED = {
    "274f08674cb974ef9ee450cbf198d24c2c6786121034212327a871a82e6af8f0",
    "57a5ad35e7791786a6b13faa5da68015d6725d26529738162aa3972dac7ef737",
    "3c0a75e09591f0c9bac73be102bb4f84f0fd922b7790d728362e2ae1d9dcb136",
}


def reviewed():
    if not LOCK.is_file():
        raise ValueError("missing reviewed upstream worker lock; build only")
    pins = upstream.identities(LOCK.read_text(), FILES)
    if pins["catalog.json"] != upstream.CATALOG:
        raise ValueError("unexpected catalog")
    if pins["plate.wasm"] in RETIRED:
        raise ValueError("retired modified kernel")
    return pins


if __name__ == "__main__":
    for name, digest in reviewed().items():
        print(f"{digest}  {name}")
