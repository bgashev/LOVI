"""«Плашки по шагам»: ноты и разбор трека прямо в разговоре LOVI AI. Без Qt.

pick: {"task", "level", "net", "full", "shift", "piano"}. next_step говорит, какую плашку показать,
work делает всё долгое: разбор, ноты, транспонирование."""
import copy
import hashlib
import os
import re
import struct

import numpy as np

from .. import toolwork, voice
from ..analysis import apart, backing, beatnet, chordnet, dsp, engine, model, pianonet, rechord, songnet, transcribe
from ..analysis.score import arrange, harmony, piano, styles

MEDIA = (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".aac", ".wma", ".aiff", ".mp4", ".mkv",
         ".mov", ".webm", ".avi", ".m4v")
# (ключ, название, пояснение)
TASKS = (("notes", "Ноты", "Партитура для фортепиано"),
         ("chords", "Аккорды", "По тактам и разделам"),
         ("info", "Разбор трека", "Темп, тональность, форма"),
         ("midi", "MIDI", "Услышанные ноты для DAW"),
         ("minus", "Минус", "Убрать голос"),
         ("all", "Всё сразу", "Разбор, ноты и MIDI"))
NAMES = {key: name for key, name, _ in TASKS}
LEVELS = tuple(arrange.LEVELS.items())
KEEP_WAV = 12
STYLE_WORDS = (("jazz", r"\bджаз|\bjazz|\bсвинг"), ("classic", r"\bкласси(к|ч)"), ("bossa", r"\bбосс?а\b|\bбоссанов|\bбосс[ауе]-?\s?нов|\bbossa"),
               ("lofi", r"\bлоу?-?\s?фай|\blo-?\s?fi\b"), ("rock", r"\bрок(е|а|овы\w+|ово\w+)?\b|\brock\b"),
               ("pop", r"\bпоп(с\w+)?\b|\bpop\b"))


# --- что просят ---------------------------------------------------------------------------
def asked(question):
    """Начальный выбор по словам человека или None, если это не про ноты и разбор."""
    text = " " + (question or "").lower().replace("ё", "е") + " "
    if re.match(r"\s*(как|почему|зачем|что такое|где)\b", text):
        return None
    if re.search(r"\b(ноты|нот\b|нотн|партитур|сними на слух)", text):
        task = "notes"
    elif re.search(r"\bаккорд", text):
        task = "chords"
    elif re.search(r"(тональност|темп\b|\bbpm\b|\bбпм\b|проанализируй|анализ (трек|песн|аудио|звук)|"
                   r"разбор|разбери (трек|песн|музык))", text):
        task = "info"
    elif re.search(r"(\bв midi\b|\bв миди\b|сделай (midi|миди))", text):
        task = "midi"
    else:
        return None
    pick = {"task": task, "level": 6, "net": "fast", "full": True, "shift": 0, "piano": None}
    for word, level in (("аккомпанемент", 6), ("арпедж", 6), ("аккордами", 5), ("прост", 5), ("легк", 5)):
        if word in text:
            pick["level"] = level
    pick["style"] = next((key for key, words in STYLE_WORDS if re.search(words, text)), "pop")
    if pick["style"] != "pop":          # стиль есть только у аккомпанемента
        pick["level"] = 6
    return pick


def next_step(done, pick):
    """Какую плашку показать после done; "" — пора делать."""
    task = pick["task"]
    if done == "task":
        return "level" if task in ("notes", "all") else ""
    return ""


def needs_ears(pick):
    """Будет ли слушать ноты нейросеть: оба вида строятся по аккордам, ей делать нечего."""
    return False


def title(pick):
    if pick["task"] not in ("notes", "all"):
        return NAMES[pick["task"]]
    words = [dict(LEVELS)[arrange.level_of(pick["level"])]]
    style = styles.style_of(pick.get("style"))
    if style != "pop" and arrange.level_of(pick["level"]) == 6:
        words.append(styles.NAMES[style].lower())
    return f"{NAMES[pick['task']]}: " + ", ".join(words)


# --- на что похожа запись -----------------------------------------------------------------
def kind(pick):
    """Подпись вида под названием: «Аккомпанемент · Джаз»."""
    level, style = arrange.level_of(pick["level"]), styles.style_of(pick.get("style"))
    return dict(LEVELS)[level] + (f" · {styles.NAMES[style]}" if level == 6 and style != "pop" else "")


def looks_like_piano(audio):
    """Догадка по началу записи: похоже ли на один рояль. audio — (2, N) при 44100 Гц.

    У рояля мало верхов, тон чистый, а после удара звук только затухает."""
    low = dsp.halve(np.asarray(audio, np.float32).mean(axis=0))
    rate = dsp.RATE // 2
    loud = np.flatnonzero(np.abs(low) > .01)
    if not len(loud):
        return False
    low = low[loud[0]:loud[0] + 30 * rate]
    size, hop = 2048, 512
    if len(low) < rate * 4:
        return False
    frames = np.lib.stride_tricks.sliding_window_view(low, size)[::hop]
    power = np.abs(np.fft.rfft(frames * np.hanning(size), axis=1)) ** 2
    level = power.sum(axis=1)
    alive = level > level.max() * 1e-4
    freqs = np.fft.rfftfreq(size, 1 / rate)
    high = power[alive][:, freqs > 5000].sum() / (power[alive].sum() + 1e-12)
    band = power[alive][:, (freqs > 100) & (freqs < 5000)] + 1e-9
    flat = np.median(np.exp(np.log(band).mean(axis=1)) / band.mean(axis=1))
    smooth = np.convolve(np.sqrt(level), np.ones(5) / 5, "same")
    falling = np.mean(np.diff(smooth)[alive[1:]] < 0)
    return bool(high < .02 and flat < .12 and falling > .6)


def listen_start(path):
    """Прочитать начало и угадать, рояль ли это."""
    return looks_like_piano(voice.read_audio(path)[:, :voice.RATE * 45])


# --- транспонирование ---------------------------------------------------------------------
def _shifted(value, steps):
    """«Am7/E» на steps полутонов; непонятное остаётся как было."""
    head, slash, tail = str(value).partition("/")
    found = model.parse(head)
    if not found:
        return value
    out = model.NAMES[(found[0] + steps) % 12] + found[1]
    bass = model.parse(tail)
    if slash:
        out += "/" + (model.NAMES[(bass[0] + steps) % 12] + bass[1] if bass else tail)
    return out


def transpose(result, steps):
    """Копия разбора на steps полутонов: аккорды, тональности и услышанные ноты."""
    out = copy.deepcopy(result)
    if not steps:
        return out
    for item in out["chords"] + out["parts"] + out.get("devs", []):
        item["val"] = _shifted(item["val"], steps)
        if item.get("alt"):
            item["alt"] = [_shifted(v, steps) for v in item["alt"]]
    for slot in ("heard", "heard_piano", "heard_song"):
        for hand in ("voice", "back"):
            for note in (out.get(slot) or {}).get(hand, []):
                note[2] = int(note[2]) + steps
        moved = (out.get(slot) or {}).get("hands")
        if moved:
            out[slot]["hands"] = {f"{start}|{int(midi) + steps}": hand for (start, midi), hand in
                                  ((key.split("|"), hand) for key, hand in moved.items())}
    return out


# --- MIDI ---------------------------------------------------------------------------------
def midi(score):
    """Ноты партитуры одним MIDI-файлом (то же, что играет «Слушать»)."""
    ppq = 480
    notes, _ = piano.events(score, live=False)
    events = []
    for at, seconds, pitch, velocity in notes:
        start = round(at * score.bpm / 60 * ppq)
        stop = max(start + 1, round((at + seconds) * score.bpm / 60 * ppq))
        force = max(1, min(127, round(velocity * 127)))
        events.append((start, 1, bytes([0x90, pitch, force])))
        events.append((stop, 0, bytes([0x80, pitch, 0])))
    body = bytearray(b"\x00\xff\x51\x03" + round(60e6 / score.bpm).to_bytes(3, "big"))
    body += bytes([0, 255, 0x58, 4, score.size, 2, 24, 8])
    last = 0
    for at, _, data in sorted(events, key=lambda e: e[:2]):
        body += model._length(at - last) + data
        last = at
    body += b"\x00\xff\x2f\x00"
    return b"MThd" + struct.pack(">IHHH", 6, 0, 1, ppq) + b"MTrk" + struct.pack(">I", len(body)) \
        + bytes(body)


# --- долгая часть -------------------------------------------------------------------------
def analysed(path, home, progress, cancelled):
    """(звук, разбор). Разбор общий с «Анализом звука»: тот открывает его мгновенно."""
    progress(0.0, "Читаю файл")
    target = model.session(home, path)
    result, audio = model.load(target), None
    if result is not None:
        model.prepare(result)
    if result is None:
        try:        # в отдельном процессе: чат в это время не дёргается
            result, audio = apart.run("read", {"path": path, "bpm": None}, None, progress, cancelled)
            result = model.prepare(result)
            model.save(target, result)
            return audio, result
        except apart.Unavailable:
            pass
    audio = voice.read_audio(path)[:, :engine.LONGEST * dsp.RATE]
    if result is None:
        try:
            result = model.prepare(engine.analyze(
                audio, progress, cancelled, grid=beatnet.maker(progress, cancelled),
                chords=chordnet.maker(progress, cancelled)))
        except engine.Cancelled:
            raise toolwork.Cancelled()
        except engine.TooShort as problem:
            raise toolwork.Failed(f"не получилось разобрать: {problem}")
        model.save(target, result)
    return audio, result


def work(path, home, pick, progress=lambda *_: None, cancelled=lambda: False):
    """Всё долгое. Возвращает {"result", "score"}; score нет, если ноты не просили."""
    ears = needs_ears(pick)
    share = .4 if ears else .85

    def part(a, b):
        return lambda v, line="": progress(a + (b - a) * v, line)

    audio, result = analysed(path, home, part(0, share), cancelled)
    if ears:
        slot = transcribe.slot(pick["net"])
        if not transcribe.ready(result, pick["net"]):
            result[slot] = apart.listen(audio, pick["net"], backing.cache(model.session(home, path)),
                                        part(share, .9), cancelled, transcribe.guide(result))
            model.save(model.session(home, path), result)
    if cancelled():
        raise toolwork.Cancelled()
    if ears and result.get(transcribe.slot(pick["net"])):
        heard = result[transcribe.slot(pick["net"])]
        try:
            rechord.apply(result, heard, transcribe.TRUST[pick["net"]])
        except (KeyError, TypeError, ValueError):
            pass   # поправка аккордов — помощь: её сбой не должен ронять разбор
    result = transpose(result, pick["shift"])
    score = None
    if pick["task"] in ("notes", "all", "midi"):
        progress(.92, "Раскладываю ноты")
        how = {"net": pick["net"], "full": pick["full"], "style": pick.get("style", "pop")}
        score = arrange.arrange(result, pick["level"], **how)
        if not score.measures:
            raise toolwork.Failed("в разборе нет ни одного аккорда")
    return {"result": result, "score": score}


def sound(score, folder, progress=lambda *_: None, cancelled=lambda: False):
    """Партитура → WAV для кнопки «Слушать». Старые такие файлы подчищаются."""
    os.makedirs(folder, exist_ok=True)
    audio, _ = piano.render(score, progress, cancelled)
    digest = hashlib.sha1(midi(score)).hexdigest()[:16]
    target = os.path.join(folder, f"chat-{digest}.wav")
    voice.write_audio(audio, target, "wav")
    old = sorted((os.path.join(folder, n) for n in os.listdir(folder)
                  if n.startswith("chat-") and n.endswith(".wav")), key=os.path.getmtime)
    for extra in old[:-KEEP_WAV]:
        try:
            os.remove(extra)
        except OSError:
            pass
    return target


def chord_wave(name, folder):
    """WAV с одним аккордом (нажали на плашку аккорда) или None."""
    chord = harmony.read(name)
    bank = piano.available()
    if not chord or not bank:
        return None
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, "chord-" + hashlib.sha1(name.encode()).hexdigest()[:10] + ".wav")
    if not os.path.isfile(target):
        pitches = [36 + chord.low] + [60 + chord.root + t for t in chord.tones]
        pieces = [piano.tone(p, 1.5, .62, bank) for p in pitches]
        out = np.zeros((2, max(x.shape[1] for x in pieces)), np.float32)
        for piece in pieces:
            out[:, :piece.shape[1]] += piece
        peak = float(np.abs(out).max())
        voice.write_audio(out * (.8 / peak if peak else 1), target, "wav")
    return target


# --- что показать в карточке --------------------------------------------------------------
def summary(result):
    """Паспорт трека и аккорды по разделам: только простые значения, кладётся в чат."""
    keys = list(dict.fromkeys(p["val"] for p in result["parts"] if model.parse(p["val"])))
    seconds = int(result["duration"])
    sections = []
    for start, end, name, _ in result.get("sections") or [(0, result["duration"], "Весь трек", "A")]:
        names = []
        for chord in result["chords"]:
            inside = start - .2 <= chord["start"] < end - .2
            if inside and model.parse(chord["val"]) and (not names or names[-1] != chord["val"]):
                names.append(chord["val"])
        if names:
            sections.append([name, names[:8]])
    return {"key": keys[0] if keys else "?", "keys": keys,
            "bpm": str(result["bpm"]["val"]), "meter": f"{result.get('size', 4)}/4",
            "length": f"{seconds // 60}:{seconds % 60:02d}", "sections": sections[:6]}


def told(pick, info, name):
    """Что запомнит разговор: по этому модель может отвечать на вопросы о треке."""
    chords = "; ".join(f"{part}: {' '.join(names)}" for part, names in info["sections"])
    shift = f", переложено на {pick['shift']} полутонов" if pick["shift"] else ""
    return (f"(сделано инструментом LOVI: {title(pick)} по файлу {name}{shift}. Тональность "
            f"{', '.join(info['keys']) or 'не определена'}, темп {info['bpm']}, размер {info['meter']}. "
            f"Аккорды: {chords})")


def ready(pick):
    """Что ещё придётся скачать перед работой, словами."""
    if needs_ears(pick) and pick["net"] == "piano" and not pianonet.ready():
        return f"Разово скачаю {pianonet.MEGABYTES} МБ"
    if needs_ears(pick) and pick["net"] == "song" and not songnet.ready():
        return f"Разово скачаю {songnet.MEGABYTES} МБ. {songnet.TERMS}"
    return ""
