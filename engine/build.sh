#!/bin/bash
#
# Builds the sound engine into app/engine-ARCH, with Zig: no other toolchain is needed.
#
# Usage: engine/build.sh [ARCH...]      default: aarch64 (the console) and x86_64 (your PC)
#
set -euo pipefail
ZIGLANG=0.17.1                  # the C++ compiler, for both CPUs
GLIBC=2.28                      # oldest system it has to run on
cd "$(dirname "$0")/.."
ARCHS=("$@")
[ $# -gt 0 ] || ARCHS=(aarch64 x86_64)
ZIG="${ZIG:-build/ziglang/ziglang/zig}"
if [ ! -x "$ZIG" ]; then
  mkdir -p build
  if command -v uv > /dev/null; then uv pip install -q --target build/ziglang "ziglang==$ZIGLANG"
  else python3 -m pip install -q --target build/ziglang "ziglang==$ZIGLANG"; fi
fi
for ARCH in "${ARCHS[@]}"; do
  case "$ARCH" in
    aarch64) CPU=cortex_a35 ;;
    x86_64) CPU=x86_64_v2 ;;
    *) echo "unknown CPU: $ARCH (use aarch64 or x86_64)" >&2; exit 1 ;;
  esac
  "$ZIG" c++ -target "$ARCH-linux-gnu.$GLIBC" -mcpu=$CPU -std=c++17 -O3 -ffast-math -fno-sanitize=undefined -g0 -s \
    -Wall -Wextra -Wno-nan-infinity-disabled -o "app/engine-$ARCH" engine/*.cpp -lpthread -ldl
  ls -l "app/engine-$ARCH"
done
