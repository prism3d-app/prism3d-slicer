add_executable(reference reference.cpp bridge/cli_config.cpp bridge/model_input.cpp)
target_include_directories(reference PRIVATE bridge)
target_link_libraries(reference PRIVATE libslic3r boost_libs)
