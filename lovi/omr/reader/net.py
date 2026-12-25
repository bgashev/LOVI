"""Две сети copista через ONNX Runtime: поиск знаков на странице и чтение их в контексте."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

META = json.loads(Path(__file__).with_name("meta.json").read_text(encoding="utf-8"))
CLASSES = META["classes"]
TARGET_SP = 10.6                    # на такой высоте промежутка линеек сеть училась
LEAST, MOST = 640, 4096
AGREE = .25
STRIDE, KEEP = META["detectors"]["28m"]["stride"], META["detectors"]["28m"]["kInfer"]


def side_for(space, long_side):
    if space <= 0:
        return 2048
    return int(min(MOST, max(LEAST, round(long_side * TARGET_SP / space / 32) * 32)))


def measure_space(dets):
    """Промежуток между линейками по уверенным тактам: такт высотой в четыре промежутка."""
    tall = sorted(d["xyxy"][3] - d["xyxy"][1] for d in dets if d["cls"] == "measure" and d["conf"] >= .5)
    return tall[len(tall) // 2] / 4 if tall else 0.0


def pick_space(ink, boxes):
    return boxes if ink <= 0 or (boxes > 0 and abs(ink / boxes - 1) > AGREE) else ink


def prepare(image, side):
    from PIL import Image
    grey = image.convert("L")
    scale = side / max(grey.size)
    size = [max(32, round(v * scale)) for v in grey.size]
    small = np.asarray(grey.resize(size, Image.LANCZOS), np.float32) / 255
    high, wide = small.shape
    page = np.ones((1, 1, math.ceil(high / 32) * 32, math.ceil(wide / 32) * 32), np.float32)
    page[0, 0, :high, :wide] = small
    return page, scale


def peaks(obj, most, least):
    from scipy.ndimage import maximum_filter
    heat = 1 / (1 + np.exp(-np.clip(obj, -60, 60)))
    top = (heat >= maximum_filter(heat, size=3, mode="nearest")) & (heat > least)
    ys, xs = np.nonzero(top)
    score = heat[ys, xs]
    order = np.argsort(-score, kind="stable")[:most]
    return ys[order], xs[order], score[order]


HIDDEN, UNLIKE = .3, math.log(3.0)      # вершина рядом с чужой: насколько яркая и насколько другого размера


def hidden(obj, size, taken, most=400):
    """Знаки, чей центр попал в центр знака другого размера: нота ровно посередине такта, точка под лигой.

    Вершины ищутся в окне 3×3, и из двух соседних остаётся одна, обычно рамка такта. Здесь каждая клетка
    спорит только с соседями своего размера, поэтому нота рядом с рамкой такта не пропадает."""
    heat = 1 / (1 + np.exp(-np.clip(obj, -60, 60)))
    high, wide = heat.shape
    own = np.zeros(heat.shape, bool)
    own[taken] = True
    ys, xs = np.nonzero((heat > HIDDEN) & ~own)
    free, beside = np.ones(len(ys), bool), np.zeros(len(ys), bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if not (dy or dx):
                continue
            y, x = ys + dy, xs + dx
            inside = (y >= 0) & (y < high) & (x >= 0) & (x < wide)
            y, x = np.clip(y, 0, high - 1), np.clip(x, 0, wide - 1)
            alike = np.abs(size[:, y, x] - size[:, ys, xs]).max(0) < UNLIKE
            louder = (heat[y, x] > heat[ys, xs]) | (heat[y, x] == heat[ys, xs]) & (dy * wide + dx < 0)
            free &= ~(inside & alike & (louder | own[y, x]))
            beside |= inside & own[y, x] & ~alike
    good = np.nonzero(free & beside)[0]
    good = good[np.argsort(-heat[ys[good], xs[good]], kind="stable")][:most]
    return ys[good], xs[good], heat[ys[good], xs[good]]


def softmax(z):
    e = np.exp(z - z.max(-1, keepdims=True))
    return e / e.sum(-1, keepdims=True)


def nms(boxes, scores, kinds, limit=.7):
    """Одинаковые знаки, лежащие друг на друге: остаётся самый уверенный."""
    keep = []
    area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    for kind in np.unique(kinds):
        left = np.nonzero(kinds == kind)[0]
        left = left[np.argsort(-scores[left], kind="stable")]
        while left.size:
            a, rest = left[0], left[1:]
            keep.append(a)
            wide = np.minimum(boxes[a, 2], boxes[rest, 2]) - np.maximum(boxes[a, 0], boxes[rest, 0])
            high = np.minimum(boxes[a, 3], boxes[rest, 3]) - np.maximum(boxes[a, 1], boxes[rest, 1])
            both = np.clip(wide, 0, None) * np.clip(high, 0, None)
            left = rest[both / (area[a] + area[rest] - both) <= limit]
    keep = np.array(keep, int)
    return keep[np.argsort(-scores[keep], kind="stable")]


class Detector:
    """run(сеть, вход) → список массивов: сами сети открывает и держит тот, кто нас зовёт."""

    def __init__(self, trunk, verifier):
        self.trunk, self.verifier = trunk, verifier

    def __call__(self, page, scale, conf=.05):
        f, obj, reg = self.trunk.run(["f", "obj", "reg"], {"image": page})
        cy, cx, heat = peaks(obj[0, 0], KEEP, conf * .5)
        if not len(cy):
            return []
        more = hidden(obj[0, 0], reg[0, :2], (cy, cx))
        cy, cx, heat = (np.concatenate(pair) for pair in zip((cy, cx, heat), more))
        cls, refine, attr, r = self.verifier.run(["cls", "refine", "attr", "r"], {
            "f": f, "reg": reg, "cy": cy[None].astype(np.int64), "cx": cx[None].astype(np.int64)})
        chance = softmax(cls[0].astype(np.float64))[:, :len(CLASSES)]
        kinds = chance.argmax(1)
        scores = heat * chance[np.arange(len(kinds)), kinds]
        r, refine = r[0], refine[0]
        wide, high = np.exp(r[:, 0] + refine[:, 2]) * STRIDE, np.exp(r[:, 1] + refine[:, 3]) * STRIDE
        x, y = (cx + r[:, 2] + refine[:, 0]) * STRIDE, (cy + r[:, 3] + refine[:, 1]) * STRIDE
        boxes = np.stack([x - wide / 2, y - high / 2, x + wide / 2, y + high / 2], 1)
        good = np.nonzero(scores > conf)[0]
        good = good[nms(boxes[good], scores[good], kinds[good])] if good.size else good
        self.fitted(good, boxes, kinds)
        good = self.single(good, boxes, kinds)
        return [self.record(boxes[k] / scale, scores[k], CLASSES[kinds[k]], attr[0, k]) for k in good]

    @staticmethod
    def fitted(good, boxes, kinds):
        """Головка под самой серединой ребра берёт себе его ширину, и дальше её за ноту не считают. Место у неё верное,
        а размер у всех головок листа один."""
        heads = [k for k in good if CLASSES[kinds[k]].startswith("note_")]
        if len(heads) < 12:
            return
        size = np.median(boxes[heads][:, 2:] - boxes[heads][:, :2], axis=0)
        for k in heads:
            wide = boxes[k, 2:] - boxes[k, :2]
            if (wide > 1.7 * size).any():
                middle = (boxes[k, :2] + boxes[k, 2:]) / 2
                wide = np.where(wide > 1.3 * size, size, wide)
                boxes[k] = np.concatenate([middle - wide / 2, middle + wide / 2])

    @staticmethod
    def single(good, boxes, kinds):
        """Одну головку сеть порой обводит дважды: тесно и вместе со знаком альтерации. Остаётся уверенная."""
        middle, size = (boxes[:, :2] + boxes[:, 2:]) / 2, np.minimum(boxes[:, 2] - boxes[:, 0], boxes[:, 3] - boxes[:, 1])
        heads, keep = [], []
        for k in good:                          # уже по убыванию уверенности
            if CLASSES[kinds[k]].startswith("note_"):
                if any(np.abs(middle[k] - middle[o]).max() < .3 * min(size[k], size[o]) for o in heads):
                    continue
                heads.append(k)
            keep.append(k)
        return keep

    @staticmethod
    def record(box, score, name, logits):
        b = [float(v) for v in box]
        made = {"cls": name, "conf": round(float(score), 3), "xyxy": [round(v, 1) for v in b],
                "bbox": [b[0], b[1], b[2] - b[0], b[3] - b[1]]}
        if name.partition("_")[0] in META["attrClassPrefixes"]:
            best, sure, spread = {}, {}, {}
            for item in META["attrs"]:
                key, words = item["name"], item["vocab"]
                p = softmax(logits[item["offset"]:item["offset"] + item["size"]].astype(np.float64))
                k = int(p.argmax())
                best[key], sure[key] = words[k], round(float(p[k]), 4)
                if len(words) <= 12:
                    spread[key] = {words[j]: round(float(p[j]), 4) for j in range(len(words)) if p[j] >= .005}
            made["attrs"], made["attr_p"], made["attr_dist"] = best, sure, spread
        return made


def find(image, detector, progress=lambda share: None):
    """Все знаки страницы, со вторым взглядом туда, где краска похожа на головку, а знака не нашлось."""
    return again(image, seen(image, detector, progress), detector)


MANY = 30                           # столько мест на лист перепроверяем


def blobs(image, dets, space):
    """Пятна размером с закрашенную головку возле станов, которые ничем не объяснены: [(x, y)]."""
    from scipy import ndimage
    grey = np.asarray(image.convert("L"), np.float32)
    small = grey[::4, ::4]
    paper = ndimage.uniform_filter(ndimage.grey_closing(small, size=max(5, int(space))), max(5, int(space)))
    paper = np.kron(paper, np.ones((4, 4), np.float32))[:grey.shape[0], :grey.shape[1]]
    paper = np.pad(paper, ((0, grey.shape[0] - paper.shape[0]), (0, grey.shape[1] - paper.shape[1])), mode="edge")
    dark = grey < paper - .45 * np.maximum(20, paper - np.percentile(grey, 1))
    a, b = .4 * space, .3 * space
    ys, xs = np.mgrid[-int(b):int(b) + 1, -int(a):int(a) + 1]
    core = ndimage.binary_erosion(dark, (ys / max(b, 1)) ** 2 + (xs / max(a, 1)) ** 2 <= 1.05)
    marks, _ = ndimage.label(core)
    rows = [d["xyxy"] for d in dets if d["cls"] == "measure" and d["conf"] >= .3]
    known = [d["xyxy"] for d in dets if d["conf"] >= .2 and d["cls"] not in ("measure", "curve", "hairpin_cres", "hairpin_dim", "ending_1", "ending_2")
             and not d["cls"].startswith(("octave", "grpSym", "barLine"))]
    out = []
    for box in ndimage.find_objects(marks):
        y, x = (box[0].start + box[0].stop - 1) / 2, (box[1].start + box[1].stop - 1) / 2
        if box[0].stop - box[0].start > 1.1 * space or box[1].stop - box[1].start > 1.3 * space:
            continue
        if not any(r[0] < x < r[2] and r[1] - 4 * space < y < r[3] + 4 * space for r in rows):
            continue
        if any(k[0] - .25 * space < x < k[2] + .25 * space and k[1] - .25 * space < y < k[3] + .25 * space for k in known):
            continue
        out.append((x, y))
    return out


def again(image, dets, detector):
    """Нота ровно посередине такта сливается для сети с самим тактом, и она её не называет. Вырезаем такое место так,
    чтобы середина куска была в стороне, складываем куски на один маленький лист и смотрим ещё раз."""
    from PIL import Image
    space = measure_space(dets)
    spots = blobs(image, dets, space) if space else []
    if not spots or len(spots) > 4 * MANY:          # всё в пятнах: это не ноты, а плохой лист
        return dets
    spots, side = spots[:MANY], int(16 * space)
    grey, cell = image.convert("L"), int(16 * TARGET_SP) // 8 * 8
    across = min(6, len(spots))
    page = Image.new("L", (across * cell, -(-len(spots) // across) * cell), 255)
    for n, (x, y) in enumerate(spots):
        left, top = int(x - side * .34), int(y - side * .5)
        part = grey.crop((left, top, left + side, top + side))
        page.paste(part.resize((cell, cell), Image.LANCZOS), (n % across * cell, n // across * cell))
    pixels = np.asarray(page, np.float32) / 255
    more = []
    for d in detector(pixels[None, None], 1.0):
        x, y = (d["xyxy"][0] + d["xyxy"][2]) / 2, (d["xyxy"][1] + d["xyxy"][3]) / 2
        n = int(y // cell) * across + int(x // cell)
        if not d["cls"].startswith("note_") or d["conf"] < .5 or n >= len(spots):
            continue
        zoom, left, top = side / cell, int(spots[n][0] - side * .34), int(spots[n][1] - side * .5)
        own = (x % cell * zoom + left, y % cell * zoom + top)
        if max(abs(own[0] - spots[n][0]), abs(own[1] - spots[n][1])) > .8 * space:
            continue
        wide, high = ((d["xyxy"][k + 2] - d["xyxy"][k]) * zoom / 2 for k in (0, 1))
        box = [round(v, 1) for v in (own[0] - wide, own[1] - high, own[0] + wide, own[1] + high)]
        if any(o["cls"].startswith("note_") and max(abs((o["xyxy"][0] + o["xyxy"][2]) / 2 - own[0]), abs((o["xyxy"][1] + o["xyxy"][3]) / 2 - own[1])) < .5 * space for o in dets + more):
            continue
        more.append({**d, "xyxy": box, "bbox": [box[0], box[1], box[2] - box[0], box[3] - box[1]]})
    return dets + more


def seen(image, detector, progress=lambda share: None):
    """Все знаки страницы за один взгляд. Размер берём по линейкам и проверяем тем, что нашлось: не сошлось —
    меряем по обзорному проходу и читаем заново."""
    from .staves import find_staves
    ink = find_staves(image).spacing
    longest = max(image.size)
    progress(.08)
    if ink > 0:
        dets = detector(*prepare(image, side_for(ink, longest)))
        boxes = measure_space(dets)
        if boxes and abs(ink / boxes - 1) <= AGREE:
            return dets
        progress(.4)
    first = detector(*prepare(image, 2048))
    side = side_for(pick_space(ink, measure_space(first)), longest)
    progress(.6)
    return first if side == 2048 else detector(*prepare(image, side))


class Evidence:
    """Сеть, которая читает каждый знак в окружении соседей."""

    def __init__(self, session):
        self.session = session
        self.kinds = {k: np.dtype(v) for k, v in META["evidence"]["inputs"].items()}
        self.names = META["evidence"]["outputs"]

    def __call__(self, tokens):
        feed = {k: tokens[k][None].astype(kind) for k, kind in self.kinds.items() if k != "pad"}
        feed["pad"] = np.zeros((1, len(tokens["fam"])), bool)
        return dict(zip(self.names, self.session.run(self.names, feed)))
