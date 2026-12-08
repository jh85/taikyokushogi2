cmake_minimum_required(VERSION 3.16)
project(taikyoku_engine LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(Threads REQUIRED)

if(MSVC)
  add_compile_options(/W4)
else()
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# The piece tables (src/piece_data.inc) are generated from ../taikyoku_pieces.json by
# scripts/gen_tables.py and kept in the source tree. `cmake --build build --target tables`
# regenerates them; the test `tables_up_to_date` fails if they are stale.
find_package(Python3 COMPONENTS Interpreter)
if(Python3_FOUND)
  add_custom_target(tables
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/scripts/gen_tables.py
    COMMENT "Generating src/piece_data.inc from taikyoku_pieces.json")
endif()

add_library(taikyoku STATIC
  src/tables.cpp
  src/position.cpp
  src/movegen.cpp
  src/attacks.cpp
  src/game.cpp
  src/mate.cpp
  src/blocks.cpp
  src/player.cpp
  src/selfplay.cpp
  src/tablebase.cpp
  src/tbtool.cpp)
target_include_directories(taikyoku PUBLIC src)
target_link_libraries(taikyoku PUBLIC Threads::Threads)

add_executable(taikyoku-engine src/main.cpp)
target_link_libraries(taikyoku-engine PRIVATE taikyoku)

add_executable(taikyoku-tests tests/test_engine.cpp)
target_link_libraries(taikyoku-tests PRIVATE taikyoku)

enable_testing()
set(GOLDEN ${CMAKE_CURRENT_SOURCE_DIR}/../golden)
add_test(NAME unit COMMAND taikyoku-tests)
add_test(NAME golden_special COMMAND taikyoku-engine verify ${GOLDEN}/special.txt)
add_test(NAME golden_games COMMAND taikyoku-engine verify ${GOLDEN}/games.txt)
add_test(NAME golden_sfen COMMAND taikyoku-engine verify ${GOLDEN}/sfen.txt)
add_test(NAME golden_perft COMMAND taikyoku-engine verify ${GOLDEN}/perft.txt 3)
add_test(NAME golden_positions
  COMMAND sh -c "gzip -dc ${GOLDEN}/positions-*.txt.gz | $<TARGET_FILE:taikyoku-engine> verify -")
# The bare-royal endgame table: solve it, check every entry against its moves, and play the decided
# positions and a sample of the draws out with the game rules. About half a minute on many cores.
add_test(NAME bare_royal_table
  COMMAND sh -c "$<TARGET_FILE:taikyoku-engine> tb generate bare_royals.tkbr && $<TARGET_FILE:taikyoku-engine> tb verify bare_royals.tkbr && $<TARGET_FILE:taikyoku-engine> tb playout bare_royals.tkbr --draws 900")
if(Python3_FOUND)
  add_test(NAME tables_up_to_date
    COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/scripts/gen_tables.py --check)
endif()
