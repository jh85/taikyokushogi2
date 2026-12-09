# The AlphaZero agent's C++ side (docs/az_design_v0.3.md). It links the engine library.
#   cmake -S az -B az/build -DCMAKE_BUILD_TYPE=Release && cmake --build az/build -j && ctest --test-dir az/build -R az_
# (ctest without -R also lists the engine's own tests, which are built and run from engine/build.)
cmake_minimum_required(VERSION 3.16)
project(taikyoku_az LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

add_subdirectory(../engine engine EXCLUDE_FROM_ALL)

if(NOT MSVC)
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

add_library(tkaz STATIC
  src/values.cpp
  src/players.cpp
  src/encode.cpp
  src/samples.cpp
  src/search.cpp
  src/records.cpp
  src/audit.cpp
  src/worker.cpp
  src/netclient.cpp)
target_include_directories(tkaz PUBLIC src)
target_link_libraries(tkaz PUBLIC taikyoku)

# The encoder for Python (ctypes): az/python/tkaz/lib.py loads az/build/libtkaz_c.so.
add_library(tkaz_c SHARED src/capi.cpp)
target_link_libraries(tkaz_c PRIVATE tkaz)

add_executable(tk-az src/main.cpp)
target_link_libraries(tk-az PRIVATE tkaz)

add_executable(tkaz-tests tests/test_az.cpp)
target_link_libraries(tkaz-tests PRIVATE tkaz)

add_executable(tkaz-search-tests tests/test_search.cpp)
target_link_libraries(tkaz-search-tests PRIVATE tkaz)

add_executable(tkaz-worker-tests tests/test_worker.cpp)
target_link_libraries(tkaz-worker-tests PRIVATE tkaz)

enable_testing()
add_test(NAME az_unit COMMAND tkaz-tests WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/..)
add_test(NAME az_search COMMAND tkaz-search-tests WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/..)
add_test(NAME az_worker COMMAND tkaz-worker-tests WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/..)
