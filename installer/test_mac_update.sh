#!/bin/bash
# Обновление «по воздуху» без сети: установленная программа ставит образ с меткой и перезапускается.
set -euo pipefail
launchctl setenv LOVI_NO_STATS 1 || true  # сборочная машина не попадает в статистику
export LOVI_NO_STATS=1
APP=/Applications/LOVI.app
rm -rf next && mkdir -p next/root
ditto "$APP" next/root/LOVI.app
echo new > next/root/LOVI.app/Contents/Resources/update-mark.txt
codesign --force --deep --sign - next/root/LOVI.app
hdiutil create -volname LOVI -srcfolder next/root -ov -format UDZO next/next.dmg

LOVI_UPDATE_TEST=1 "$APP/Contents/MacOS/LOVI" --update-test "$PWD/next/next.dmg"
for i in $(seq 1 60); do
  if [ -f "$APP/Contents/Resources/update-mark.txt" ] && pgrep -x LOVI >/dev/null; then
    sleep 5
    pgrep -x LOVI >/dev/null || { echo "новая версия сразу закрылась"; exit 1; }
    codesign --verify --deep --strict "$APP"
    [ ! -e "$APP.old" ] && [ ! -e /Applications/.LOVI-new.app ]
    echo "обновление прошло, программа открылась заново"
    exit 0
  fi
  sleep 2
done
echo "обновление не прошло"; ls -la /Applications; exit 1
