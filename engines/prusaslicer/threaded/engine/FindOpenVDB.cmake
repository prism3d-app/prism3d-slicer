include("/wasm-deps/lib/cmake/OpenVDB/FindOpenVDB.cmake")
if(OpenVDB_FOUND)
    # The pinned module does not put compression libraries on the static
    # target's link interface. Keep the dependencies of the archive we built.
    if(NOT OPENVDB_USE_STATIC_LIBS OR NOT OpenVDB_USES_BLOSC OR NOT OpenVDB_USES_ZLIB)
        message(FATAL_ERROR "Review the changed OpenVDB compression or linkage configuration")
    endif()
    find_package(Blosc CONFIG REQUIRED)
    find_package(ZLIB REQUIRED)
    target_link_libraries(OpenVDB::openvdb INTERFACE "$<LINK_ONLY:Blosc::blosc>" "$<LINK_ONLY:ZLIB::ZLIB>")
endif()
