#!/bin/sh
# Поставщик входа → lovi/signin/lovisignin.dll. Нужен mingw-w64: apt install g++-mingw-w64-x86-64-posix
cd "$(dirname "$0")" || exit 1
x86_64-w64-mingw32-g++-posix -std=c++17 -O2 -s -shared -static -Wall -Wno-unused -Wno-delete-non-virtual-dtor -Wl,--kill-at \
  -municode -o ../../lovi/signin/lovisignin.dll provider.cpp -lole32 -lshlwapi -lsecur32 -ladvapi32 -lgdi32 -luser32 -luuid
