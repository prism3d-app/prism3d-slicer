# Build-only identities. Both CPUs now use the same locked reference
# stages as replay. No executable leaves the build.
FROM stock-plan-native AS stock-identities
RUN --network=none cd /runtime && sha256sum --quiet -c build.sha256 && \
    sha256sum prusa-check build.sha256 toolchain.tsv > /native.sha256 && \
    cd /build && sha256sum config-reference stock-reference >> /native.sha256

FROM scratch AS stock-native-identities
COPY --from=stock-identities /native.sha256 /

FROM stock-plan-wasm AS stock-modules
RUN --network=none sha256sum plan-compiler.wasm config.wasm plan-singleton.wasm plan-stock.wasm > /wasm.sha256

FROM scratch AS stock-wasm-identities
COPY --from=stock-modules /wasm.sha256 /
