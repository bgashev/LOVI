"""Что плеер узнаёт о файле сам: главы, слова песни, паузы, громкость. Без Qt."""
import hashlib
import json
import os
import re
import subprocess
from bisect import bisect_right

from .. import convert
from ..store import data_dir
from .. import journal

STAMP = re.compile(r"\[(\d+):(\d{1,2})(?:[.:](\d{1,3}))?\]")
INNER = re.compile(r"<(\d+):(\d{1,2})(?:[.:](\d{1,3}))?>")
LEVEL = -18.0           # к этой громкости тянем громкие записи; тихие не трогаем: усиление дало бы хрип
QUIET, PAUSE, EDGE = -40, .9, .18       # тише стольких дБ и дольше стольких секунд — пауза; по краям оставляем воздух
WIDE, LONG = 78, 6.0    # букв и секунд в одной строке субтитров


def _tool(path, *args, limit=900):
    return subprocess.run([convert.tool(), "-hide_banner", "-nostdin", "-i", path, *args], capture_output=True,
                          timeout=limit, creationflags=convert.NO_WINDOW)


def _ms(found):
    part = found[2] or "0"
    return (int(found[0]) * 60 + int(found[1])) * 1000 + int(part.ljust(3, "0")[:3])


def chapters(path):
    """[(начало в мс, название)] — главы, записанные в самом файле."""
    try:
        text = _tool(path, "-v", "error", "-f", "ffmetadata", "-", limit=30).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for block in text.split("[CHAPTER]")[1:]:
        fields = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        try:
            up, down = (int(v) for v in fields.get("TIMEBASE", "1/1000").split("/"))
            at = round(int(fields["START"]) * 1000 * up / down)
        except (KeyError, ValueError, ZeroDivisionError):
            continue
        out.append((at, re.sub(r"\\(.)", r"\1", fields.get("title", "")).strip() or f"Глава {len(out) + 1}"))
    return out if len(out) > 1 else []


def silences(path):
    """[(начало, конец)] в мс: места, где ничего не звучит."""
    try:
        text = _tool(path, "-vn", "-sn", "-map", "0:a:0", "-af", f"silencedetect=n={QUIET}dB:d={PAUSE}", "-f", "null", "-").stderr.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return []
    out, start = [], None
    for kind, value in re.findall(r"silence_(start|end): (-?[\d.]+)", text):
        if kind == "start":
            start = max(0.0, float(value))
        elif start is not None:
            a, b = start + (EDGE if start > .05 else 0), float(value) - EDGE
            if b - a > .3:
                out.append((round(a * 1000), round(b * 1000)))
            start = None
    return out


def loudness(path):
    """Во сколько раз приглушить запись, чтобы все песни звучали одинаково: 1.0 — не трогаем."""
    try:
        text = _tool(path, "-vn", "-sn", "-map", "0:a:0", "-t", "600", "-af", "ebur128=framelog=quiet", "-f", "null", "-").stderr.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return 1.0
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", text)
    if not found or float(found[-1]) < -60:
        return 1.0
    return round(min(1.0, max(.15, 10 ** ((LEVEL - float(found[-1])) / 20))), 3)


# --- слова ---------------------------------------------------------------------
class Lines:
    """Строки с временем: и слова песни, и субтитры. rows: [(начало, конец, текст, [[слово, начало, конец]] или None)] в мс.
    Время None — слова есть, а когда их поют, неизвестно."""

    def __init__(self, rows, made=False):
        self.rows, self.made = rows, made           # made — расслышали сами, а не прочитали из файла
        self.timed = bool(rows) and rows[0][0] is not None
        self.starts = [r[0] for r in rows] if self.timed else []

    def __bool__(self):
        return bool(self.rows)

    def index(self, ms):
        """Какая строка звучит (или звучала последней); -1 — ещё не началось."""
        return bisect_right(self.starts, ms) - 1 if self.timed else -1

    def at(self, ms, shift=0):
        i = self.index(ms - shift)
        return self.rows[i][2] if i >= 0 and ms - shift < self.rows[i][1] else ""

    def srt(self):
        def stamp(ms):
            return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
        return "\n".join(f"{n}\n{stamp(a)} --> {stamp(b)}\n{split(text)}\n" for n, (a, b, text, _) in enumerate(self.rows, 1))


def split(text, wide=42):
    """Длинную строку субтитров — в две примерно равные."""
    if len(text) <= wide:
        return text
    spots = [m.start() for m in re.finditer(" ", text)]
    if not spots:
        return text
    spot = min(spots, key=lambda i: abs(i - len(text) / 2) - (6 if text[i - 1] in ",.;:!?—" else 0))
    return text[:spot] + "\n" + text[spot + 1:]


def lrc(text):
    """Текст .lrc → Lines: одна строка может звучать несколько раз, внутри бывают отметки слов."""
    shift = re.search(r"\[offset:\s*([+-]?\d+)\]", text, re.I)
    shift = int(shift[1]) if shift else 0
    rows = []
    for line in text.replace("\r", "").split("\n"):
        stamps = STAMP.findall(line)
        if not stamps:
            continue
        body = STAMP.sub("", line).strip()
        words = None
        if INNER.search(body):
            parts = INNER.split(body)
            words = [[parts[i + 3].strip(), _ms(parts[i:i + 3]) - shift, 0] for i in range(1, len(parts) - 3, 4) if parts[i + 3].strip()]
            for one, two in zip(words, words[1:]):
                one[2] = two[1]
            if words:
                words[-1][2] = words[-1][1] + 600
            body = re.sub(r"\s+", " ", INNER.sub(" ", body)).strip()
        for stamp in stamps:
            rows.append([max(0, _ms(stamp) - shift), body, words if len(stamps) == 1 else None])
    rows.sort(key=lambda r: r[0])
    out = []
    for n, (at, body, words) in enumerate(rows):
        end = rows[n + 1][0] if n + 1 < len(rows) else at + 6000
        if body:
            out.append((at, end, body, words))
    return Lines(out)


def _words_of(text):
    """Слова из тега: с отметками времени или просто текст."""
    if len(STAMP.findall(text)) > 2:
        return lrc(text)
    rows = [line.strip() for line in text.replace("\r", "\n").split("\n")]
    while rows and not rows[-1]:
        rows.pop()
    return Lines([(None, None, line, None) for line in rows]) if any(rows) else None


def lyrics(path):
    """Слова песни: файл .lrc рядом, потом теги. None — слов нет."""
    stem = os.path.splitext(path)[0]
    for name in (stem + ".lrc", stem + ".LRC"):
        if os.path.isfile(name):
            from .subs import decode
            try:
                with open(name, "rb") as file:
                    found = _words_of(decode(file.read(2_000_000)))
            except OSError:
                continue
            if found:
                return found
    try:
        import mutagen
        file = mutagen.File(path)
        tags = file.tags if file is not None else None
        if not tags:
            return None
        if hasattr(tags, "getall"):
            for frame in tags.getall("SYLT"):
                if frame.format == 2 and frame.text:
                    rows = [(int(at), line.strip()) for line, at in frame.text if line.strip()]
                    if len(rows) > 2:
                        return Lines([(at, rows[n + 1][0] if n + 1 < len(rows) else at + 6000, line, None) for n, (at, line) in enumerate(rows)])
            for frame in tags.getall("USLT"):
                found = _words_of(str(frame.text))
                if found:
                    return found
            return None
        for name in ("\xa9lyr", "syncedlyrics", "lyrics", "unsyncedlyrics"):
            try:
                value = tags[name]
            except (KeyError, ValueError):
                continue
            found = _words_of(str(value[0] if isinstance(value, (list, tuple)) else value))
            if found:
                return found
    except Exception:       # битые теги не должны мешать слушать
        journal.note()
    return None


def rows(words, song=False):
    """[[слово, начало, конец]] в секундах → строки. У песни строка короче и рвётся на вдохе."""
    out, line = [], []
    wide, gap = (44, .45) if song else (WIDE, .7)

    def close():
        if line:
            out.append([round(line[0][1] * 1000), round(line[-1][2] * 1000), " ".join(w[0] for w in line),
                        [[w, round(a * 1000), round(b * 1000)] for w, a, b in line]])
            line.clear()
    for word in words:
        if line:
            size = sum(len(w[0]) + 1 for w in line)
            stop = line[-1][0][-1:] in ".!?…"
            comma = line[-1][0][-1:] in ",;:—"
            if word[1] - line[-1][2] > gap or size + len(word[0]) > wide or word[2] - line[0][1] > LONG \
                    or stop and size > 12 or comma and size > wide * .6:
                close()
        line.append(word)
    close()
    for one, two in zip(out, [*out[1:], None]):         # строка не мигает: держится чуть дольше, но не залезает на следующую
        one[1] = min(two[0] if two else one[1] + 900, max(one[1] + 500, one[0] + 1100))
    return Lines([tuple(r) for r in out], made=True)


# --- расслышанное храним: второй раз слушать незачем --------------------------------
def _kept(path):
    try:
        about = os.stat(path)
    except OSError:
        return None
    name = hashlib.sha1(f"{os.path.abspath(path)}|{about.st_size}|{int(about.st_mtime)}".encode("utf-8", "replace")).hexdigest()[:20]
    return os.path.join(str(data_dir()), "player-words", name + ".json")


def keep(path, words):
    target = _kept(path)
    if target:
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as file:
                json.dump(words, file, ensure_ascii=False)
        except OSError:
            pass


def kept(path, song=False):
    target = _kept(path)
    try:
        with open(target, encoding="utf-8") as file:
            return rows(json.load(file), song)
    except (OSError, ValueError, TypeError, IndexError):
        return None
