
# The bridge is a consumer of the kernel, not a fork of it. Both builds use
# the same pinned configuration helper and embedded vendor profile subset.
FROM configured AS plate-inputs
COPY u1.patch .
COPY --from=init project.hpp engine/bridge/
COPY --from=init initialize.patch .
COPY --from=adapter catalog.py targets.json ./
RUN --network=none python3 -B inputs.py u1.patch && \
    python3 -B -c 'from inputs import *; apply_exact(Path.cwd(), Path("initialize.patch").read_bytes())' && \
    python3 -B catalog.py orca/resources/profiles plate-data && \
    echo 'd04138d38e554d050c06930bb4b000fb68e9c0d7565fc11d7a1426b6eb3e2e9c  plate-data/catalog.json' | sha256sum -c -
