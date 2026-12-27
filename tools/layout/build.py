"""Собирает lovi/hotkey/spell.bin: какие слова и тройки букв бывают в русском, английском и казахском.

Русский и английский: частоты wordfreq (pip install wordfreq). Все формы русских слов: pymorphy3-dicts-ru. Английские слова и имена:
списки SCOWL (пакет scowl в Debian, папка /usr/share/dict/scowl, скопировать как scowl). Казахский: hunspell-kk и список FrequencyWords.
Всё лежит в одной папке, она первым словом.
    python tools/layout/build.py /путь/к/папке

Два слоя. «Частые» слова хранятся целиком, с частотой. «Известные», то есть все остальные настоящие формы, только отпечатком: узнать
слово можно, прочитать список нельзя, зато миллионы слов занимают по десять бит."""
import collections
import json
import lzma
import math
import os
import re
import sys
import zlib

import numpy as np
import pymorphy3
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


def hunspell(dic, aff, shape):
    """Все формы слов: основы и окончания по правилам."""
    rules, cross = {}, {}
    lines = open(aff, encoding="utf-8-sig").read().splitlines()
    for line in lines:
        part = line.split()
        if len(part) < 4 or part[0] not in ("SFX", "PFX"):
            continue
        if len(part) == 4:
            cross[part[1]] = part[2] == "Y"
            continue
        kind, flag, cut, add = part[:4]
        when = part[4] if len(part) > 4 else "."
        rules.setdefault(flag, []).append((kind, "" if cut == "0" else cut, "" if add == "0" else add.split("/")[0], re.compile(f"(?:{when})$" if kind == "SFX" else f"^(?:{when})")))
    found = set()
    for line in open(dic, encoding="utf-8-sig").read().splitlines()[1:]:
        word, _, flags = line.split("\t")[0].partition("/")
        made, fronts = [word], []
        for flag in flags:
            for kind, cut, add, when in rules.get(flag, ()):
                if not when.search(word):
                    continue
                if kind == "SFX" and word.endswith(cut):
                    made.append(word[:len(word) - len(cut)] + add)
                elif kind == "PFX" and word.startswith(cut):
                    fronts.append((add, cut))
        made += [add + w[len(cut):] for add, cut in fronts for w in made[:]]
        found.update(w.lower() for w in made if re.fullmatch(shape, w.lower()))
    return found


def scowl(folder):
    """Английские слова SCOWL: обычные до размера 70 и имена собственные. Выше 70 идут кроссвордные редкости, они только мешают."""
    most = {"words": 70, "upper": 70, "contractions": 70, "proper-names": 95}
    found = set()
    for name in os.listdir(folder):
        head, _, size = name.rpartition(".")
        kind = head.partition("-")[2]
        if head.startswith("english-") and int(size) <= most.get(kind, 0):
            with open(os.path.join(folder, name), encoding="latin-1") as file:
                found.update(w for w in (line.strip().lower() for line in file) if re.fullmatch(EN, w))
    return found


def common(lang, shape, most, least, real, sure):
    """real — слова, которые точно есть; прочим нужна частота не ниже sure: в сети хватает мусора."""
    found = {}
    for word in wordfreq.top_n_list(lang, 10 ** 7, wordlist="large"):
        z = wordfreq.zipf_frequency(word, lang)
        if z < least or len(found) >= most:
            break
        # редкие двух- и трёхбуквенные в списках почти всегда мусор
        if re.fullmatch(shape, word) and (len(word) > 1 or word in FEW[lang]) and z >= {2: 3.2, 3: 2.6}.get(len(word), 0) and (z >= sure or word in real):
            found[word] = round(z * 4)
    return found


def prints(words):
    """Отпечатки по возрастанию: младший байт отдельно, старшие биты лесенкой (Элиас — Фано)."""
    many = len(words) * 400
    marks = np.unique(np.fromiter(((zlib.crc32(w.encode("utf-8")) * many) >> 32 for w in words), np.int64, len(words)))
    steps = np.zeros(int(marks[-1] >> 8) + len(marks) + 1, np.uint8)
    steps[(marks >> 8) + np.arange(len(marks))] = 1
    return many, len(marks), (marks & 255).astype(np.uint8).tobytes() + np.packbits(steps).tobytes()


HERE = sys.argv[1]
at = lambda *names: os.path.join(HERE, *names)
fits = lambda w: 4 <= len(w) <= 26
ru_all = {w for w, *_ in pymorphy3.MorphAnalyzer().dictionary.iter_known_words() if re.fullmatch(RU, w)}
ru_all |= {w.replace("ё", "е") for w in ru_all if "ё" in w}              # «ещё» почти всегда пишут без точек
en_all = scowl(at("scowl"))
kk_all = hunspell(at("kk_KZ.dic"), at("kk_KZ.aff"), KK)
ru, en = common("ru", RU, 300_000, 1.2, ru_all, 1.7), common("en", EN, 200_000, 1.5, en_all, 2.0)
kk = {}
for line in open(at("kk_KZ.dic"), encoding="utf-8-sig").read().splitlines()[1:]:
    word = line.split("/")[0].strip().lower()
    if len(word) > 1 and re.fullmatch(KK, word):
        kk[word] = 12
for line in open(at("kk_kk_full.txt"), encoding="utf-8").read().splitlines():       # живая речь из субтитров: и частоты, и формы
    word, _, n = line.partition(" ")
    if len(word) > 1 and re.fullmatch(KK, word) and (word in kk or word in kk_all or int(n) > 3 and any(c in "әіңғүұқөһ" for c in word)):
        kk[word] = max(kk.get(word, 0), min(22, round((3 + math.log10(int(n))) * 4)))
OFTEN = """мен сен ол біз сіз олар бұл осы сол деп бар жоқ емес ма ме ба бе па пе да де та те бір екі үш төрт бес алты жеті сегіз тоғыз он жүз мың су үй нан қой ғой еді екен үшін және мына анау не кім қай
қалай қанша неге иә рас көп аз ең өте тек әлі енді сәл күн ай жыл түн таң кеш бас көз қол аяқ тіл ел жер көк ақ қара қызыл сары жас ер ана әке аға іні апа қыз ұл дос жол көше есік бағасы ат сөз іс той ас
сай ал кел бер жат тұр жүр көр айт сат сөйле деген болып болды болады керек"""
for word in OFTEN.split():
    kk[word] = 20
weigh = lambda words: [(w, math.log2(1 + 10 ** (z / 4 - 1))) for w, z in words.items() if len(w) > 2]
head = json.dumps({"ru": grams(weigh(ru)), "en": grams(weigh(en)), "kk": grams([(w, 1) for w in kk if len(w) > 2])}, ensure_ascii=False, separators=(",", ":"))
known = [prints([w for w in whole if fits(w) and w not in often]) for whole, often in ((ru_all, ru), (en_all, en), (kk_all, kk))]
head = head[:-1] + ',"known":' + json.dumps([k[:2] + (len(k[2]),) for k in known]) + "}"
body = "\0".join((head, fold(ru), fold(en), fold(kk))).encode("utf-8")
packed = lzma.compress(body, preset=9 | lzma.PRESET_EXTREME)
with open(os.path.join(HOME, "lovi", "hotkey", "spell.bin"), "wb") as out:
    out.write(len(packed).to_bytes(4, "little") + packed + b"".join(k[2] for k in known))
print("частых", len(ru), len(en), len(kk), "известных", [k[1] for k in known], "байт", len(packed) + sum(len(k[2]) for k in known) + 4)
