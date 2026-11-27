#!/bin/bash
# Проверка на настоящем YouTube. Не обязательна: с серверов GitHub площадка может отказать.
set -uo pipefail
LINK="https://youtube.com/playlist?list=PL7ggY075LIJS1_9sLjeq8c7CyTKr5YjjX"
echo "{\"url\": \"$LINK\", \"settings\": {}}" | /Applications/LOVI.app/Contents/MacOS/LOVI --probe \
  | python3 -c '
import json, sys
for line in sys.stdin:
    if line.startswith("@@LOVI@@"):
        answer = json.loads(line[8:])
        info = answer.get("info")
        print("LIVE плейлист:", len(info["items"]) if info else answer.get("error"))
'
PATH="$PWD/ffmpeg-bin:$PATH" python3 - <<'EOF'
import tempfile
from lovi import engine
try:
    job = engine.Job("https://www.youtube.com/watch?v=jNQXAC9IVRw", "mp3",
                     {"folder": tempfile.mkdtemp()}, lambda data: None)
    print("LIVE скачивание:", [f.rsplit("/", 1)[-1] for f in job.run()])
except Exception as exc:
    print("LIVE скачивание:", exc)
EOF
