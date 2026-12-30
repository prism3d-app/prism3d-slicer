# Slicer CI

## Where the time went

Five successful PR jobs before the split (GitHub Actions step and job
timestamps, seconds; queue time was another 4–20 seconds):

| `CI passed` job ID | `verify-orca.sh` | Whole job |
| --- | ---: | ---: |
| 162894421476 | 831 | 872 |
| 162892967055 | 514 | 552 |
| 162892826198 | 882 | 931 |
| 162890458279 | 829 | 876 |
| 162890320561 | 519 | 616 |

The frozen proof dominated even the shortest job. Sharding unit tests would
leave that build on every PR. These are historical samples, not a controlled
benchmark: not all five jobs included adapter conformance.

## What runs

The [workflow](../.github/workflows/ci.yml) starts SDK/unit/browser checks,
Slic3r conformance, Semgrep and proof selection independently. Attribution
runs on PRs. Only the frozen Orca build waits for selection.

- Every push to `main` gets the full proof. New PR runs supersede older runs
  of the same PR, not other pushes.
- On PRs, [the selector](../tools/ci/orca_gate.py) compares the unique merge
  base of the event's base and head commits to that exact head. Git checks
  the whole range locally, without a changed-file API or workflow path
  filter. Renames count as deletion and addition. Shallow history, invalid
  or unavailable commits, ambiguous ancestry or Git errors select the proof.
- `PROOF_PATHS` covers the `engines/orca` Docker context, checkout attributes,
  verifier, proof input tests, selection and gate code, and workflow definitions.
  Update it and its tests if the build starts reading other paths. SDK-only,
  adapter-only and unrelated engine PRs still run all other checks.
- `CI passed` always checks the complete job results. Only an explicit PR
  skip from a successful selector can excuse the proof. Only pushes skip
  attribution. Missing results, cancellations, failures and other skips fail
  the gate. `semgrep/ci` and `Check PR and commit attribution` remain separate
  required PR checks.

Parallel jobs repeat checkout and Bun setup, and the selector fetches history.
Full runs need two native ARM64 runners to overlap both Docker jobs. Runner
availability, setup and the final gate affect elapsed time. The proof keeps
its shared Docker stages on one runner; no build outputs are uploaded or
cached across runs. Compare hosted runs with and without the proof separately,
using run creation through gate completion for latency and the sum of job
durations for runner time. Don't sum parallel jobs to estimate latency.

## Reproduce

From the repository root, the gate tests need Git and Python 3.11+, not
Docker. Use actionlint to check the Actions syntax and expressions:

```sh
python3 -B -m unittest tools.ci.tests.orca_gate_test
actionlint .github/workflows/ci.yml
```

For the full suite use the [local checks](../README.md#what-works-here),
including the frozen Bun 1.4.4 install. SDK browser tests require Node and
Playwright Chromium; the Python suite also compiles C++17 fixtures. Run
ShellCheck on the three scripts listed in the workflow. Both Docker jobs
need native Linux ARM64 with BuildKit/buildx and access to pinned upstream
inputs. `verify-slic3r.sh` uses the frozen Bun install and its own pinned
Playwright container. `verify-orca.sh` needs `shasum`, not Bun or Chromium;
it checks the offline Node slice and both browser builds, not qualification.
