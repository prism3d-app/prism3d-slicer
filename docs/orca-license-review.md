# Orca U1 source and notice review

**Disposition: local experiment only.** This review covers the serial
OrcaSlicer 2.5.5 U1 build, not a general clearance for Orca, manufacturer
forks, modified candidates, native redistribution or downloads. Passing
[source verification and relinking](orca-source-offer.md) does not grant
permission to distribute a package.

## What was reviewed

The [pinned build](../engines/orca/Dockerfile) uses Orca at
`3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a` and Muon build support at
`207d6dd47db10fa61afd51e854b8ffd54043943b`. Both supply AGPLv3 texts.
Retain the upstream attribution, Muon NOTICE and third-party notices,
and the [reviewed modifications](orca-wasm-smoke.md#port-review-and-patch-inventory).
The network plugin is not part of this build. Do not reuse another
distribution's notice inventory as evidence for these exact revisions.

For the worker, compare `ninja -t deps` and `ninja -t commands browser`
in `/work/build` against the [notice pins](../tools/ci/orca_notices.sha256).
The former identifies headers and translation units; the latter identifies
the link inputs. Neither proves every included symbol survived optimization.
The two worker variants share the link command, not all object contents.

| Input | Evidence retained and scope |
| --- | --- |
| libnoise 1.0 | The archive README records removal of `doc`. `src/noise.h` specifies LGPL-2.1-or-later and refers to an absent `COPYING.txt`. Supply the pinned SDK image’s `usr/share/common-licenses/LGPL-2.1` alongside it. `vectortable.h` separately declares public domain. |
| NLopt 2.5.0 | Its `COPYING` describes the combined terms, including LGPL-2.1-or-later for Luksan. Retain the top-level files and the algorithm-specific `COPYING` and `COPYRIGHT` records, not just the MIT portions. |
| libnest2d, ADMesh, MCUT | libnest2d carries LGPLv3 but the included `tools/benchmark.h` states GPL-2.0-or-later. ADMesh `connect.cpp` also states GPL-2.0-or-later. MCUT's open-source option is GPL; its internal CDT has a separate MPL-2.0 notice. No commercial grant is assumed. |
| CGAL, Eigen, libigl | CGAL is licensed per header (including GPLv3 and LGPLv3 options for different parts). Keep its license set. Retain Eigen’s multiple notices, libigl’s MPL header and the MPL-2.0 text. Preserve the original files, including notices in source headers. |
| Other bundled sources | The pins include license-bearing source files or texts for Shiny, AGG, unordered_dense, Clipper2, fast_float, GLU tessellation, imstb_truetype, miniz, NanoSVG, nlohmann/json, QOI and semver. Header inclusion is not a reason to include the desktop UI. See the [dependency inventory](orca-wasm-smoke.md#license-inventory-not-redistribution-clearance) for the remaining archives. |
| Emscripten | SDK version 6.0.10, revision `d6c521a7f05449857c76bd99e396895583cf2083`. The offer includes `runtime/emscripten-6.0.10-source.tar.gz` with `system` (including libc, libc++, compiler-rt and allocator sources), `src`, `tools`, `third_party`, `cmake`, top-level Python scripts, license, authors and version records from the pinned image. It excludes caches, Python bytecode and the tool binaries. |
| U1 presets and metadata | [Profile staging](../engines/orca/profiles.py) selects 12 presets, model metadata and two projected vendor indexes. `resources/info` is embedded too. The vendor JSON and embedded templates do not identify a separate redistribution grant. A matching digest, repository license or successful test is not a vendor rights determination. |

## Release decision

Keep `redistribution_cleared` false for the experiment. Before any proposed
distribution, the release owner must document the rights to the exact
profile data and templates, confirm the notices against the final linked
inputs and modifications, and verify the recipient can obtain the full
corresponding sources and exercise any required replacement/relinking
rights. Review the actual network source-offer mechanism and installation
materials for that release. No delivery mechanism is selected here.

Record the candidate, notice and source manifest digests and the review
decision together. The [update preflight](../tools/ci/candidate_review.py)
also requires independent build, runtime import and qualification evidence.
An unresolved right, missing component or changed digest blocks promotion;
the previous approved package must remain available for rollback.
