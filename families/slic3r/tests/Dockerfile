# The frozen ARM64 toolchain used for #19. No upstream or application tree.
FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS native
WORKDIR /src
COPY adapter.hpp bounded_output.hpp conformance.hpp ./
COPY tests/extensions.hpp tests/conformance.cpp tests/module.cpp tests/
RUN --network=none g++ -std=c++17 -O2 -Wall -Wextra -Werror -pedantic tests/conformance.cpp -o check && ./check

FROM native AS compile
ARG PORT
RUN --network=none case "$PORT" in default) flag=;; integer) flag=-DINTEGER_GRID;; broken) flag=-DBAD_GRID;; *) exit 2;; esac && \
    em++ -std=c++17 -O2 -Wall -Wextra -Werror -fwasm-exceptions $flag tests/module.cpp \
    --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 -sALLOW_MEMORY_GROWTH=0 -sABORTING_MALLOC=0 \
    -sMALLOC=emmalloc -sEXPORTED_FUNCTIONS=_mesh,_placement,_measure_bounds,_output -o /fixture.wasm

FROM scratch
COPY --from=compile /fixture.wasm /
