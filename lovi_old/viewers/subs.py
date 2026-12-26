"""Субтитры из файла (.srt, .vtt, .ass). Без Qt."""
import os
import re
from bisect import bisect_right

TYPES = (".srt", ".vtt", ".ass", ".ssa")
STAMP = re.compile(r"(\d+):(\d{2}):(\d{2})[.:](\d{2})$")
TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})\s*-->\s*"
                  r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})")


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1251", "replace")


def _ms(h, m, s, part):
    return ((int(h or 0) * 60 + int(m)) * 60 + int(s)) * 1000 + int(part.ljust(3, "0"))


class Subtitles:
    def __init__(self, text):
        self.cues = []
        if "[Events]" in text:
            self.cues = script(text)
        for block in re.split(r"\n\s*\n", "" if self.cues else text.replace("\r", "")):
            lines = block.split("\n")
            for i, line in enumerate(lines):
                found = TIME.search(line)
                if found:
                    words = "\n".join(re.sub(r"<[^>]*>|\{[^}]*\}", "", x).strip()
                                      for x in lines[i + 1:]).strip()
                    if words:
                        g = found.groups()
                        self.cues.append((_ms(*g[:4]), _ms(*g[4:]), words))
                    break
        self.cues.sort()
        self.starts = [c[0] for c in self.cues]

    def at(self, ms, shift=0):
        """shift > 0 — субтитры появляются позже."""
        ms -= shift
        i = bisect_right(self.starts, ms) - 1
        return self.cues[i][2] if i >= 0 and ms < self.cues[i][1] else ""


def script(text):
    """Строки .ass и .ssa: берём слова и время, оформление и рисунки пропускаем."""
    names, out = ["layer", "start", "end", "style", "name", "marginl", "marginr", "marginv", "effect", "text"], []
    for line in text.split("[Events]", 1)[1].replace("\r", "").split("\n"):
        kind, _, rest = line.partition(":")
        if kind.strip() == "Format":
            names = [n.strip().lower() for n in rest.split(",")]
        elif kind.strip() == "Dialogue":
            row = dict(zip(names, (v.strip() for v in rest.split(",", len(names) - 1))))
            a, b = STAMP.match(row.get("start", "")), STAMP.match(row.get("end", ""))
            words = row.get("text", "")
            if not a or not b or re.search(r"\\p[1-9]", words):
                continue
            words = re.sub(r"\{[^}]*\}", "", words).replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ").strip()
            if words:
                out.append((_ms(*a.groups()), _ms(*b.groups()), words))
    return out


def load(path):
    with open(path, "rb") as file:
        return Subtitles(decode(file.read(8_000_000)))


def beside(video):
    """Файл субтитров рядом с видео: film.srt, затем film.ru.srt и подобные."""
    folder, name = os.path.split(os.path.abspath(video))
    stem = os.path.splitext(name)[0].lower()
    try:
        names = sorted(os.listdir(folder), key=lambda n: (len(n), n.lower()))
    except OSError:
        return None
    for found in names:
        base, ext = os.path.splitext(found.lower())
        if ext in TYPES and (base == stem or base.startswith(stem + ".")):
            return os.path.join(folder, found)
    return None
