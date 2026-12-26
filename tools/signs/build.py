"""Собирает lovi/dock/signs.bin. Источники (распаковать пакеты npm рядом): Tabler Icons (MIT) и Simple Icons (CC0).
python tools/signs/build.py <tabler/icons/outline> <simple-icons/icons>"""
import gzip
import json
import re
import sys
from pathlib import Path

from wordfreq import zipf_frequency

sys.path.insert(0, str(Path(__file__).parents[2]))
from lovi.dock import signs  # noqa: E402

line, solid = map(Path, sys.argv[1:3])
want = {k[2:] for _, k in signs.HAND if k[0] == "t"} | {k[2:] for k in signs.FILES if k[0] == "t"} | set(signs.TOOLS.values()) | {"folder", "file", "world", "brand-openai"}
paths = lambda file: [d for d in re.findall(r'<path[^>]*?\sd="([^"]+)"', file.read_text("utf-8")) if d != "M0 0h24v24H0z"]
made = {}
for name in sorted(want):
    if (line / f"{name}.svg").exists():
        made["t:" + name] = paths(line / f"{name}.svg")
    else:
        print("нет", name)
loose = []
for file in sorted(solid.glob("*.svg")):
    made["s:" + file.stem] = paths(file)
    if len(file.stem) > 3 and zipf_frequency(file.stem, "en") < 3.3:         # обычные слова внутри чужого названия знаком не считаем
        loose.append(file.stem)
data = gzip.compress(json.dumps({"signs": made, "loose": loose}, separators=(",", ":")).encode(), 9, mtime=0)
signs.FILE.write_bytes(data)
print(len(made), "знаков,", len(loose), "узнаём внутри названия,", len(data) // 1024, "КБ")
