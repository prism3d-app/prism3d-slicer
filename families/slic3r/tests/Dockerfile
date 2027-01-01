# Emscripten 6.0.10 multi-platform index, including the original #19 ARM64 image.
FROM emscripten/emsdk@sha256:e077d54e2b8970575ebc4f185ac1de0b95c05f2b266134d4ba27449af7aebf65 AS native
ARG BUILDPLATFORM
ARG TARGETPLATFORM
ARG TARGETARCH
RUN --network=none test "$BUILDPLATFORM" = "$TARGETPLATFORM" && test "$(dpkg --print-architecture)" = "$TARGETARCH"
WORKDIR /src
COPY adapter.hpp bounded_output.hpp conformance.hpp ./
COPY tests/extensions.hpp tests/conformance.cpp tests/module.cpp tests/
RUN --network=none g++ -std=c++17 -O2 -Wall -Wextra -Werror -pedantic tests/conformance.cpp -o check && ./check

FROM native AS compile
ARG PORT
# Recompile the default binding with different flags, not a sibling's binary.
RUN --network=none case "$PORT" in \
        default) set -- -O2;; rebuilt) set -- -O1;; \
        integer) set -- -O2 -DINTEGER_GRID;; broken) set -- -O2 -DBAD_GRID;; *) exit 2;; \
    esac && \
    em++ -std=c++17 "$@" -Wall -Wextra -Werror -fwasm-exceptions tests/module.cpp \
    --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 -sALLOW_MEMORY_GROWTH=0 -sABORTING_MALLOC=0 \
    -sMALLOC=emmalloc -sEXPORTED_FUNCTIONS=_mesh,_placement,_measure_bounds,_output -o /fixture.wasm

FROM scratch
COPY --from=compile /fixture.wasm /
