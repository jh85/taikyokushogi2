# Measurement program for the AlphaZero design review. It links the engine library and changes
# nothing in it.
#   cmake -S az/measure -B az/measure/build -DCMAKE_BUILD_TYPE=Release && cmake --build az/measure/build -j
cmake_minimum_required(VERSION 3.16)
project(taikyoku_az_measure LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

add_subdirectory(../../engine engine EXCLUDE_FROM_ALL)

add_executable(az-measure measure.cpp)
target_link_libraries(az-measure PRIVATE taikyoku)
if(NOT MSVC)
  target_compile_options(az-measure PRIVATE -Wall -Wextra -Wpedantic)
endif()
