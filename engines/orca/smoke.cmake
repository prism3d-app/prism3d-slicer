# No embind API, JS supplied by the port, worker host, or generic job interface.
add_executable(u1
    smoke.cpp
    bridge/cli_config.cpp
    bridge/model_input.cpp
    bridge/neighbours.cpp
    bridge/slice_job.cpp
    bridge/toolpaths.cpp)
target_include_directories(u1 PRIVATE bridge)
target_link_libraries(u1 PRIVATE libslic3r boost_libs)
target_link_options(u1 PRIVATE
    -sENVIRONMENT=node -sDYNAMIC_EXECUTION=0 -sALLOW_MEMORY_GROWTH=1
    -sINITIAL_MEMORY=256MB -sMAXIMUM_MEMORY=512MB -sSTACK_SIZE=16MB
    -sASSERTIONS=1
    "SHELL:--embed-file /work/resources@/resources")
