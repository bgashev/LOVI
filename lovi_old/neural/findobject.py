"""«Стереть словами»: CLIPSeg ищет на фото названное и отдаёт маску. Стирает потом LaMa."""
import json
import re

import numpy as np

from .. import toolwork

# Xenova/clipseg-rd64-refined (Apache 2.0): сама сеть сверяется по отпечатку, словари — по размеру
BASE = "https://huggingface.co/Xenova/clipseg-rd64-refined/resolve/main/"
NAME = "clipseg_rd64_quantized.onnx"
SIZE = 139115836
SHA = "049010b152839f339d6115e668d560860d0031f7b750b24828c07167ba68812a"
WORDS = (("clipseg_vocab.json", "vocab.json", 862328), ("clipseg_merges.txt", "merges.txt", 524619))
SIDE = 352
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
SURE, EDGE = .5, .38   # увереннее SURE хоть где-то — нашли; всё выше EDGE входит в пятно
_net = _bpe = None

# начало русского слова → как это зовут по-английски; более длинные начала раньше
RUSSIAN = (
    ("водяной знак", "watermark"), ("водяного знака", "watermark"), ("мусорн", "trash can"),
    ("дорожный знак", "road sign"), ("человек", "person"), ("люде", "people"), ("люди", "people"),
    ("прохож", "person"), ("мужчин", "man"), ("женщин", "woman"), ("девушк", "woman"),
    ("парня", "man"), ("парень", "man"), ("ребен", "child"), ("дет", "children"),
    ("машин", "car"), ("автомобил", "car"), ("грузовик", "truck"), ("автобус", "bus"),
    ("велосипед", "bicycle"), ("мотоцикл", "motorcycle"), ("самолет", "airplane"),
    ("лодк", "boat"), ("собак", "dog"), ("пса", "dog"), ("кошк", "cat"), ("кота", "cat"),
    ("кот", "cat"), ("птиц", "bird"), ("голуб", "pigeon"), ("надпис", "text"), ("текст", "text"),
    ("букв", "letters"), ("цифр", "numbers"), ("дат", "date stamp"), ("логотип", "logo"),
    ("значок", "icon"), ("провод", "power lines"), ("кабел", "cable"), ("столб", "pole"),
    ("фонар", "street lamp"), ("знак", "sign"), ("вывеск", "signboard"), ("плакат", "poster"),
    ("мусор", "litter"), ("бутылк", "bottle"), ("стакан", "cup"), ("кружк", "mug"),
    ("чашк", "cup"), ("тарелк", "plate"), ("вилк", "fork"), ("ложк", "spoon"), ("нож", "knife"),
    ("телефон", "phone"), ("ноутбук", "laptop"), ("сумк", "bag"), ("рюкзак", "backpack"),
    ("очки", "glasses"), ("очков", "glasses"), ("шляп", "hat"), ("шапк", "hat"),
    ("кепк", "cap"), ("часы", "watch"), ("часов", "watch"), ("стул", "chair"), ("стол", "table"),
    ("диван", "sofa"), ("ламп", "lamp"), ("розетк", "wall socket"), ("окно", "window"),
    ("окна", "window"), ("двер", "door"), ("забор", "fence"), ("дерев", "tree"),
    ("куст", "bush"), ("цвет", "flower"), ("облак", "cloud"), ("тень", "shadow"),
    ("тени", "shadow"), ("блик", "glare"), ("отражен", "reflection"), ("прыщ", "pimple"),
    ("царапин", "scratch"), ("пятн", "stain"), ("рук", "hand"), ("лиц", "face"),
)
FILLER = re.compile(r"\b(с|со|на|из|в|во|от)\s+(этой?|этого|этом|моей?|моего)?\s*"
                    r"(фото\w*|картинк\w+|снимк\w+|изображени\w+|кадр\w+)|"
                    r"\b(пожалуйста|плиз|мне|этот|эту|это|эти|того|тот|ту|вон|объекты?|лишн\w+|все|всех|всю)\b")


def english(phrase):
    """«машину слева» → "car". Пустая строка — такого слова не знаю."""
    text = FILLER.sub(" ", phrase.lower().replace("ё", "е"))
    for start, word in RUSSIAN:
        if re.search(r"\b" + start, text):
            return word
    latin = re.findall(r"[a-z]{2,}", text)
    return " ".join(latin[:4])


def named(question):
    """Что просят убрать, словами человека: «сотри машину на фото» → «машину»."""
    text = question.lower().replace("ё", "е")
    found = re.search(r"(?:сотр\w+|стер\w+|замаж\w+|убер\w+|убрать|удал\w+)\s+(.+)", text)
    if not found:
        return ""
    rest = FILLER.sub(" ", found[1].split(".")[0])
    rest = re.split(r"\b(и|а|потом|затем)\b|[,;!?]", rest)[0]
    return " ".join(rest.split()[:4])


def ready():
    return toolwork.fetched(NAME, SIZE) and all(toolwork.fetched(n, s) for n, _, s in WORDS)


def prepare(progress=lambda *_: None, cancelled=lambda: False, opener=None):
    say = lambda share: progress(share, "Качаю нейросеть поиска")
    for name, remote, size in WORDS:
        _small(BASE + remote, name, size, cancelled, opener)
    toolwork.download(BASE + "onnx/model_quantized.onnx", NAME, SIZE, SHA, say, cancelled, opener)


def _small(url, name, size, cancelled, opener):
    """Словарь без отпечатка в хранилище: принимаем только точный размер."""
    if toolwork.fetched(name, size):
        return
    if opener is None:
        from ..llm.store import _open as opener
    try:
        with opener(url) as answer:
            data = answer.read(size + 1)
    except OSError:
        raise toolwork.Failed("нейросеть не скачалась: проверь интернет") from None
    if cancelled():
        raise toolwork.Cancelled()
    if len(data) != size:
        raise toolwork.Failed("словарь нейросети в хранилище изменился, обнови программу")
    target = toolwork.store.data_dir() / "models" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


class Bpe:
    """Разбиение слов на кусочки, как в CLIP (только то, что нужно для латиницы)."""

    def __init__(self, vocab, merges):
        self.vocab = vocab
        pairs = [tuple(line.split()) for line in merges.splitlines()[1:] if line.strip()]
        self.ranks = {pair: i for i, pair in enumerate(pairs)}

    def word(self, text):
        parts = [*text[:-1], text[-1] + "</w>"]
        while len(parts) > 1:
            best = min(zip(parts, parts[1:]), key=lambda p: self.ranks.get(p, float("inf")))
            if best not in self.ranks:
                break
            joined, i = [], 0
            while i < len(parts):
                if tuple(parts[i:i + 2]) == best:
                    joined.append(parts[i] + parts[i + 1])
                    i += 2
                else:
                    joined.append(parts[i])
                    i += 1
            parts = joined
        return parts

    def encode(self, text):
        end = self.vocab["<|endoftext|>"]
        ids = [self.vocab.get(part, end) for word in re.findall(r"[a-z0-9]+", text.lower())
               for part in self.word(word)]
        return [self.vocab["<|startoftext|>"], *ids[:75], end]


def run_net(pixels, ids):
    global _net, _bpe
    if _net is None:
        folder = toolwork.store.data_dir() / "models"
        _bpe = Bpe(json.loads((folder / WORDS[0][0]).read_text(encoding="utf-8")),
                   (folder / WORDS[1][0]).read_text(encoding="utf-8"))
        _net = toolwork.open_net(NAME)
    tokens = np.array([_bpe.encode(ids)], np.int64)
    feed = {"pixel_values": pixels, "input_ids": tokens, "attention_mask": np.ones_like(tokens)}
    wanted = {item.name for item in _net.get_inputs()}
    return _net.run(None, {k: v for k, v in feed.items() if k in wanted})[0]


def find(picture, words, run=run_net):
    """PIL-картинка + английские слова → маска L того же размера или None, если не нашлось."""
    from PIL import Image
    small = np.asarray(picture.convert("RGB").resize((SIDE, SIDE), Image.BICUBIC), np.float32) / 255
    pixels = ((small - MEAN) / STD).transpose(2, 0, 1)[None].astype(np.float32)
    logits = np.asarray(run(pixels, words), np.float32).reshape(SIDE, SIDE)
    chance = 1 / (1 + np.exp(-logits))
    if chance.max() < SURE:
        return None
    mask = Image.fromarray(((chance > EDGE) * 255).astype(np.uint8), "L")
    return mask.resize(picture.size, Image.BILINEAR).point(lambda v: 255 if v > 127 else 0)
