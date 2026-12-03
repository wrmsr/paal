cmake_minimum_required(VERSION 3.20)

project(paal LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(PAAL_DEFAULT_PYTHON_EXECUTABLE "")
if(EXISTS "${CMAKE_SOURCE_DIR}/.venv/bin/python")
    set(PAAL_DEFAULT_PYTHON_EXECUTABLE "${CMAKE_SOURCE_DIR}/.venv/bin/python")
endif()

set(
    PAAL_PYTHON_EXECUTABLE
    "${PAAL_DEFAULT_PYTHON_EXECUTABLE}"
    CACHE FILEPATH
    "Python interpreter used only for CLion/CMake development metadata."
)

if(NOT PAAL_PYTHON_EXECUTABLE)
    find_program(
        PAAL_PYTHON_EXECUTABLE
        NAMES python3.15t python3.15 python3
        REQUIRED
    )
endif()

set(PYTHON_SCRIPT "
import json, sysconfig;
print(json.dumps({
    'include': sysconfig.get_paths()['include'],
    'platinclude': sysconfig.get_paths()['platinclude'],
    'ext_suffix': sysconfig.get_config_var('EXT_SUFFIX') or '.so',
}))
")

execute_process(
    COMMAND "${PAAL_PYTHON_EXECUTABLE}" -c "${PYTHON_SCRIPT}"
    RESULT_VARIABLE PAAL_PYTHON_CONFIG_RESULT
    OUTPUT_VARIABLE PAAL_PYTHON_CONFIG_JSON
    ERROR_VARIABLE PAAL_PYTHON_CONFIG_ERROR
    OUTPUT_STRIP_TRAILING_WHITESPACE
)

if(NOT PAAL_PYTHON_CONFIG_RESULT EQUAL 0)
    message(FATAL_ERROR "Failed to query ${PAAL_PYTHON_EXECUTABLE}: ${PAAL_PYTHON_CONFIG_ERROR}")
endif()

string(JSON PAAL_PYTHON_INCLUDE GET "${PAAL_PYTHON_CONFIG_JSON}" include)
string(JSON PAAL_PYTHON_PLATINCLUDE GET "${PAAL_PYTHON_CONFIG_JSON}" platinclude)
string(JSON PAAL_PYTHON_EXT_SUFFIX GET "${PAAL_PYTHON_CONFIG_JSON}" ext_suffix)

message(STATUS "paal Python executable: ${PAAL_PYTHON_EXECUTABLE}")
message(STATUS "paal Python include: ${PAAL_PYTHON_INCLUDE}")
message(STATUS "paal Python platinclude: ${PAAL_PYTHON_PLATINCLUDE}")
message(STATUS "paal extension suffix: ${PAAL_PYTHON_EXT_SUFFIX}")

file(GLOB_RECURSE PAAL_RT_SOURCES CONFIGURE_DEPENDS
    "${CMAKE_CURRENT_SOURCE_DIR}/paal/_rt/*.cc"
    "${CMAKE_CURRENT_SOURCE_DIR}/paal/_rt/*.hh"
)

add_library(
    paal_rt
    MODULE
        ${PAAL_RT_SOURCES}
)

target_include_directories(
    paal_rt
    PRIVATE
        "${CMAKE_CURRENT_SOURCE_DIR}/paal/_rt"
        "${PAAL_PYTHON_INCLUDE}"
        "${PAAL_PYTHON_PLATINCLUDE}"
)

target_compile_options(
    paal_rt
    PRIVATE
        -Wall
        -Wextra
        -Werror
        -Wno-unused-parameter
)

if(APPLE)
    target_link_options(
        paal_rt
        PRIVATE
            -bundle
            -undefined
            dynamic_lookup
    )
endif()

set_target_properties(
    paal_rt
    PROPERTIES
        PREFIX ""
        OUTPUT_NAME "_rt"
        SUFFIX "${PAAL_PYTHON_EXT_SUFFIX}"
        LIBRARY_OUTPUT_DIRECTORY "${CMAKE_SOURCE_DIR}/paal"
        CXX_VISIBILITY_PRESET hidden
        VISIBILITY_INLINES_HIDDEN ON
)
