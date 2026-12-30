"""Compare the offline source probe log, including the four-core TBB notice."""

import difflib
import os
import sys
from pathlib import Path

TBB_LIMIT = (
    "TBB Warning: The number of workers is currently limited to 3. "
    "The request for 5 workers is ignored. Further requests for more "
    "workers will be silently ignored until the limit changes.\n\n"
)


def compare(expected: str, observed: str, cpus: int) -> None:
    # The print probe requests six threads. On a four-core host oneTBB can
    # report the shortfall just before the first processor result. Keep the
    # notice in the log; compare the *whole* transcript in either case.
    marker = "original processor warnings:"
    if cpus == 4 and marker in expected and TBB_LIMIT in observed:
        expected = expected.replace(marker, TBB_LIMIT + marker, 1)
    if expected != observed:
        diff = difflib.unified_diff(
            expected.splitlines(True), observed.splitlines(True), "expected", "observed"
        )
        raise ValueError("unexpected source diagnostics:\n" + "".join(diff))


if __name__ == "__main__":
    compare(
        Path(sys.argv[1]).read_bytes().decode(),
        Path(sys.argv[2]).read_bytes().decode(),
        len(os.sched_getaffinity(0)),
    )
