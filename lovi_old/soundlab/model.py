"""Правка звука без окна: куски ленты, музыка под голосом, сведение и сохранение.

Время в правке — секунды при обычной скорости. То, что слышно, и то, что сохраняется, собирает один и тот же Mix."""
import math
import os
import subprocess
import tempfile
import uuid
from bisect import bisect_right

import numpy as np

from .. import convert, toolwork
from ..analysis.stems import RATE, blend

LEAST = .1                    # кусок короче не бывает
FINE = 800                    # значений волны на секунду
STEP = 40                     # столько раз в секунду меняется громкость музыки под голосом
GOAL = -14.0                  # LUFS: как для соцсетей и радио
SNAP = .003                   # с: на стыке разных мест звук гаснет и появляется, чтобы не щёлкнуло
TAIL = 2.2                    # с: музыка после последнего слова
LOUDEST = 1.5
BLANK = {"tape": [], "lead": 0.0, "music": None, "voice": 1.0, "level": 1.0, "duck": .75, "ducks": True,
         "even": False, "noise": False, "mono": False, "speed": 1.0}


def piece(src, a, b, **more):
    return {"id": uuid.uuid4().hex[:8], "src": src, "a": a, "b": b, "g": 1.0, "fi": 0.0, "fo": 0.0, **more}


def blank():
    return {**BLANK, "tape": []}


def long(p):
    return p["b"] - p["a"]


def starts(state, duo=False):
    """[(начало на ленте, кусок)]"""
    at, out = state["lead"] if duo else 0.0, []
    for p in state["tape"]:
        out.append((at, p))
        at += long(p)
    return out


def tape_length(state):
    return sum(map(long, state["tape"]))


def total(state, duo=False):
    if not duo:
        return tape_length(state)
    music = state["music"]
    voice = state["lead"] + tape_length(state) if state["tape"] else 0.0
    return max(voice, music["at"] + long(music) if music else 0.0)


def fades(p):
    """Плавные края не длиннее куска."""
    fi = min(max(p["fi"], 0.0), long(p))
    return fi, min(max(p["fo"], 0.0), long(p) - fi)


def split(tape, second):
    """Разрезать ленту в этой секунде. Номер правого куска или None, если линия на стыке."""
    at = 0.0
    for n, p in enumerate(tape):
        if at + LEAST <= second <= at + long(p) - LEAST:
            fi, fo = fades(p)
            middle = p["a"] + second - at
            right = {**p, "id": uuid.uuid4().hex[:8], "a": middle, "fi": 0.0, "fo": min(fo, p["b"] - middle)}
            tape[n] = {**p, "b": middle, "fi": min(fi, middle - p["a"]), "fo": 0.0}
            tape.insert(n + 1, right)
            return n + 1
        at += long(p)
    return None


def cut_out(tape, a, b, keep=False):
    """Убрать с ленты отрезок a…b или, наоборот, оставить только его."""
    out, at = [], 0.0
    for p in tape:
        end = at + long(p)
        parts = [(max(at, a), min(end, b))] if keep else [(at, min(end, a)), (max(at, b), end)]
        for x, y in parts:
            if y - x > .02:
                one = {**p, "id": p["id"] if not out or out[-1]["id"] != p["id"] else uuid.uuid4().hex[:8], "a": p["a"] + x - at, "b": p["a"] + y - at}
                one["fi"], one["fo"] = p["fi"] if x == at else 0.0, p["fo"] if y == end else 0.0
                out.append(one)
        at = end
    return out


# --- исходники ------------------------------------------------------------------------
class Base:
    """Распакованный звук: лежит на диске и читается кусками, память не растёт с длиной."""

    def __init__(self, sound, peak=None, body=None, blocks=None):
        self.sound, self.peak, self.body, self.blocks = sound, peak, body, blocks


def chain(noise, speed):
    line = []
    if noise:
        line += ["highpass=f=70", "afftdn=nr=24:nf=-38:tn=1"]
    if abs(speed - 1) > .001:
        line.append(f"atempo={speed:.3f}")
    return ",".join(line) or "anull"


def decode(path, folder, noise=False, speed=1.0, cancelled=lambda: False):
    """Base целиком; уровни и громкость считаем только у обычной скорости: волна от скорости не меняется."""
    handle, target = tempfile.mkstemp(suffix=".pcm", dir=folder)
    os.close(handle)
    run = subprocess.run([convert.tool(), "-y", "-v", "error", "-nostdin", "-i", path, "-map", "0:a:0", "-vn", "-af", chain(noise, speed),
                          "-f", "s16le", "-ac", "2", "-ar", str(RATE), target], capture_output=True, creationflags=convert.NO_WINDOW)
    size = os.path.getsize(target)
    if run.returncode or size < 4:
        raise toolwork.Failed("не получается прочитать звук")
    sound = np.memmap(target, np.int16, "r", shape=(size // 4, 2))
    return Base(sound, *measure(sound, cancelled)) if abs(speed - 1) < .001 else Base(sound)


def measure(sound, cancelled=lambda: False):
    """(пики, средний уровень, энергия по 100 мс для LUFS)."""
    from ..voicelab import loud_blocks
    step = RATE / FINE
    count = max(1, int(len(sound) / step))
    peak, body, blocks = np.zeros(count, np.float32), np.zeros(count, np.float32), []
    block = FINE * 20
    for a in range(0, count, block):
        if cancelled():
            raise toolwork.Cancelled()
        b = min(count, a + block)
        edges = (np.arange(a, b) * step).astype(int)
        part = np.asarray(sound[edges[0]:int(b * step)], np.float32) / 32768
        if not len(part):
            break
        top = np.abs(part).max(axis=1)
        cuts = np.minimum(edges - edges[0], len(top) - 1)
        peak[a:b] = np.maximum.reduceat(top, cuts)
        body[a:b] = np.sqrt(np.add.reduceat(top ** 2, cuts) / np.maximum(1, np.diff(np.append(cuts, len(top)))))
        blocks.append(loud_blocks(part.T))
    return peak, body, np.concatenate(blocks) if blocks else np.zeros(0)


def lift(base, p):
    """Во сколько раз усилить кусок, чтобы он звучал с нужной громкостью."""
    from ..voicelab import loud_total
    if base is None or base.blocks is None:
        return 1.0
    part = base.blocks[int(p["a"] * 10):max(int(p["a"] * 10) + 1, math.ceil(p["b"] * 10))]
    now = loud_total(part if len(part) >= 4 else base.blocks)
    return 1.0 if now is None else 10 ** (min(18.0, max(-18.0, GOAL - now)) / 20)


def levels(base, p, count):
    """count столбиков волны куска, 0…1, без громкости и краёв."""
    if base is None or base.peak is None or count < 1:
        return np.zeros(max(0, count), np.float32)
    edges = np.clip(np.linspace(p["a"] * FINE, p["b"] * FINE, count + 1), 0, len(base.peak) - 1).astype(int)
    return np.maximum.reduceat(base.peak, edges[:-1]) if count > 1 else base.peak[edges[0]:edges[1] + 1].max(keepdims=True)


def envelope(p, t):
    """Громкость куска в его секундах t: ползунок и плавные края."""
    fi, fo = fades(p)
    out = np.full(np.shape(t), p["g"], np.float32)
    if fi:
        out *= np.clip(np.asarray(t) / fi, 0, 1)
    if fo:
        out *= np.clip((long(p) - np.asarray(t)) / fo, 0, 1)
    return out


# --- музыка под голосом -----------------------------------------------------------------
def duck_line(state, base_of):
    """Громкость музыки по STEP значений в секунду: под словами тише, в паузах возвращается. Чуть раньше первого слова."""
    count = max(1, math.ceil(total(state, True) * STEP) + 1)
    if not state["ducks"] or not state["tape"]:
        return np.ones(count, np.float32)
    loud = np.zeros(count, np.float32)
    for at, p in starts(state, True):
        base = base_of(p["src"]) if p["src"] else None
        if base is None or base.body is None:
            continue
        n = max(1, round(long(p) * STEP))
        edges = np.clip(np.linspace(p["a"] * FINE, p["b"] * FINE, n + 1), 0, len(base.body) - 1).astype(int)
        part = np.maximum.reduceat(base.body, edges[:-1]) if n > 1 else base.body[edges[:1]]
        part = part * envelope(p, np.arange(n) / STEP)
        first = round(at * STEP)
        room = min(n, count - first)
        loud[first:first + room] = np.maximum(loud[first:first + room], part[:room])
    top = float(np.quantile(loud[loud > 0], .95)) if (loud > 0).any() else 0.0
    said = np.flatnonzero(loud > max(.01, top * .14))
    talk = np.zeros(count + 1, np.int32)
    before, hold = round(.18 * STEP), round(.42 * STEP)
    np.add.at(talk, np.maximum(0, said - before), 1)
    np.add.at(talk, np.minimum(count, said + hold), -1)
    goal = np.where(np.cumsum(talk[:-1]) > 0, 1 - state["duck"], 1.0).tolist()
    out, now = [], 1.0
    for want in goal:
        now += (want - now) * (.24 if want < now else .07)
        out.append(now)
    return np.asarray(out, np.float32)


def last_word(state, base_of):
    """Секунда, на которой кончается речь."""
    end = state["lead"] + tape_length(state)
    for at, p in reversed(starts(state, True)):
        base = base_of(p["src"]) if p["src"] else None
        if base is None or base.body is None:
            continue
        part = base.body[int(p["a"] * FINE):int(p["b"] * FINE)]
        loud = np.flatnonzero(part > max(.01, float(part.max(initial=0)) * .08))
        if len(loud):
            return float(at + (loud[-1] + 1) / FINE)
    return end


# --- сведение -----------------------------------------------------------------------------
class Span:
    def __init__(self, base, first, at, count, gain, fi, fo, duck=False):
        self.base, self.first, self.at, self.count, self.gain, self.fi, self.fo, self.duck = base, first, at, count, gain, fi, fo, duck
        self.end = at + count


class Mix:
    """Весь итог как массив (N, 2): любой отрезок собирается на лету, поэтому часовая запись не копируется."""

    def __init__(self, spans, length, duck=None, speed=1.0, mono=False):
        self.spans, self.length, self.duck, self.speed, self.mono = sorted(spans, key=lambda s: s.at), length, duck, speed, mono
        self.firsts = [s.at for s in self.spans]

    def __len__(self):
        return self.length

    def __getitem__(self, cut):
        a = max(0, cut.start or 0)
        b = max(a, min(self.length, self.length if cut.stop is None else cut.stop))
        out = np.zeros((b - a, 2), np.float32)
        for s in self.spans[:bisect_right(self.firsts, b)]:
            low, high = max(a, s.at), min(b, s.end)
            if high <= low:
                continue
            got = np.asarray(s.base[s.first + low - s.at:s.first + high - s.at], np.float32)
            if not len(got):
                continue
            level = np.full(len(got), s.gain, np.float32)
            spot = np.arange(low - s.at, low - s.at + len(got), dtype=np.float32)
            if s.fi:
                level *= np.clip(spot / s.fi, 0, 1)
            if s.fo:
                level *= np.clip((s.count - spot) / s.fo, 0, 1)
            if s.duck and self.duck is not None:
                level *= np.interp((spot + s.at) * self.speed * STEP / RATE, np.arange(len(self.duck)), self.duck)
            out[low - a:low - a + len(got)] += got * level[:, None]
        if self.mono:
            out[:] = out.mean(axis=1, keepdims=True)
        return out


def needs(state, duo=False):
    """Какие распакованные звуки нужны: {(исходник, без шума, скорость)}. Шум убираем у голоса, музыку не трогаем."""
    speeds = {1.0, round(state["speed"], 3)}
    out = {(p["src"], state["noise"], s) for p in state["tape"] if p["src"] for s in speeds}
    if duo and state["music"]:
        out |= {(state["music"]["src"], False, s) for s in speeds}
    return out


def mix(state, bases, duo=False):
    """Mix или None, если какой-то звук ещё распаковывается."""
    if not needs(state, duo) <= set(bases):
        return None
    speed, noise = round(state["speed"], 3), state["noise"]
    k = RATE / speed
    spans, line = [], starts(state, duo)

    def put(p, at, clean, gain, duck=False, before=None, after=None):
        fi, fo = fades(p)
        close = lambda one, end, start: one is not None and one["src"] == p["src"] and abs(one[end] - p[start]) < 1e-4
        fi = fi or (0 if close(before, "b", "a") or p["a"] < .001 else SNAP)
        fo = fo or (0 if close(after, "a", "b") else SNAP)
        if state["even"]:
            gain *= lift(bases[(p["src"], clean, 1.0)], p)
        first = round(at * k)
        spans.append(Span(bases[(p["src"], clean, speed)].sound, round(p["a"] * k), first, round((at + long(p)) * k) - first, p["g"] * gain, fi * k, fo * k, duck))
    for n, (at, p) in enumerate(line):
        if p["src"]:
            put(p, at, noise, state["voice"] if duo else 1.0, before=line[n - 1][1] if n else None, after=line[n + 1][1] if n + 1 < len(line) else None)
    duck = None
    if duo and state["music"]:
        put(state["music"], state["music"]["at"], False, state["level"], True)
        duck = duck_line(state, lambda src: bases.get((src, noise, 1.0)))
    return Mix(spans, round(total(state, duo) * k), duck, speed, state["mono"])


# --- сохранение -----------------------------------------------------------------------------
def untouched(state, duo, length_of, path_of, ext):
    """Ничего не меняли: один файл целиком и в том же виде."""
    p = state["tape"][0] if len(state["tape"]) == 1 else None
    return bool(p and p["src"] and plain(state, duo) and p["a"] < .02 and p["b"] > length_of(p["src"]) - .02
                and os.path.splitext(path_of(p["src"]))[1].lower() == "." + ext)


def plain(state, duo):
    """Один кусок без обработки: такой в своём формате сохраняется без потерь."""
    if len(state["tape"]) != 1 or duo and state["music"]:
        return False
    p = state["tape"][0]
    return bool(p["src"] and abs(p["g"] - 1) < .001 and not p["fi"] and not p["fo"] and not any(state[k] for k in ("even", "noise", "mono"))
                and abs(state["speed"] - 1) < .001 and (not duo or abs(state["voice"] - 1) < .001 and state["lead"] < .01))


def export(state, bases, duo, path_of, first, ext, folder, progress=lambda *_: None, cancelled=lambda: False):
    """Готовый файл. first — исходник, от которого имя и подписи песни."""
    source = path_of(first)
    if plain(state, duo):
        p = state["tape"][0]
        return toolwork.export_edit(path_of(p["src"]), {**toolwork.EDIT, "a": p["a"], "b": p["b"]}, ext, folder, progress, cancelled)
    line = mix(state, bases, duo)
    if line is None:
        raise toolwork.Failed("звук ещё готовится, подожди немного")
    if len(line) < RATE * LEAST:
        raise toolwork.Failed("сохранять нечего")
    target = toolwork.draft(folder, ext)
    command = [convert.tool(), "-y", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "pipe:0", "-i", source,
               "-map", "0:a", "-map_metadata", "1", "-c:a", *toolwork.AUDIO_CODECS[ext]]
    command += (["-ac", "1"] if state["mono"] else []) + (["-movflags", "+faststart"] if ext == "m4a" else []) + [target]
    run = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=convert.NO_WINDOW)
    try:
        for a in range(0, len(line), RATE * 4):
            if cancelled():
                raise toolwork.Cancelled()
            size = min(RATE * 4, len(line) - a)
            try:
                run.stdin.write(blend({"all": line}, {"all": 1.0}, {}, a, size).astype("<f4").tobytes())
            except OSError:
                break
            progress((a + size) / len(line))
        run.stdin.close()
        problem = run.stderr.read()
        if run.wait() or not os.path.getsize(target):
            raise toolwork.Failed(problem.decode(errors="replace").strip()[-120:] or "не получилось сохранить")
        ready = toolwork.free_path(folder, os.path.splitext(os.path.basename(source))[0] + (" — сведение" if duo and state["music"] else " — правка"), ext)
        os.replace(target, ready)
        return ready
    finally:
        if run.poll() is None:
            run.kill()
            run.wait()
        run.stderr.close()
        if os.path.exists(target):
            os.remove(target)
