"""Слова и доли с точным временем: по ним Cut стирает речь текстом, ставит субтитры и режет под музыку."""
import re

import numpy as np

from ..toolwork import Cancelled, Failed


def join(tokens, times, end):
    """Кусочки слов с временем → [[слово, начало, конец]]. Пробел или «▁» в начале кусочка — новое слово."""
    out = []
    for token, at in zip(tokens, times):
        text = token.replace("▁", " ")
        fresh = text[:1] == " " or not out
        text = text.strip()
        if not text:
            if fresh and out and out[-1][0]:
                out.append(["", at, at])
            continue
        if fresh and not (out and not out[-1][0]) or not out:
            out.append([text, at, at])
        else:
            if not out[-1][0]:
                out[-1][1] = at
            out[-1][0] += text
        out[-1][2] = at
    out = [w for w in out if w[0]]
    glued = []
    for word in out:                                        # знак препинания отдельным кусочком — к слову перед ним
        if glued and not re.search(r"\w", word[0]):
            glued[-1][0] += word[0]
            continue
        glued.append(word)
    for one, two in zip(glued, [*glued[1:], None]):         # у кусочка известно только начало: конец — чуть дальше или у соседа
        limit = two[1] if two else end
        one[2] = min(limit, max(one[2] + .16, one[1] + .06 + .055 * len(one[0])))
    return glued


def spread(text, voiced):
    """Времени слов модель не дала: раскладываем по отрезкам, где слышен голос, по доле букв."""
    words = text.split()
    if not words or not voiced:
        return []
    weights = [len(re.sub(r"\W", "", w)) + 1.6 for w in words]
    whole, total = sum(weights), sum(b - a for a, b in voiced)

    def at(share):
        left = share * total
        for a, b in voiced:
            if left <= b - a + 1e-9:
                return a + left
            left -= b - a
        return voiced[-1][1]
    out, done = [], 0.0
    for word, weight in zip(words, weights):
        a, b = at(done / whole + 1e-9), at((done + weight) / whole)
        out.append([word, a, max(a + .05, b)])
        done += weight
    return out


def words(path, store, language="auto", progress=lambda *_: None, cancelled=lambda: False):
    """[[слово, начало, конец]] в секундах файла."""
    from ..analysis import words as text
    from ..llm import hear
    progress(0.0, "Читаю звук")
    audio = text.read(path)
    voiced = text.spans(audio, text.vad_file(store))
    found = text.pieces(voiced, len(audio))
    if not found:
        raise Failed("в клипе не слышно речи")
    if language == "auto":
        if store.path(hear.KEY):
            progress(.04, "Определяю язык")
            probe = text.recognizer("kk", store)
            language = text.language_of(" ".join(probe(audio[a:b]) for a, b in found[:2]))
        else:
            language = "ru"
    if language == "en" and not store.path("stt-en"):
        raise Failed(f"речь на английском: нужна модель на {text.SIZES['stt-en']}")
    model, rate, out = text.recognizer(language, store), text.RATE, []
    whole, done = sum(b - a for a, b in found), 0
    for a, b in found:
        if cancelled():
            raise Cancelled()
        progress(.08 + .92 * done / whole, "Слушаю речь")
        timed = getattr(model, "timed", None)
        got = timed(audio[a:b]) if timed else None
        if got and got[0] and len(got[0]) == len(got[1]):
            row = join(*got, (b - a) / rate)
            out += [[w, x + a / rate, y + a / rate] for w, x, y in row]
        else:
            inside = [(max(a, x) / rate, min(b, y) / rate) for x, y in voiced if min(b, y) > max(a, x)]
            out += spread(model(audio[a:b]), inside)
        done += b - a
    out = [[w, round(float(x), 3), round(float(y), 3)] for w, x, y in out]
    if not out:
        raise Failed("речь есть, но разобрать слова не получилось")
    return out


def beats(path, progress=lambda *_: None, cancelled=lambda: False):
    """Доли музыки в секундах файла: нейросеть ритма, а без неё по всплескам громкости."""
    from ..analysis import beatnet, dsp, rhythm
    from ..analysis import words as text
    progress(0.0, "Слушаю ритм")
    import subprocess

    from .. import convert
    run = subprocess.run([convert.tool(), "-v", "error", "-nostdin", "-i", str(path), "-vn", "-map", "0:a:0", "-t", str(text.LONGEST), "-ac", "1", "-ar", "44100", "-f", "f32le", "-"],
                         capture_output=True, creationflags=convert.NO_WINDOW)
    mono = np.frombuffer(run.stdout, np.float32)
    if len(mono) < 44100:
        raise Failed("в файле нет музыки или он слишком короткий")
    net = beatnet.maker(progress, cancelled)
    low = dsp.halve(mono)
    got = net(low) if net else None
    if got:
        times = [float(t) for t in got[0]]
    else:
        env, _ = dsp.onsets(low)
        times = [float(t) / rhythm.FPS for t in rhythm.beats(env, rhythm.tempo(env, None)[2])]
    if len(times) < 4:
        raise Failed("ровного ритма не слышно")
    return [round(t, 3) for t in times]
