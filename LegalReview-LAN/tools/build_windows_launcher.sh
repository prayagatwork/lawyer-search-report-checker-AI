#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
mkdir -p .test-output
x86_64-w64-mingw32-windres windows/bootstrap.rc -o .test-output/bootstrap-res.o
x86_64-w64-mingw32-gcc -std=c11 -Wall -Wextra -Werror -O2 -s -municode -static \
  -Wl,--nxcompat,--dynamicbase -o Setup_LegalReview.exe \
  windows/bootstrap.c .test-output/bootstrap-res.o
