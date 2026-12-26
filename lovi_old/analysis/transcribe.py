"""Ноты «по записи»: голос и сопровождение разбираются по отдельности. Без Qt."""
import numpy as np

from .. import toolwork
from . import backing, beatnet, dsp, harmony, notenet, pianonet, singing, songnet

# чем слушать ноты: ключ → (название, пояснение)
NETS = {"fast": ("Быстрая", "Любая музыка, голос отдельно"),
        "song": ("MuScriptor · песни", "Микс целиком: голос, бас, гитары, клавиши. 340 МБ, песня идёт минуты"),
        "piano": ("Transkun · рояль", "Только рояль, с педалью. 57 МБ и около 2 ГБ памяти")}


# насколько верить нотам, когда они спорят с аккордами
TRUST = {"fast": .6, "song": .9, "piano": 1.0}


EAR = 2         # версия слуха: старые ноты голоса, услышанные до singing.py, переслушиваем


def ready(result, net):
    """Есть ли в разборе свежие ноты этой нейросети."""
    heard = result.get(slot(net))
    if not heard:
        return False
    return net != "fast" or not heard.get("voice") or heard.get("ear", 0) >= EAR or bool(heard.get("hands"))


def guide(result):
    """Что голосу подскажет разбор: строй и тональности. Простые числа: уходят в другой процесс."""
    parts = []
    for part in result.get("parts", []):
        name = str(part["val"])
        key = next((i for i in range(len(harmony.KEYS)) if harmony.key_name(i) == name), None)
        if key is not None:
            tonic = harmony.KEYS[key][0]
            strong = {harmony.NAMES[(tonic + 7) % 12] + kind for kind in ("", "7")}
            leads = any(str(c["val"]).partition("/")[0] in strong and part["start"] <= c["start"] < part["end"]
                        for c in result.get("chords", []))
            parts.append([part["start"], part["end"], key, leads])
    a4 = result.get("a4") or {}
    return {"a4": float(a4["val"]) if a4.get("st") in ("sure", "ok") else 440.0, "parts": parts}


def ladder(known):
    """tones(секунда) → 12 флагов «своя ступень». Чужим считается только
    короткий проскок: долгая нота остаётся любой."""
    table = []
    for start, end, key, leads in (known or {}).get("parts", []):
        tonic, minor = harmony.KEYS[key]
        own = set(singing.SCALE[minor]) - (set() if leads or not minor else {11})   # вводный тон — с доминантой
        table.append((start, end, np.array([(p - tonic) % 12 in own for p in range(12)])))
    if not table:
        return None

    def tones(t):
        return next((own for start, end, own in table if start <= t < end), table[-1][2])
    return tones


def slot(net):
    """Где в разборе лежат ноты этой нейросети."""
    return {"piano": "heard_piano", "song": "heard_song"}.get(net, "heard")


def hear_piano(audio, progress=lambda *_: None, cancelled=lambda: False, sessions=None):
    """То же, что hear, но рояль слушает Transkun: голос не отделяется, есть педаль."""
    if sessions is None:
        if not pianonet.ready():
            pianonet.fetch(lambda v: progress(
                .25 * v, f"Скачиваю Transkun ({pianonet.MEGABYTES} МБ, один раз)"), cancelled)
        sessions = pianonet.sessions()
    progress(.25, "Transkun слушает рояль")
    notes, pedal = pianonet.listen(
        audio, *sessions, lambda v: progress(.25 + .7 * v, "Transkun слушает рояль"), cancelled)
    return {"voice": [], "back": notes, "pedal": pedal}


def hear_song(audio, progress=lambda *_: None, cancelled=lambda: False, net=None):
    """То же, что hear, но микс слушает MuScriptor: он сам отличает голос от инструментов."""
    if net is None:
        if not songnet.ready():
            songnet.fetch(lambda v: progress(
                .3 * v, f"Скачиваю MuScriptor ({songnet.MEGABYTES} МБ, один раз)"), cancelled)
        progress(.3, "Открываю MuScriptor")
        net = songnet.Net()
    found = songnet.transcribe(audio, net, lambda v: progress(.3 + .65 * v, "MuScriptor слушает песню"), cancelled)
    voice = [[round(a, 3), round(b, 3), midi, .9] for a, b, midi, program in found if program == songnet.VOICE]
    # гитара и клавиши в унисон — одна нота на листе, а не две
    back = {}
    for a, b, midi, program in found:
        if program == songnet.VOICE:
            continue
        near = next((n for n in reversed(back.get(midi, [])[-3:]) if abs(n[0] - a) < .06), None)
        if near:
            near[1] = max(near[1], round(b, 3))
        else:
            back.setdefault(midi, []).append([round(a, 3), round(b, 3), midi, .7])
    return {"voice": voice, "back": sorted(n for notes in back.values() for n in notes)}


def hear(audio, minus_cache, progress=lambda *_: None, cancelled=lambda: False,
         session=None, separate=None, known=None):
    """{"voice": ноты голоса, "back": ноты остального}. audio — (2, N) при 44100 Гц.

    session и separate(audio, cache) — подмены нейросетей в проверках. known — guide(разбор)."""
    if session is None:
        if not notenet.ready():
            progress(.02, "Скачиваю нейросеть нот")
            notenet.fetch(cancelled=cancelled)
        session = beatnet.session(notenet.NAME)
    progress(.05, "Отделяю голос")
    if separate is None:
        minus = backing.make(audio, minus_cache,
                             lambda v, line: progress(.05 + .6 * v, line), cancelled)
    else:
        minus = separate(audio, minus_cache)
    part = backing.share(audio, minus)
    low = lambda x: dsp.halve(x.mean(axis=0).astype("float32"))

    def listen(x, a, b, line):
        if cancelled():
            raise toolwork.Cancelled()
        return notenet.listen(low(x), session, lambda v: progress(a + (b - a) * v, line), cancelled)

    if part < backing.HARDLY:   # инструментал или соло рояля: делить нечего
        return {"voice": [], "back": listen(audio, .65, .95, "Слушаю ноты")}
    alone = audio[:, :minus.shape[1]] - minus
    rough = listen(alone, .65, .76, "Слушаю голос")
    progress(.77, "Веду мелодию")
    sung = singing.notes(low(alone), (known or {}).get("a4", 440.0), rough, ladder(known))
    return {"voice": sung, "back": listen(minus, .8, .95, "Слушаю инструменты"), "ear": EAR}
