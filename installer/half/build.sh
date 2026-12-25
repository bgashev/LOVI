#!/bin/sh
# Окно установщика → half.dll. Нужен mingw-w64: apt install g++-mingw-w64-i686-posix
cd "$(dirname "$0")" || exit 1
i686-w64-mingw32-windres half.rc -O coff -o half.res.o &&
i686-w64-mingw32-g++-posix -std=c++17 -O2 -msse2 -s -shared -static -municode -Wall -Wno-unused -Wl,--kill-at -o half.dll half.cpp half.res.o -lgdiplus -lole32 -luuid -lshell32 -lwinmm -lgdi32 -luser32 -ladvapi32
rm -f half.res.o
