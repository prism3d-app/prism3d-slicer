# Reuse the stock U1 fixture's bridge selection and link flags, not its Node main.
get_target_property(sources u1 SOURCES)
list(REMOVE_ITEM sources smoke.cpp)
get_target_property(options u1 LINK_OPTIONS)
list(REMOVE_ITEM options -sENVIRONMENT=node)
add_executable(browser browser.cpp ${sources})
set_target_properties(browser PROPERTIES SUFFIX ".mjs")
target_include_directories(browser PRIVATE bridge)
target_link_libraries(browser PRIVATE libslic3r boost_libs)
target_link_options(browser PRIVATE ${options}
    --no-entry -sENVIRONMENT=worker -sMODULARIZE=1 -sEXPORT_ES6=1
    -sINCOMING_MODULE_JS_API=wasmBinary,locateFile -sEXPORTED_RUNTIME_METHODS=HEAPU8
    -sWASM_ASYNC_COMPILATION=0)
