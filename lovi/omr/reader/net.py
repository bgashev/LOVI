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
        return [self.record(boxes[k] / scale, scores[k], CLASSES[kinds[k]], attr[0, k]) for k in good]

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
    """Все знаки страницы. Размер берём по линейкам и проверяем тем, что нашлось: не сошлось —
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
