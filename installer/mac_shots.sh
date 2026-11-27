#!/bin/bash
# Снимок запущенной программы и экранов из исходников: печатаются в журнал сборки.
set -uo pipefail
mkdir -p shots
pgrep -x LOVI >/dev/null || open /Applications/LOVI.app
sleep 12
screencapture -x shots/desktop.png || echo "снимок экрана недоступен"
pkill -x LOVI || true
python installer/mac_shots.py shots || echo "снимки окна не получились"
for file in shots/*.png; do
  small="${file%.png}.jpg"
  sips -s format jpeg -s formatOptions 55 -Z 900 "$file" --out "$small" >/dev/null || continue
  echo "SHOT $(basename "$small") $(base64 -i "$small" | tr -d '\n')"
done
