cmake_minimum_required(VERSION 3.20)

project(paal LANGUAGES CXX)

function(paal_json_get_list out_var json_text key)
    string(JSON arr_len LENGTH "${json_text}" "${key}")
    set(items "")
    if(arr_len GREATER 0)
        math(EXPR last_idx "${arr_len} - 1")
        foreach(idx RANGE 0 ${last_idx})
            string(JSON item GET "${json_text}" "${key}" ${idx})
            list(APPEND items "${item}")
        endforeach()
    endif()
    set(${out_var} "${items}" PARENT_SCOPE)
endfunction()

function(paal_resolve_paths out_var base_dir)
    set(resolved "")
    foreach(path IN LISTS ARGN)
        if(IS_ABSOLUTE "${path}")
            list(APPEND resolved "${path}")
        else()
            list(APPEND resolved "${base_dir}/${path}")
        endif()
    endforeach()
    set(${out_var} "${resolved}" PARENT_SCOPE)
endfunction()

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

set(PAAL_SETUP_PY "${CMAKE_CURRENT_SOURCE_DIR}/setup.py")
if(NOT EXISTS "${PAAL_SETUP_PY}")
    message(FATAL_ERROR "setup.py not found at ${PAAL_SETUP_PY}")
endif()

execute_process(
    COMMAND "${CMAKE_COMMAND}" -E env PAAL_BUILD_DUMP_CONFIG=1 "${PAAL_PYTHON_EXECUTABLE}" "${PAAL_SETUP_PY}"
    WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
    RESULT_VARIABLE PAAL_BUILD_CONFIG_RESULT
    OUTPUT_VARIABLE PAAL_BUILD_CONFIG_JSON
    ERROR_VARIABLE PAAL_BUILD_CONFIG_ERROR
    OUTPUT_STRIP_TRAILING_WHITESPACE
)

if(NOT PAAL_BUILD_CONFIG_RESULT EQUAL 0)
    message(FATAL_ERROR "Failed to dump build config from ${PAAL_SETUP_PY}: ${PAAL_BUILD_CONFIG_ERROR}")
endif()

string(JSON PAAL_BUILD_EXT_NAME GET "${PAAL_BUILD_CONFIG_JSON}" EXT_NAME)
string(JSON PAAL_BUILD_EXT_DIR GET "${PAAL_BUILD_CONFIG_JSON}" EXT_DIR)
paal_json_get_list(PAAL_BUILD_EXT_FILES "${PAAL_BUILD_CONFIG_JSON}" EXT_FILES)
paal_json_get_list(PAAL_BUILD_SOURCES "${PAAL_BUILD_CONFIG_JSON}" SOURCES)
paal_json_get_list(PAAL_BUILD_INCLUDE_DIRS "${PAAL_BUILD_CONFIG_JSON}" INCLUDE_DIRS)
paal_json_get_list(PAAL_BUILD_DEPENDS "${PAAL_BUILD_CONFIG_JSON}" DEPENDS)
paal_json_get_list(PAAL_BUILD_COMPILE_ARGS "${PAAL_BUILD_CONFIG_JSON}" COMPILE_ARGS)
paal_json_get_list(PAAL_BUILD_LINK_ARGS "${PAAL_BUILD_CONFIG_JSON}" LINK_ARGS)

# Reconfigure when setup.py (or other non-source depends) change or files are added/removed in EXT_DIR.
set(_PAAL_CONFIGURE_DEPENDS ${PAAL_BUILD_DEPENDS})
if(_PAAL_CONFIGURE_DEPENDS AND PAAL_BUILD_EXT_FILES)
    list(REMOVE_ITEM _PAAL_CONFIGURE_DEPENDS ${PAAL_BUILD_EXT_FILES})
endif()
paal_resolve_paths(_PAAL_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}" ${_PAAL_CONFIGURE_DEPENDS})
list(APPEND _PAAL_CONFIGURE_DEPENDS "${PAAL_SETUP_PY}")
list(REMOVE_DUPLICATES _PAAL_CONFIGURE_DEPENDS)
set_property(
    DIRECTORY
    APPEND
    PROPERTY CMAKE_CONFIGURE_DEPENDS ${_PAAL_CONFIGURE_DEPENDS}
)

paal_resolve_paths(_PAAL_EXT_DIR_ABS "${CMAKE_CURRENT_SOURCE_DIR}" "${PAAL_BUILD_EXT_DIR}")
file(GLOB_RECURSE _PAAL_EXT_DIR_WATCH CONFIGURE_DEPENDS "${_PAAL_EXT_DIR_ABS}/*")

message(STATUS "paal Python executable: ${PAAL_PYTHON_EXECUTABLE}")
message(STATUS "paal Python include: ${PAAL_PYTHON_INCLUDE}")
message(STATUS "paal Python platinclude: ${PAAL_PYTHON_PLATINCLUDE}")
message(STATUS "paal extension suffix: ${PAAL_PYTHON_EXT_SUFFIX}")
message(STATUS "paal extension name: ${PAAL_BUILD_EXT_NAME}")
message(STATUS "paal compile args: ${PAAL_BUILD_COMPILE_ARGS}")
message(STATUS "paal link args: ${PAAL_BUILD_LINK_ARGS}")

paal_resolve_paths(PAAL_RT_SOURCES "${CMAKE_CURRENT_SOURCE_DIR}" ${PAAL_BUILD_SOURCES})

set(_PAAL_EXTRA_FILES ${PAAL_BUILD_EXT_FILES})
if(_PAAL_EXTRA_FILES AND PAAL_BUILD_SOURCES)
    list(REMOVE_ITEM _PAAL_EXTRA_FILES ${PAAL_BUILD_SOURCES})
endif()
paal_resolve_paths(PAAL_RT_EXTRA_FILES "${CMAKE_CURRENT_SOURCE_DIR}" ${_PAAL_EXTRA_FILES})
if(PAAL_RT_EXTRA_FILES)
    set_source_files_properties(${PAAL_RT_EXTRA_FILES} PROPERTIES HEADER_FILE_ONLY TRUE)
endif()

add_library(
    paal_rt
    MODULE
        ${PAAL_RT_SOURCES}
        ${PAAL_RT_EXTRA_FILES}
)

paal_resolve_paths(PAAL_RT_INCLUDE_DIRS "${CMAKE_CURRENT_SOURCE_DIR}" ${PAAL_BUILD_INCLUDE_DIRS})

target_include_directories(
    paal_rt
    PRIVATE
        ${PAAL_RT_INCLUDE_DIRS}
        "${PAAL_PYTHON_INCLUDE}"
        "${PAAL_PYTHON_PLATINCLUDE}"
)

if(PAAL_BUILD_COMPILE_ARGS)
    target_compile_options(
        paal_rt
        PRIVATE
            ${PAAL_BUILD_COMPILE_ARGS}
    )
endif()

if(PAAL_BUILD_LINK_ARGS)
    target_link_options(
        paal_rt
        PRIVATE
            ${PAAL_BUILD_LINK_ARGS}
    )
endif()

if(APPLE)
    target_link_options(
        paal_rt
        PRIVATE
            -bundle
            -undefined
            dynamic_lookup
    )
endif()

string(REPLACE "." ";" _PAAL_EXT_NAME_PARTS "${PAAL_BUILD_EXT_NAME}")
list(POP_BACK _PAAL_EXT_NAME_PARTS PAAL_EXT_OUTPUT_NAME)
if(_PAAL_EXT_NAME_PARTS)
    list(JOIN _PAAL_EXT_NAME_PARTS "/" _PAAL_EXT_OUTPUT_SUBDIR)
    set(PAAL_EXT_OUTPUT_DIR "${CMAKE_CURRENT_SOURCE_DIR}/${_PAAL_EXT_OUTPUT_SUBDIR}")
else()
    set(PAAL_EXT_OUTPUT_DIR "${CMAKE_CURRENT_SOURCE_DIR}")
endif()

set_target_properties(
    paal_rt
    PROPERTIES
        PREFIX ""
        OUTPUT_NAME "${PAAL_EXT_OUTPUT_NAME}"
        SUFFIX "${PAAL_PYTHON_EXT_SUFFIX}"
        LIBRARY_OUTPUT_DIRECTORY "${PAAL_EXT_OUTPUT_DIR}"
)
