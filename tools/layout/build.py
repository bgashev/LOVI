"""Собирает lovi/hotkey/spell.bin: какие слова и тройки букв бывают в русском, английском и казахском.

Русский и английский: частоты wordfreq (pip install wordfreq). Казахский: словарь hunspell-kk, путь к kk_KZ.dic первым словом.
    python tools/layout/build.py /путь/kk_KZ.dic"""
import collections
import json
import lzma
import math
import os
import re
import sys

import wordfreq

HOME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
RU, EN, KK = "[а-яё]+(?:-[а-яё]+)*", "[a-z]+(?:['-][a-z]+)*'?", "[а-яёәғқңөұүһі]+(?:-[а-яёәғқңөұүһі]+)*"
FEW = {"ru": set("авикосуя"), "en": set("ai"), "kk": set()}


def grams(words):
    count = collections.Counter()
    for w, n in words:
        line = f"^{w}$"
        for i in range(len(line) - 2):
            count[line[i:i + 3]] += n
    total = sum(count.values())
    return {g: round(-math.log2(n / total), 1) for g, n in count.items()}


def fold(words):
    """Соседние слова делят начало: пишем, сколько букв общих, потом хвост и частоту."""
    out, last = [], ""
    for word in sorted(words):
        same = 0
        while same < min(len(word), len(last), 60) and word[same] == last[same]:
            same += 1
        out.append(chr(48 + same) + word[same:] + chr(192 + words[word]) + "\n")
        last = word
    return "".join(out)


def common(lang, shape, most, least):
    found = {}
    for word in wordfreq.top_n_list(lang, most * 2):
        z = wordfreq.zipf_frequency(word, lang)
        if z < least or len(found) >= most:
            break
        # редкие двух- и трёхбуквенные в списках почти всегда мусор
        if re.fullmatch(shape, word) and (len(word) > 1 or word in FEW[lang]) and z >= {2: 3.2, 3: 2.6}.get(len(word), 0):
            found[word] = round(z * 4)
    return found


ru, en = common("ru", RU, 170_000, 1.6), common("en", EN, 90_000, 1.9)
kk = {}
for line in open(sys.argv[1], encoding="utf-8-sig").read().splitlines()[1:]:
    word = line.split("/")[0].strip().lower()
    if len(word) > 1 and re.fullmatch(KK, word):
        kk[word] = 12
OFTEN = """мен сен ол біз сіз олар бұл осы сол деп бар жоқ емес ма ме ба бе па пе да де та те бір екі үш төрт бес алты жеті сегіз тоғыз он жүз мың су үй нан қой ғой еді екен үшін және мына анау не кім қай
қалай қанша неге иә рас көп аз ең өте тек әлі енді сәл күн ай жыл түн таң кеш бас көз қол аяқ тіл ел жер көк ақ қара қызыл сары жас ер ана әке аға іні апа қыз ұл дос жол көше есік бағасы ат сөз іс той ас
сай ал кел бер жат тұр жүр көр айт сат сөйле деген болып болды болады керек"""
for word in OFTEN.split():
    kk[word] = 20
weigh = lambda words: [(w, math.log2(1 + 10 ** (z / 4 - 1))) for w, z in words.items() if len(w) > 2]
head = json.dumps({"ru": grams(weigh(ru)), "en": grams(weigh(en)), "kk": grams([(w, 1) for w in kk if len(w) > 2])}, ensure_ascii=False, separators=(",", ":"))
body = "\0".join((head, fold(ru), fold(en), fold(kk))).encode("utf-8")
packed = lzma.compress(body, preset=9 | lzma.PRESET_EXTREME)
open(os.path.join(HOME, "lovi", "hotkey", "spell.bin"), "wb").write(packed)
print(len(ru), len(en), len(kk), len(body), len(packed))
