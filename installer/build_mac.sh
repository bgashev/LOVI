#!/bin/bash
# Собирает LOVI.app и образ release/LOVI-mac.dmg. Запускать на Mac с Apple Silicon из корня проекта.
set -euo pipefail
VERSION=$(python -c "import lovi; print(lovi.__version__)")

mkdir -p ffmpeg-bin release
for tool in ffmpeg ffprobe; do
  url="https://ffmpeg.martin-riedl.de/redirect/latest/macos/arm64/release/$tool.zip"
  curl -fsSL --retry 5 -o "$tool.zip" "$url"
  unzip -o -q "$tool.zip" -d ffmpeg-bin
  chmod +x "ffmpeg-bin/$tool"
  "ffmpeg-bin/$tool" -version | head -1
  # внутри не должно быть ссылок на библиотеки, которых нет на чистом Mac
  if otool -L "ffmpeg-bin/$tool" | tail -n +2 | grep -vE '^\s+(/usr/lib/|/System/)'; then
    echo "$tool зависит от сторонних библиотек"; exit 1
  fi
done

python make_icon.py --mac
iconutil -c icns lovi.iconset -o lovi.icns

DENO=$(python -c "import deno; print(deno.find_deno_bin())")
# тесты сцены запускают браузерный движок, и он оставляет в своём фреймворке папку Versions/Resources:
# PyInstaller принимает её за версию, и подпись программы не сходится
WEB=$(python -c "import os, PySide6; print(os.path.join(os.path.dirname(PySide6.__file__), 'Qt/lib/QtWebEngineCore.framework/Versions'))")
ls -la "$WEB" || true
[ -d "$WEB/A" ] && rm -rf "$WEB/Resources"

python -m PyInstaller --noconfirm --clean --windowed --name LOVI --icon lovi.icns \
  --osx-bundle-identifier bgashev.lovi \
  --collect-all yt_dlp --collect-all yt_dlp_ejs --collect-all gallery_dl \
  --collect-all curl_cffi --collect-all certifi --collect-all pi_heif --collect-all pikepdf --collect-all docx --collect-all openpyxl --collect-submodules lovi --collect-binaries onnxruntime --collect-all vtracer --collect-all tesserocr --collect-all zxingcpp --collect-all py7zr --collect-all pyzipper --collect-all libtorrent --collect-all verovio --collect-all sherpa_onnx --collect-all sentencepiece \
  --exclude-module imageio_ffmpeg --exclude-module deno \
  --add-binary "$DENO:." \
  --add-data "lovi/fonts:lovi/fonts" \
  --add-data "lovi/touchpad/page.html:lovi/touchpad" \
  --add-data "lovi/phonecam/page.html:lovi/phonecam" --add-data "lovi/phonecam/pipe.js:lovi/phonecam" \
  --add-data "lovi/phonecam/person.onnx:lovi/phonecam" --add-data "lovi/phonecam/NOTICE.txt:lovi/phonecam" \
  --add-data "lovi/piano:lovi/piano" \
  --add-data "lovi/strings:lovi/strings" \
  --add-data "lovi/neural/redraw.zip:lovi/neural" --add-data "lovi/dock/signs.bin:lovi/dock" --add-data "lovi/dock/LICENSE-signs.txt:lovi/dock" --add-data "lovi/neural/erase.zip:lovi/neural" --add-data "lovi/omr/leaf.onnx:lovi/omr" --add-data "lovi/omr/revive.onnx:lovi/omr" --add-data "lovi/omr/leaf.bin:lovi/omr" --add-data "lovi/omr/camera.html:lovi/omr" --add-data "lovi/hotkey/spell.bin:lovi/hotkey" --add-data "lovi/hotkey/shaky.bin:lovi/hotkey" --add-data "lovi/hotkey/shaky.bin:lovi/hotkey" --add-data "lovi/omr/reader/meta.json:lovi/omr/reader" --add-data "lovi/omr/reader/links.json:lovi/omr/reader" --add-data "lovi/omr/reader/instruments.json:lovi/omr/reader" --add-data "lovi/omr/reader/LICENSE:lovi/omr/reader" --add-data "lovi/omr/reader/NOTICE:lovi/omr/reader" \
  --add-data "lovi/screentext/textspots.onnx:lovi/screentext" --add-data "lovi/visor/palm.onnx:lovi/visor" --add-data "lovi/visor/hand.onnx:lovi/visor" --add-data "lovi/visor/face.onnx:lovi/visor" --add-data "lovi/visor/sface.onnx:lovi/visor" --add-data "lovi/visor/facemesh.onnx:lovi/visor" --add-data "lovi/lock/eyes.onnx:lovi/lock" --add-data "lovi/lock/live27.onnx:lovi/lock" --add-data "lovi/lock/live40.onnx:lovi/lock" --add-data "lovi/lock/NOTICE.txt:lovi/lock" --add-data "lovi/visor/NOTICE.txt:lovi/visor" \
  --add-binary "ffmpeg-bin/ffmpeg:ffmpeg" --add-binary "ffmpeg-bin/ffprobe:ffmpeg" \
  main.py

APP=dist/LOVI.app
python installer/trim.py "$APP"          # до подписи: лишние языки и отладочные файлы браузера Qt
PLIST="$APP/Contents/Info.plist"
setkey() { /usr/libexec/PlistBuddy -c "Set :$1 $2" "$PLIST" 2>/dev/null || /usr/libexec/PlistBuddy -c "Add :$1 string $2" "$PLIST"; }
setkey CFBundleShortVersionString "$VERSION"
setkey CFBundleVersion "$VERSION"
setkey LSApplicationCategoryType public.app-category.utilities
setkey NSAppleEventsUsageDescription "LOVI спрашивает у Finder, где лежат значки (чтобы персонаж лазал по ним) и какие файлы выделены (для Drop)."
setkey NSLocalNetworkUsageDescription "TouchPad, Drop и чат «Рядом» принимают соединения от телефона в твоей сети Wi-Fi."
setkey NSCameraUsageDescription "Камера нужна для Face ID (замок LOVI), управления рукой в Visor и сканера. Без твоей команды LOVI её не включает."
setkey NSMicrophoneUsageDescription "LOVI слушает микрофон только когда ты диктуешь, записываешь голос или экран со звуком."
# «Открыть с помощью → LOVI»: любой файл уходит в «Мост»; программой по умолчанию не становимся
for step in "Add :CFBundleDocumentTypes array" "Add :CFBundleDocumentTypes:0 dict" \
  "Add :CFBundleDocumentTypes:0:CFBundleTypeName string File" \
  "Add :CFBundleDocumentTypes:0:CFBundleTypeRole string Viewer" \
  "Add :CFBundleDocumentTypes:0:LSHandlerRank string Alternate" \
  "Add :CFBundleDocumentTypes:0:LSItemContentTypes array" \
  "Add :CFBundleDocumentTypes:0:LSItemContentTypes:0 string public.data"; do
  /usr/libexec/PlistBuddy -c "$step" "$PLIST"
done
# просмотрщики: LOVI есть в «Открыть с помощью», умолчание человек выбирает сам
PYTHONPATH=. python - "$PLIST" <<'PY'
import plistlib, sys
from lovi import fileicons, viewers
path = sys.argv[1]
with open(path, "rb") as file:
    plist = plistlib.load(file)
for kind, extensions in viewers.KINDS.items():
    extensions = [e for e in extensions if e != ".ts"]
    groups = [(fileicons.kind_for(kind), [e for e in extensions if e not in fileicons.AUDIO])]
    if kind == "player":  # у музыки свой значок
        groups.append(("music", [e for e in extensions if e in fileicons.AUDIO]))
    for icon, group in groups:
        plist["CFBundleDocumentTypes"].append({
            "CFBundleTypeName": f"LOVI {viewers.TITLES[kind]}",
            "CFBundleTypeRole": "Viewer", "LSHandlerRank": "Alternate",
            "CFBundleTypeIconFile": f"file-{icon}.icns",
            "CFBundleTypeExtensions": [e[1:] for e in group]})
plist["CFBundleURLTypes"] = [{"CFBundleURLName": "magnet", "CFBundleURLSchemes": ["magnet"],
                              "CFBundleTypeRole": "Viewer"}]
with open(path, "wb") as file:
    plistlib.dump(plist, file)
PY
# значки файлов (на Mac они одного цвета: менять их на ходу не даёт подпись программы)
QT_QPA_PLATFORM=offscreen PYTHONPATH=. python - "$APP/Contents/Resources" <<'PY'
import subprocess, sys, tempfile
from pathlib import Path
from PySide6.QtGui import QGuiApplication
from lovi import fileicons
app = QGuiApplication([])
for kind in fileicons.TYPES:
    folder = Path(tempfile.mkdtemp()) / f"{kind}.iconset"
    folder.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
            (folder / name).write_bytes(fileicons.png(kind, "dark", size * scale))
    subprocess.run(["iconutil", "-c", "icns", str(folder), "-o",
                    str(Path(sys.argv[1]) / f"file-{kind}.icns")], check=True)
PY
# самая старая macOS, на которой запустится встроенный Qt
QTCORE=$(find "$APP" -type f -name QtCore -path '*QtCore.framework*' | head -1)
MINOS=$(otool -l "$QTCORE" | awk '/minos/ {print $2; exit}')
echo "Минимальная macOS: $MINOS"
setkey LSMinimumSystemVersion "$MINOS"

# движок нейросетей кладём рядом, не через PyInstaller: у него свои ссылки между библиотеками
python installer/get_llama.py "$APP/Contents/Resources/llm"
find "$APP/Contents/Resources/llm" -type f \( -name '*.dylib' -o -name llama-server \) \
  -exec codesign --force --sign - {} \;
env -i "$APP/Contents/Resources/llm/llama-server" --version

# музыка: audio.cpp
python installer/get_audio.py "$APP/Contents/Resources/audio"
find "$APP/Contents/Resources/audio" -type f \( -name '*.dylib' -o -name audiocpp_cli \) \
  -exec codesign --force --sign - {} \;

# подпись «для себя»: без неё программы на Apple Silicon не запускаются
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

rm -rf dmgroot && mkdir dmgroot
ditto "$APP" dmgroot/LOVI.app
ln -s /Applications dmgroot/Applications
cp installer/mac-readme.txt "dmgroot/Как открыть.txt"
for attempt in 1 2 3 4 5; do
  hdiutil create -volname LOVI -srcfolder dmgroot -ov -format UDZO release/LOVI-mac.dmg && break
  [ "$attempt" = 5 ] && exit 1
  sleep 10
done
(cd release && shasum -a 256 LOVI-mac.dmg > LOVI-mac.dmg.sha256 && ls -l)
