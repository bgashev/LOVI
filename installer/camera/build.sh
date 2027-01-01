#!/bin/sh
# Камера DirectShow → lovi/phonecam/lovicam{64,32}.dll. Нужен mingw-w64: apt install g++-mingw-w64-{x86-64,i686}-posix
cd "$(dirname "$0")" || exit 1
for pair in x86_64:64 i686:32; do
  "${pair%:*}-w64-mingw32-g++-posix" -std=c++17 -O2 -s -shared -static -Wall -Wno-unused -Wno-delete-non-virtual-dtor -Wl,--kill-at \
    -o "../../lovi/phonecam/lovicam${pair#*:}.dll" lovicam.cpp -lstrmiids -lole32 -loleaut32 -luuid || exit 1
done
