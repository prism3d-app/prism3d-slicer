add_executable(plate module.cpp bridge/cli_config.cpp bridge/model_input.cpp
    bridge/neighbours.cpp bridge/toolpaths.cpp)
set_target_properties(plate PROPERTIES SUFFIX ".mjs")
target_include_directories(plate PRIVATE bridge)
target_link_libraries(plate PRIVATE libslic3r boost_libs)
target_link_options(plate PRIVATE
    --no-entry -sENVIRONMENT=worker -sMODULARIZE=1 -sEXPORT_ES6=1
    -sDYNAMIC_EXECUTION=0 -sALLOW_MEMORY_GROWTH=1 -sINITIAL_MEMORY=256MB
    -sMAXIMUM_MEMORY=2560MB -sSTACK_SIZE=16MB -sASSERTIONS=1
    -sINCOMING_MODULE_JS_API=wasmBinary,locateFile
    -sEXPORTED_RUNTIME_METHODS=HEAPU8,FS,UTF8ToString -sWASM_ASYNC_COMPILATION=0
    "SHELL:--embed-file /work/plate-data@/resources")
