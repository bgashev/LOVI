"""Страница → ноты. Счёт идёт в отдельном процессе (heavy.JOBS), окно в это время живёт.

Нейросети copista (KobiMusic, Apache 2.0) в готовом для ONNX виде качаются один раз, 123 МБ."""
import os
import re
import threading

import numpy as np

from .. import toolwork

_AT = "https://huggingface.co/ossia-music/copisteria-onnx/resolve/0f614f7bb5b629b44f85c9079d4c1050c7ce0d9f/"
FILES = (("copista-28m-trunk.onnx", 106113024, "28a60e3d85b15679ebc2cbd854db289a5525887ad2e843ed52f1cd624f238f92"),
         ("copista-28m-verifier.onnx", 8679468, "ead2cc870293504ebd2a3de9ba64b598b285306cae6fae84163c60a71d4d6ba5"),
         ("copista-evidence.onnx", 8205355, "37257aacbfab45243fe47fd24d22cee4d0e24e69c78e06e2736fb9e55fcac847"))
SIZE = sum(size for _, size, _ in FILES)
DOUBT = .80                 # такт с уверенностью ниже этой просим проверить
_lock = threading.Lock()
_nets = {}


def ready():
    return all(toolwork.fetched(name, size) for name, size, _ in FILES)


def prepare(progress=lambda *_: None, cancelled=lambda: False, opener=None):
    with _lock:
        done = 0
        for name, size, sha in FILES:
            toolwork.download(_AT + name + "?download=true", name, size, sha,
                              lambda s, done=done, size=size: progress((done + s * size) / SIZE, "Качаю нейросеть"),
                              cancelled, opener)
            done += size


def nets():
    if "find" not in _nets:
        from .reader import net
        trunk, verifier, evidence = (toolwork.open_net(name) for name, *_ in FILES)
        _nets.update(find=net.Detector(trunk, verifier), read=net.Evidence(evidence))
    return _nets["find"], _nets["read"]


# --- работа (в дочернем процессе) ------------------------------------------------------
def recognise(image, progress=lambda *_: None, cancelled=lambda: False):
    """{xml, bars: [(рамка в долях листа, уверенность)…], head: {title, author},
    fixes: [что решено не по листу, см. reader/trace.py]}"""
    from . import unbend
    from .reader import fingers, net, revise, signs, write
    progress(.02, "Открываю нейросеть")
    detector, evidence = nets()
    if cancelled():
        raise toolwork.Cancelled()
    image = unbend.straight(image.convert("L"))         # дальше весь разбор идёт по ровному листу
    dets = net.find(image, detector, lambda s: progress(.08 + s * .72, "Ищу ноты"))
    if cancelled():
        raise toolwork.Cancelled()
    if sum(d["cls"].startswith("note_") and d["conf"] > .4 for d in dets) < 2:
        raise toolwork.Failed("на этой странице не нашлось нот")
    progress(.82, "Читаю по тактам")
    figures, dets = dets, fingers.clean(dets)
    rd = revise.read_revised(dets, image.width, image.height, evidence, image=image, attention=False)
    kept = {id(d) for d in dets}
    rd.figures = [d["xyxy"] for d in figures if id(d) not in kept and d["conf"] >= .3]
    signs.mend(rd, image)
    progress(.92, "Читаю слова")
    texts, lyrics = written(image, rd)
    if cancelled():
        raise toolwork.Cancelled()
    progress(.97, "Записываю")
    xml = write.write(rd, texts, image=image, lyrics=lyrics)
    return {"xml": xml, "bars": bars(rd), "head": heading(image, rd), "fixes": rd.fixes}


def sure(r):
    """Насколько уверенно прочитан один знак: слабейшее из решений по нему."""
    here = r["real"]["p"]
    marks = [max(here, 1 - here)]
    if here >= .5:
        marks += [r[k]["p"] for k in ("cls", "pos", "alter", "dots") if k in r]
    return min(marks)


def bars(rd):
    """Такты листа подряд, как они идут в MusicXML: рамка на все станы системы и уверенность."""
    page, out = rd.layout, []
    for system in page.systems:
        columns = 1 + max((max(c) for c in system.columns if c), default=-1)
        for col in range(columns):
            cells = [(k, j, i) for pos, k in enumerate(system.staves) for j, i in enumerate(page.staves[k].bars)
                     if system.columns[pos][j] == col]
            if not cells:
                continue
            boxes = np.array([page.syms[i].box for *_, i in cells], float)
            sp = page.staves[cells[0][0]].sp
            inside = {(k, j) for k, j, _ in cells}
            signs = [sure(rd.tok[s.i]) for s in page.syms if (s.staff, s.bar) in inside and s.i in rd.tok
                     and s.cls.partition("_")[0] in ("note", "rest")]
            # один шаткий знак — ещё не беда, поэтому берём среднее из слабейших
            worst = sorted(signs)[:max(1, len(signs) // 5)]
            out.append(((float(boxes[:, 0].min() / page.width), float((boxes[:, 1].min() - 2.5 * sp) / page.height),
                         float(boxes[:, 2].max() / page.width), float((boxes[:, 3].max() + 2.5 * sp) / page.height)),
                        round(float(np.mean(worst)), 3) if worst else 1.0))
    return out


def written(image, rd):
    """Указания и текст под голосом. Нет языков или движка — ноты важнее, идём без слов."""
    try:
        from . import words
        return words.read(image, rd)
    except Exception:
        return [], {}


def heading(image, rd):
    """Название и автор над первой строкой: самая крупная надпись посередине и та, что прижата вправо."""
    out = {}
    try:
        from PIL import Image

        from ..screentext import engine
        from . import words
        langs = [k for k in ("eng", "rus") if k not in engine.missing(["eng", "rus"])]
        first, sp = min(s.y0 for s in rd.layout.staves), rd.layout.sp
        top = image.crop((0, 0, image.width, int(first - 2 * sp))).convert("RGB")
        session = engine.spotter()
        if not langs or top.height < 3 * sp or session is None:
            return out
        seen = []
        with words.Reader(langs) as read:
            for k in (1.0, .5):             # крупное название искатель видит только на уменьшенном листе
                small = top if k == 1 else top.resize((max(1, int(top.width * k)), max(1, int(top.height * k))), Image.LANCZOS)
                for box in (b for row in engine.spots(small, session) for b in row):
                    box = tuple(v / k for v in box)
                    line, sure = read.line(top.crop(tuple(int(v) for v in box)))
                    line = line.strip(" |_-—–.=~")
                    letters = sum(c.isalpha() for c in line)
                    if letters < 3 or line[:1] == "(" or letters < .5 * len(line.replace(" ", "")) or sure < 60 or words.direction(line) or re.match(r"[-–—\s]*(page|стр|с)\W*\d", line, re.I):
                        continue
                    same = [one for one in seen if words.shared(one[1], box) > .62]
                    if all(one[3] < sure for one in same):          # одна надпись найдена дважды: верим уверенному чтению
                        seen = [one for one in seen if one not in same] + [(box[3] - box[1], box, line, sure)]
        middle = [one for one in seen if .24 < (one[1][0] + one[1][2]) / 2 / image.width < .72 and one[0] > 1.6 * sp]
        if middle:
            tall = max(one[0] for one in middle)
            box, line = min(((b, t) for h, b, t, _ in middle if h > .6 * tall), key=lambda one: one[0][1])      # из крупных верхняя
            out["title"] = line[:90]
            right = [one for one in seen if one[1] is not box and (one[1][0] + one[1][2]) / 2 > .6 * image.width]
            if right:
                out["author"] = max(right, key=lambda one: one[0])[2][:90]
    except Exception:
        pass            # заголовок — приятная мелочь: без него ноты не хуже
    return out


# --- со стороны окна -----------------------------------------------------------------
def alphabet():
    """Языки для слов на листе (28 МБ, один раз). Не скачались — читаем без слов и до перезапуска не пробуем."""
    from ..screentext import engine
    if _nets.get("words asked"):
        return
    _nets["words asked"] = True
    for lang in engine.missing(["eng", "rus"]):
        try:
            engine.fetch(lang)
        except Exception:
            return


def page(image, progress=lambda *_: None, cancelled=lambda: False):
    """Прочитать страницу: в другом процессе, а если он не поднялся — здесь."""
    from ..analysis import apart
    grey = image.convert("L")
    alphabet()
    try:
        return apart.run("score", {}, None, progress, cancelled, stay=True, arrays={"in": np.asarray(grey)})[0]
    except apart.Unavailable:
        return recognise(grey, progress, cancelled)
