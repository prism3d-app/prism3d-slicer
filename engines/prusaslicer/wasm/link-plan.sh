#!/bin/sh
# Keep the link at -O0 even when compiling the C++ units at -O2.
set -eu
output=$1
shift
if [ "$#" = 0 ]; then
    set -- print/*.o ./*.o
fi
em++ @flags -O0 -sASSERTIONS=0 "$@" qhull-8.0.2/build/libqhullcpp.a qhull-8.0.2/build/libqhullstatic_r.a \
    --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 \
    -Wl,--wrap=clock,--wrap=time,--wrap=__wasi_proc_exit,--wrap=__wasi_clock_time_get,--wrap=__wasi_fd_read,--wrap=__syscall_dup3 \
    -Wl,--error-limit=0,--wrap=getenv,--wrap=__wasi_fd_write,--wrap=__wasi_fd_seek,--wrap=__wasi_fd_close \
    -sALLOW_MEMORY_GROWTH=0 -sINITIAL_MEMORY=16777216 -sSTACK_SIZE=1048576 \
    -sABORTING_MALLOC=0 -sMALLOC=emmalloc -sEXPORTED_FUNCTIONS=_input,_output,_exercise \
    -o "$output"
node -e 'require("assert").deepStrictEqual(WebAssembly.Module.imports(new WebAssembly.Module(require("fs").readFileSync(process.argv[1]))), [])' "$output"
