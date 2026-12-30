# Appended only for the native architecture build matrix. The ARM64 branch
# retains both prerequisite checks. AMD64 has no reviewed native pins yet:
# a separate proposal branch has no path into a replay image.
FROM stock-plan-native AS stock-identity-arm64

FROM adapter AS stock-identity-amd64
COPY build-reference.sh /port/
COPY config/ /port/config/
COPY stock/fixture.hpp stock/reference.cpp /port/stock/
RUN --network=none test "$MULTIARCH" = x86_64-linux-gnu && \
    sh /port/build-reference.sh config-reference config/observer.cpp && \
    sh /port/build-reference.sh stock-reference stock/reference.cpp && \
    ! cmp -s /build/stock-reference /build/config-reference

FROM stock-identity-${TARGETARCH} AS stock-identities
RUN --network=none cd /runtime && sha256sum --quiet -c build.sha256 && \
    sha256sum prusa-check build.sha256 toolchain.tsv > /native.sha256 && \
    cd /build && sha256sum config-reference stock-reference >> /native.sha256

FROM scratch AS stock-native-identities
COPY --from=stock-identities /native.sha256 /

FROM stock-plan-wasm AS stock-modules
RUN --network=none sha256sum plan-compiler.wasm config.wasm plan-singleton.wasm plan-stock.wasm > /wasm.sha256

FROM scratch AS stock-wasm-identities
COPY --from=stock-modules /wasm.sha256 /
