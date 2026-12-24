"""Название песни из имени файла: без «Official Video», [id ролика], «audio-mp3» и прочего мусора. Без Qt."""
import os
import re

OURS = re.compile(r"\s+—\s+(ноты|минус|голос|разбор|аккорды|маркеры|чистый|фрагмент|правка|обработка|тон [+-]\d+)( \d+)?$|"
                  r"\s*\((минус|голос)\)( \d+)?$", re.I)
KIND = re.compile(r"[ _.-]+(audio|video)[ _-]?(mp3|m4a|wav|mp4|webm|opus)$", re.I)
TAG = re.compile(r"\s*\[[\w-]{6,40}\]")
BARE = re.compile(r"[ _]([A-Za-z0-9_-]{11})$")
NOISE = (r"(?:(?:the\s+)?(?:official|oficial|officiel|offizielles)(?:\s+(?:music|lyrics?|hd|4k|audio|video|videoclip|clip|visuali[sz]er|"
         r"animated|live|remaster(?:ed)?))*|(?:official\s+)?lyrics?\s*video|with\s+lyrics|lyrics|music\s+video|"
         r"video\s*clip(?:\s+oficial)?|videoclip(?:\s+ufficiale)?|visuali[sz]er|audio\s+only|full\s+(?:song|audio)|hd|hq|uhd|4k|1080p|720p|"
         r"\d{4}\s+remaster(?:ed)?|remaster(?:ed)?(?:\s+\d{4})?|премьера(?:\s+(?:клипа|песни|трека))?(?:,?\s*\d{4})?|"
         r"официальн\w+\s+(?:клип|видео|аудио)|клип|текст\s+песни|караоке\s+версия)")
BOXED = re.compile(r"\s*[(\[{][\s~|]*" + NOISE + r"(?:[\s,|/~-]+" + NOISE + r")*[\s~|]*[)\]}]", re.I)
TAIL = re.compile(r"(?:\s*[~|•·,\-–—]+\s*|\s+)" + NOISE + r"\s*$", re.I)
EDGES = " _~|•·,;-–—"


def _is_id(word):
    """Похоже на номер ролика YouTube, а не на слово из 11 букв."""
    jumps = sum(a.islower() and b.isupper() for a, b in zip(word, word[1:]))
    digits = any(c.isdigit() for c in word) and any(c.isalpha() for c in word)
    return jumps >= 2 or digits and (jumps >= 1 or word != word.lower()) or word[0] in "-_" and jumps >= 1


def tidy(stem):
    """«Forever Young ~Official Video [t1TcDHrkQYg] audio-mp3 — ноты» → «Forever Young»."""
    line = OURS.sub("", stem.strip())
    line = KIND.sub("", line)
    line = TAG.sub("", line)
    found = BARE.search(line)
    if found and _is_id(found.group(1)):
        line = line[:found.start()]
    line = re.sub(r"\s+", " ", line.replace("_", " ")).strip()
    while True:
        shorter = TAIL.sub("", BOXED.sub("", line)).rstrip(EDGES)
        if shorter == line or not shorter.strip(EDGES):
            break
        line = shorter
    return line.strip(EDGES) or stem.strip()


def split(path):
    """«Исполнитель - Песня.mp3» → (название, исполнитель)."""
    line = tidy(os.path.splitext(os.path.basename(path or ""))[0])
    for dash in (" - ", " – ", " — "):
        artist, sep, title = line.partition(dash)
        if sep and title.strip(EDGES):
            return title.strip(EDGES), artist.strip(EDGES)
    return line, ""


def short(path):
    """Имя файла для показа: чистое, с расширением."""
    stem, ext = os.path.splitext(os.path.basename(path))
    return tidy(stem) + ext if ext.lower() in (".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".mp4", ".mkv",
                                               ".webm", ".mov", ".mid", ".pdf", ".lovinotes") else stem + ext
