# Static Z3 is built with native WASM exceptions. Its upstream package also
# exports link-driver defaults for standalone Z3 (including legacy JS EH).
# Keep the actual target and library dependencies; the CLI owns its link mode.
include("/wasm-deps/lib/cmake/z3/Z3Config.cmake")
get_target_property(z3_links z3::libz3 INTERFACE_LINK_LIBRARIES)
foreach(option IN ITEMS
    "$<LINK_ONLY:-Os>"
    "-s ALLOW_MEMORY_GROWTH=1"
    "-s ASSERTIONS=0"
    "-s DISABLE_EXCEPTION_CATCHING=0"
    "-s ERROR_ON_UNDEFINED_SYMBOLS=1"
)
    if(NOT option IN_LIST z3_links)
        message(FATAL_ERROR "Review the changed Z3 link interface: missing ${option}")
    endif()
    list(REMOVE_ITEM z3_links "${option}")
endforeach()
set_property(TARGET z3::libz3 PROPERTY INTERFACE_LINK_LIBRARIES "${z3_links}")
unset(z3_links)
