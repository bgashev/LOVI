"""Собирает lovi/hotkey/shaky.bin: редкие «слова» из частотного списка, которых нет ни в одном настоящем словаре.

Это в основном частые опечатки из интернета («досвидания», «diferent»): без этого списка починка принимала их за слова.
Нужны pymorphy3-dicts-ru и списки SCOWL: python tools/layout/shaky.py /usr/share/dict/scowl"""
import glob
import lzma
import os
import re
import sys

import pymorphy3

HOME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, HOME)
from lovi.hotkey import spell          # noqa: E402

ru = {w for w, *_ in pymorphy3.MorphAnalyzer().dictionary.iter_known_words()}
ru |= {w.replace("ё", "е") for w in ru if "ё" in w}
en = set()
for path in glob.glob(os.path.join(sys.argv[1], "*")):
    size = path.rsplit(".", 1)[-1]
    if size.isdigit() and int(size) <= 70:
        with open(path, encoding="latin-1") as file:
            en |= {line.strip().lower() for line in file}
table = spell.data()
found = sorted(w for lang, real in (("ru", ru), ("en", en)) for w, z in table[lang].items()
               if len(w) >= 4 and z <= 2.5 and w not in real and w not in spell.ours(lang) and w not in spell.slang.words()
               and not any(part in real for part in [w.replace("'", "")] if lang == "en"))
with open(os.path.join(HOME, "lovi", "hotkey", "shaky.bin"), "wb") as out:
    out.write(lzma.compress("\n".join(found).encode("utf-8"), preset=9))
print(len(found), "слов")
