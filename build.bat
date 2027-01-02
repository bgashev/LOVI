@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo First start: installing components, this takes a few minutes...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist .venv\Scripts\python.exe goto nopython
if not exist .venv\ready.flag (
  .venv\Scripts\python -m pip install -U pip
  .venv\Scripts\python -m pip install -r requirements.txt || goto fail
  echo ok> .venv\ready.flag
)
.venv\Scripts\python -m pip install -U -r requirements.txt pyinstaller || goto fail
for /f "delims=" %%i in ('.venv\Scripts\python -c "import deno;print(deno.find_deno_bin())"') do set "DENO=%%i"
.venv\Scripts\python make_icon.py || goto fail
.venv\Scripts\python -m PyInstaller --noconfirm --clean --windowed --name LOVI --icon lovi.ico --collect-submodules lovi --collect-all yt_dlp --collect-all yt_dlp_ejs --collect-all gallery_dl --collect-all imageio_ffmpeg --add-binary "%DENO%;." --add-data "lovi/neural/redraw.zip;lovi/neural" --add-data "lovi/neural/erase.zip;lovi/neural" --add-data "lovi/omr/camera.html;lovi/omr" --add-data "lovi/hotkey/spell.bin;lovi/hotkey" --add-data "lovi/hotkey/shaky.bin;lovi/hotkey" --add-data "lovi/omr/leaf.onnx;lovi/omr" --add-data "lovi/omr/revive.onnx;lovi/omr" --add-data "lovi/omr/leaf.bin;lovi/omr" --add-data "lovi/omr/reader/meta.json;lovi/omr/reader" --add-data "lovi/omr/reader/links.json;lovi/omr/reader" --add-data "lovi/omr/reader/instruments.json;lovi/omr/reader" --add-data "lovi/omr/reader/LICENSE;lovi/omr/reader" --add-data "lovi/omr/reader/NOTICE;lovi/omr/reader" --add-data "lovi/visor/palm.onnx;lovi/visor" --add-data "lovi/visor/hand.onnx;lovi/visor" --add-data "lovi/visor/face.onnx;lovi/visor" --add-data "lovi/visor/sface.onnx;lovi/visor" --add-data "lovi/visor/facemesh.onnx;lovi/visor" --add-data "lovi/phonecam/person.onnx;lovi/phonecam" --add-data "lovi/phonecam/NOTICE.txt;lovi/phonecam" --add-data "lovi/lock/eyes.onnx;lovi/lock" --add-data "lovi/lock/live27.onnx;lovi/lock" --add-data "lovi/lock/live40.onnx;lovi/lock" --add-data "lovi/lock/NOTICE.txt;lovi/lock" --add-data "lovi/visor/NOTICE.txt;lovi/visor" main.py || goto fail
echo.
echo Done: dist\LOVI\LOVI.exe  (keep the whole LOVI folder together)
explorer dist\LOVI
pause
exit /b 0
:nopython
echo Python not found. Install Python 3.12 or newer from python.org (tick "Add python.exe to PATH").
pause
exit /b 1
:fail
echo Something went wrong. Take a photo of this window and send it to Claude.
pause
exit /b 1
