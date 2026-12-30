# Build-only SDK consumer checks. Never run target executables.
cmake_minimum_required(VERSION 3.22)
if(NOT IS_DIRECTORY "${BUILD}" OR NOT EXISTS "${BUILD}/cmake_install.cmake")
    message(FATAL_ERROR "Pass -DBUILD=<configured SDK build tree>")
endif()
string(RANDOM LENGTH 10 id)
set(root "${BUILD}/package-${id}")
if(CONFIG)
    set(config_args --config "${CONFIG}")
endif()
execute_process(COMMAND "${CMAKE_COMMAND}" --install "${BUILD}" ${config_args}
    --prefix "${root}/installed" COMMAND_ERROR_IS_FATAL ANY)
foreach(stage installed relocated)
    if(stage STREQUAL "relocated")
        file(RENAME "${root}/installed" "${root}/relocated")
    endif()
    execute_process(COMMAND "${CMAKE_COMMAND}" -S "${CMAKE_CURRENT_LIST_DIR}/consumer"
        -B "${root}/build-${stage}" "-DCMAKE_CXX_COMPILER=${CXX}"
        "-DCMAKE_PREFIX_PATH=${root}/${stage}" "-DEXPECT_PREFIX=${root}/${stage}" "-DCMAKE_BUILD_TYPE=${CONFIG}"
        -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF -DCMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY=OFF
        COMMAND_ERROR_IS_FATAL ANY)
    execute_process(COMMAND "${CMAKE_COMMAND}" --build "${root}/build-${stage}" ${config_args}
        COMMAND_ERROR_IS_FATAL ANY)
endforeach()
# Simulate an explicit toolchain target even when the compiler is native.
execute_process(COMMAND "${CMAKE_COMMAND}" -S "${CMAKE_CURRENT_LIST_DIR}/consumer"
    -B "${root}/cross" "-DCMAKE_CXX_COMPILER=${CXX}" "-DCMAKE_SYSTEM_NAME=${CMAKE_HOST_SYSTEM_NAME}"
    "-DCMAKE_PREFIX_PATH=${root}/relocated" -DTEST_NATIVE_CROSS=ON
    RESULT_VARIABLE result OUTPUT_QUIET ERROR_VARIABLE error)
if(result EQUAL 0 OR NOT error MATCHES "native-local requires")
    message(FATAL_ERROR "Expected native-local cross rejection, got ${result}: ${error}")
endif()
