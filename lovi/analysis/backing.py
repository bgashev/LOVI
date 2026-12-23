"""Разбор гармонии без вокала: минус той же нейросетью, что и в «Удалить голос».

Минус считается один раз и лежит рядом с сохранёнными разборами: повторное включение мгновенное.
Правки человека переезжают между разборами «с вокалом» и «без вокала». Без Qt."""
import copy
import os
import threading
import wave
from pathlib import Path

import numpy as np

from .. import toolwork, voice

KEEP = 8          # столько минусов храним на диске
HARDLY = .015     # доля энергии голоса, меньше которой его считай что нет
ONLY = .88        # а больше этой — кроме голоса почти ничего: гармонию без него не судить


def cache(session_file):
    """Где лежит минус для разбора, сохранённого в session_file."""
    return os.path.splitext(session_file)[0] + "-minus.wav"


def share(mix, minus):
    """Какая часть энергии записи приходится на голос, 0…1."""
    total = float(np.square(mix, dtype=np.float64).sum())
    return float(np.square(mix - minus, dtype=np.float64).sum()) / total if total else 0.0


def write(audio, target):
    """16 бит, атомарно: оборванный файл не должен выглядеть готовым."""
    os.makedirs(os.path.dirname(target), exist_ok=True)
    part = target + ".tmp"
    with wave.open(part, "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(voice.RATE)
        out.writeframes((np.clip(audio.T, -1, 1) * 32767).astype("<i2").tobytes())
    os.replace(part, target)


def read(source, length):
    """Сохранённый минус той же длины, что оригинал; None, если его нет или он не тот."""
    try:
        with wave.open(source, "rb") as file:
            if (file.getnchannels(), file.getsampwidth(), file.getframerate(),
                    file.getnframes()) != (2, 2, voice.RATE, length):
                return None
            raw = file.readframes(length)
    except (OSError, EOFError, wave.Error):
        return None
    if len(raw) != length * 4:
        return None
    return (np.frombuffer(raw, "<i2").reshape(-1, 2).T / 32767).astype(np.float32)


def prune(folder, keep=KEEP):
    old = sorted(Path(folder).glob("*-minus.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in old[keep:]:
        path.unlink(missing_ok=True)


BUSY = threading.Lock()     # вокал убирают один раз: второй, кому он нужен, ждёт готового


def make(audio, target, progress=lambda *_: None, cancelled=lambda: False, remove=None):
    while not BUSY.acquire(timeout=.2):
        if cancelled():
            raise toolwork.Cancelled()
        progress(.15, "Убираю вокал")
    try:
        return _make(audio, target, progress, cancelled, remove)
    finally:
        BUSY.release()


def _make(audio, target, progress, cancelled, remove):
    """Минус для audio (2, N). remove(audio, progress, cancelled) — подмена нейросети в проверках."""
    saved = read(target, audio.shape[1])
    if saved is not None:
        return saved
    if remove is None:
        if not voice.ready():
            voice.fetch(lambda v: progress(v * .15, "Качаю нейросеть (64 МБ)"), cancelled)
        model = voice.open_model()
        net = lambda piece: voice.minus_of(piece, model)
        remove = lambda mix, step, stop: voice.separate(mix, net, step, stop)
    progress(.15, "Убираю вокал")
    minus = remove(audio, lambda v: progress(.15 + .85 * v, "Убираю вокал"), cancelled)
    if cancelled():
        raise toolwork.Cancelled()
    try:
        write(minus, target)
        prune(os.path.dirname(target))
    except OSError:
        pass  # места нет: минус поживёт в памяти, разбор всё равно получится
    return minus


def verdict(part):
    """Что сказать человеку про долю голоса: "" — всё в порядке."""
    if part < HARDLY:
        return "Голоса в записи почти нет: разбор без вокала даст то же самое."
    if part > ONLY:
        return "Кроме голоса тут почти ничего: без него гармонию определить не по чему."
    return ""


def _overlay(items, own):
    """Вставить проверенный человеком участок поверх найденных, подрезав соседей."""
    out = []
    for item in items:
        if item["end"] <= own["start"] + .01 or item["start"] >= own["end"] - .01:
            out.append(item)
            continue
        if item["start"] < own["start"] - .01:
            out.append({**copy.deepcopy(item), "end": own["start"]})
        if item["end"] > own["end"] + .01:
            out.append({**copy.deepcopy(item), "start": own["end"]})
    out.append(copy.deepcopy(own))
    out.sort(key=lambda m: m["start"])
    for item in out:
        if item is not own and "orig" in item and item["st"] != "ok":
            item["orig"] = {k: item[k] for k in ("start", "end", "val", "st")}
    return out


def carry(source, target):
    """Перенести из source в target всё, что общее или проверено человеком. Меняет и возвращает target."""
    for name in ("bpm", "meters"):
        target[name] = copy.deepcopy(source[name])
    if source["a4"]["st"] == "ok":
        target["a4"] = copy.deepcopy(source["a4"])
    for name in ("chords", "parts"):
        for item in source[name]:
            if item["st"] == "ok":
                target[name] = _overlay(target[name], item)
    return target


def _at(items, t):
    return next((m["val"] for m in items if m["start"] <= t < m["end"]), "")


def differences(one, two):
    """Где аккорды двух разборов расходятся: [(начало, конец, в первом, во втором)]."""
    edges = list(one["beats"]) + [one["duration"]]
    out = []
    for a, b in zip(edges, edges[1:]):
        x, y = _at(one["chords"], (a + b) / 2), _at(two["chords"], (a + b) / 2)
        if x == y:
            continue
        if out and abs(out[-1][1] - a) < .01 and out[-1][2:] == (x, y):
            out[-1] = (out[-1][0], b, x, y)
        else:
            out.append((a, b, x, y))
    return out


def sung_parts(mix, minus, sections):
    """Какая доля каждого раздела — голос: [0…1 по разделам]."""
    out = []
    for start, end, *_ in sections:
        a, b = int(start * voice.RATE), int(end * voice.RATE)
        out.append(share(mix[:, a:b], minus[:, a:b]) if b > a else 0.0)
    return out


def name_by_voice(sections, shares):
    """Названия с учётом голоса: где не поют — вступление, проигрыш или концовка;
    где поют — это уже не они."""
    if not shares or max(shares) < .08:      # инструментальная запись: голос ничего не подскажет
        return sections
    quiet = [part < max(.03, max(shares) * .12) for part in shares]
    out = []
    for i, (start, end, name, letter) in enumerate(sections):
        base = name.rstrip(" 0123456789")
        if quiet[i]:
            before = all(quiet[:i])
            after = all(quiet[i:])
            base = "Вступление" if before else "Концовка" if after else "Проигрыш"
        elif base in ("Вступление", "Финал", "Проигрыш", "Концовка"):
            base = "Куплет" if i < len(sections) / 2 else "Часть " + letter
        out.append([start, end, base, letter])
    return number(out)


def number(sections):
    """«Куплет 1», «Куплет 2»: номера только там, где названий несколько."""
    bases = [s[2].rstrip(" 0123456789") if not s[2].startswith("Часть") else s[2] for s in sections]
    seen, out = {}, []
    for (start, end, _, letter), base in zip(sections, bases):
        seen[base] = seen.get(base, 0) + 1
        numbered = bases.count(base) > 1 and not base.startswith("Часть")
        out.append([start, end, f"{base} {seen[base]}" if numbered else base, letter])
    return out
