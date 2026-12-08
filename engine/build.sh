#!/bin/sh
# Builds the engine and the tests without CMake (for machines that do not have it).
# Same sources and flags as CMakeLists.txt. Usage: ./build.sh [OUTPUT_DIR]   (default: build)
set -eu
cd "$(dirname "$0")"
CXX=${CXX:-c++}
FLAGS="-std=c++20 -O3 -DNDEBUG -Wall -Wextra -Wpedantic -pthread -Isrc"
OUT=${1:-build}
mkdir -p "$OUT"
LIB="src/tables.cpp src/position.cpp src/movegen.cpp src/attacks.cpp src/game.cpp src/mate.cpp src/blocks.cpp src/player.cpp src/selfplay.cpp src/tablebase.cpp src/tbtool.cpp"
$CXX $FLAGS $LIB src/main.cpp -o "$OUT/taikyoku-engine"
$CXX $FLAGS $LIB tests/test_engine.cpp -o "$OUT/taikyoku-tests"
echo "built $OUT/taikyoku-engine and $OUT/taikyoku-tests"
