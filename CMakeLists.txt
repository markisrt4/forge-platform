cmake_minimum_required(VERSION 3.22)
project(ForgePlatform VERSION 0.4.2 LANGUAGES CXX)
include(GNUInstallDirs)
include(CMakePackageConfigHelpers)
include(CTest)

add_library(forge_platform_cpu STATIC native/cpu.cpp native/identity.cpp)
add_library(ForgePlatform::CPU ALIAS forge_platform_cpu)
set_target_properties(forge_platform_cpu PROPERTIES
    EXPORT_NAME CPU POSITION_INDEPENDENT_CODE ON CXX_EXTENSIONS OFF
    INTERPROCEDURAL_OPTIMIZATION OFF)
target_compile_features(forge_platform_cpu PUBLIC cxx_std_17)
target_include_directories(forge_platform_cpu PUBLIC
    "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
    "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>")
include(cmake/ForgePlatformProfiles.cmake)
forge_platform_cpu_profile_v1(forge_platform_cpu portable)

install(TARGETS forge_platform_cpu EXPORT ForgePlatformTargets
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR})
install(DIRECTORY include/ DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
install(FILES LICENSE CHANGELOG.md docs/cpu/sdk.md DESTINATION "${CMAKE_INSTALL_DOCDIR}")
set(package_dir "${CMAKE_INSTALL_LIBDIR}/cmake/ForgePlatform")
install(EXPORT ForgePlatformTargets NAMESPACE ForgePlatform:: DESTINATION "${package_dir}")
configure_package_config_file(cmake/ForgePlatformConfig.cmake.in
    "${CMAKE_CURRENT_BINARY_DIR}/ForgePlatformConfig.cmake" INSTALL_DESTINATION "${package_dir}")
write_basic_package_version_file("${CMAKE_CURRENT_BINARY_DIR}/ForgePlatformConfigVersion.cmake"
    VERSION ${PROJECT_VERSION} COMPATIBILITY SameMinorVersion)
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/ForgePlatformConfig.cmake"
    "${CMAKE_CURRENT_BINARY_DIR}/ForgePlatformConfigVersion.cmake"
    cmake/ForgePlatformProfiles.cmake DESTINATION "${package_dir}")

if(BUILD_TESTING AND PROJECT_IS_TOP_LEVEL)
    add_executable(cpu_contract tests/sdk/contract.cpp)
    target_link_libraries(cpu_contract PRIVATE ForgePlatform::CPU)
    add_test(NAME cpu.contract COMMAND cpu_contract)
    add_executable(cpu_identity tests/sdk/identity.cpp)
    target_link_libraries(cpu_identity PRIVATE ForgePlatform::CPU)
    add_test(NAME cpu.identity COMMAND cpu_identity "${CMAKE_CURRENT_SOURCE_DIR}/tests/sdk/identity.txt")
    if(NOT CMAKE_CROSSCOMPILING)
        add_test(NAME cpu.package COMMAND "${CMAKE_COMMAND}"
            "-DBUILD=${CMAKE_BINARY_DIR}" "-DCXX=${CMAKE_CXX_COMPILER}"
            "-DCONFIG=$<CONFIG>" -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/sdk/package.cmake")
    endif()
endif()
