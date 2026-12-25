"""Слова на нотном листе: темпы, оттенки словами («cresc.», «a tempo») и текст под голосом, по слогам.

Надписи находит и читает тот же движок, что и «Текст с экрана». Указания сверяем со словарём нотных терминов:
мелкий курсив читается с ошибками, а слов этих немного."""
import difflib
import os
import re

from ..notation.tempi import bare, pace_of

TERMS = """accel. accelerando ad libitum adagietto adagio affettuoso affrettando agitato allargando allegretto allegro amabile amoroso
andante andantino animando animato appassionato arioso assai attacca ben brillante brio calando calmo cantabile cantando capriccio
capriccioso col colla come con corda corde cresc. crescendo da deciso decresc. decrescendo delicato dim. diminuendo dolce dolcissimo
dolente doloroso energico espress. espressivo espr. festivo fine forte forza fuoco furioso giocoso giusto grandioso grave grazia
graciosso grazioso impetuoso lamentoso largamente larghetto largo legatissimo legato leggiero leggierissimo lento lugubre lusingando ma
maestoso malinconico marcato marcatissimo marcia meno mesto misterioso moderato molto morendo mosso moto non ossia parlando pastorale
pesante piacere piano pianissimo placido poco portamento prestissimo presto primo quasi rall. rallentando rapido rinforz. rinforzando
rinf. risoluto rit. ritard. ritardando ritenuto rubato scherzando scherzo semplice sempre senza simile smorz. smorzando sostenuto sotto
stacc. staccato stretto string. stringendo subito tempo ten. tenuto tranquillo tre troppo tutta una vivace vivacissimo vivo voce volante
langsam lebhaft mässig schnell geschwind bewegt ruhig gehend gehende bewegung belebt munter drängend innig rasch etwas sehr nicht zart
feierlich zeitmass lent lentement douloureux animé animant modéré vif très expressif simplement retenu mouvement cédez allegramente mosso
gran espressione slowly moderately riten. leise lauter anwachsend abnehmend stark stärker betont breit fliessend frei gesungen langsamer schneller zurückhaltend plus vite pressez
подвижно скоро медленно умеренно певуче выразительно быстро спокойно оживлённо протяжно замедляя ускоряя""".split()
SMALL = {"a", "e", "et", "de", "en", "und", "mit", "zu", "il", "in", "la", "le", "al", "di", "piu", "più", "un"}
TWINS = {"rif": "rit.", "rlt": "rit.", "nit": "rit.", "dirn": "dim.", "dlm": "dim.", "rail": "rall.", "raii": "rall.", "ternpo": "tempo"}   # курсив t = f, m = rn
KEYS = {re.sub(r"\W", "", bare(t) if t.isascii() is False and not re.search("[а-яё]", t) else t): t for t in TERMS}
EXACT = {"leise", "lauter", "stark", "breit", "frei", "plus", "vite"}      # короткие и обычные слова: только точь-в-точь, иначе «Elise» станет «leise»
NEAR = [k for k in KEYS if k not in EXACT]
ALIKE = str.maketrans("аеорсухктмвнпигё", "aeopcyxktmbnnure")            # латинский курсив, прочитанный кириллицей
LONG = 20                       # слов в строке больше — это сноска, а не указание


def plain(word):
    return re.sub(r"[\W\d_]", "", bare(word) if not re.search("[а-яё]", word.lower()) else word.lower())


def term(word):
    """Слово из словаря, на которое похоже прочитанное, или None."""
    raw = plain(word)
    for one in dict.fromkeys((raw, raw.translate(ALIKE))):
        if one in KEYS or one in TWINS:
            return KEYS.get(one) or TWINS[one]
        if one in SMALL:
            return one
    for one in dict.fromkeys((raw, raw.translate(ALIKE))):
        if len(one) >= 4:
            near = difflib.get_close_matches(one, NEAR, 1, .78 if len(one) > 5 else .74)
            if near and abs(len(near[0]) - len(one)) <= 2:
                return KEYS[near[0]]
    return None


HANDS = re.compile(r"\W*([LRMlrm])\W{0,2}([HDSGhdsg])\W*$")


def direction(text):
    """Указание, собранное из словаря, или None. «росо rif.» → «poco rit.»"""
    hand = HANDS.match(text.translate(str.maketrans("НМ", "HM")))
    if hand and "".join(hand.groups()).upper() in ("LH", "RH", "MS", "MD", "MG"):      # какой рукой играть
        two = "".join(hand.groups())
        return ".".join(two.upper() if two[1:] in "Hh" else two.lower()) + "."
    words = [w for w in text.split() if plain(w)]
    if not words or len(words) > LONG:
        return None
    found = [(w, term(w)) for w in words]
    known = sum(len(plain(w)) for w, t in found if t)
    if known < .55 * sum(len(plain(w)) for w in words) or not any(t and t not in SMALL and len(plain(t)) >= 3 for _, t in found):
        return None
    out = " ".join(t for _, t in found if t)
    return out[0].upper() + out[1:] if words[0][:1].isupper() and plain(words[0])[1:2].islower() else out


def syllables(tokens):
    """[(слово, x0, x1)] строки → [(слог, x середины, begin|middle|end|single)]. Слог кончается дефисом внутри слова или
    отдельной чёрточкой между словами."""
    parts = []                                  # (слог, x, продолжается ли слово дальше)
    for word, x0, x1 in tokens:
        if not re.search(r"\w", word):
            if re.search(r"[-—–_]", word) and parts and len(word) <= 3:
                parts[-1][2] = True
            continue
        bits = re.split(r"[-—–_]+", word)
        at, wide = 0, (x1 - x0) / max(1, len(word))
        for n, bit in enumerate(bits):
            if re.search(r"\w", bit):
                parts.append([bit, x0 + (at + len(bit) / 2) * wide, n < len(bits) - 1])
            elif parts and not n:
                parts[-1][2] = True             # «-by» — хвост прошлого слова
            at += len(bit) + 1
    out, inside = [], False
    for text, x, more in parts:
        if inside and re.match(r"I[a-z]", text):                    # «slow-Iy»: строчная l читается как I
            text = "l" + text[1:]
        out.append((text, x, ("middle" if more else "end") if inside else ("begin" if more else "single")))
        inside = more
    return out


def settle(parts, places, reach):
    """Слоги по нотам: по порядку, каждый к своей, ближе всего к месту на бумаге. {номер ноты: (слог, вид)}"""
    if not parts or not places:
        return {}
    far = 1e9
    best = [[(0.0, None)] * (len(places) + 1)] + [[(far, None)] * (len(places) + 1) for _ in parts]
    for i, (_, x, _) in enumerate(parts, 1):
        for j in range(1, len(places) + 1):
            off = abs(places[j - 1] - x) / reach
            ways = [(best[i][j - 1][0], "note")]                            # нота без слога: распев
            if off <= 1:
                ways.append((best[i - 1][j - 1][0] + off, "both"))
            ways.append((best[i - 1][j][0] + 1.2, "skip"))                  # слог мимо нот: мусор
            best[i][j] = min(ways, key=lambda one: one[0])
    out, i, j = {}, len(parts), len(places)
    while i and j:
        way = best[i][j][1]
        if way == "both":
            out[j - 1] = (parts[i - 1][0], parts[i - 1][2])
            i, j = i - 1, j - 1
        elif way == "note":
            j -= 1
        else:
            i -= 1
    return out


# --- чтение листа ------------------------------------------------------------------------
def found(image):
    """[(рамка, картинка строки)] — надписи листа крупно."""
    from ..screentext import engine
    session = engine.spotter()
    if session is None:
        return [], 1
    from PIL import Image
    k = max(1, min(3, round(2000 / max(image.size))))
    big = image.convert("RGB")
    big = big.resize((big.width * k, big.height * k), Image.LANCZOS) if k > 1 else big
    return [(tuple(v / k for v in b), big.crop(tuple(int(v) for v in b))) for row in engine.spots(big, session) for b in row], k


def shared(a, b):
    """Какая доля меньшей рамки лежит на большей."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    least = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return max(0, w) * max(0, h) / max(1, least)


def latin(word):
    """Умляуты английский словарь видит как «ii»: «Fiir» — это «Für». Римские цифры не трогаем."""
    return re.sub(r"(?<=[A-Za-z])ii(?=[a-z])|\bii(?=[a-z]{2})", "ü", word) if re.search(r"[a-z]", word) else word


class Reader:
    """Строка каждым языком отдельно, побеждает уверенный: вместе они мешают «Ву» и «By»."""

    def __init__(self, langs):
        self.langs, self.apis = langs, []

    def __enter__(self):
        self.apis = [reader([k]) for k in self.langs]
        return self

    def __exit__(self, *_):
        for one in self.apis:
            one.End()

    def line(self, crop):
        from ..screentext import engine
        plate, best = engine.plate(crop), ("", -1)
        for lang, api in zip(self.langs, self.apis):
            api.SetImage(plate)
            text = " ".join(api.GetUTF8Text().split())
            sure = api.MeanTextConf()
            if sure > best[1]:
                best = latin(text) if lang == "eng" else text, sure
        return best


def reader(langs):
    import tesserocr

    from ..screentext import engine
    return tesserocr.PyTessBaseAPI(path=str(engine.folder()) + os.sep, lang="+".join(langs), psm=tesserocr.PSM.SINGLE_LINE)


def pieces(api, crop, box):
    """Слова строки с местом на листе: [(слово, x0, x1)] и средняя уверенность."""
    import tesserocr

    from ..screentext import engine
    api.SetImage(engine.plate(crop))
    api.Recognize()
    k, out = 48 / max(1, crop.height), []
    scale = (box[2] - box[0]) / max(1, crop.width)
    for word in tesserocr.iterate_level(api.GetIterator(), tesserocr.RIL.WORD):
        try:
            text, place = word.GetUTF8Text(tesserocr.RIL.WORD), word.BoundingBox(tesserocr.RIL.WORD)
        except RuntimeError:
            continue
        if text.strip() and place:
            out.append((text.strip(), box[0] + (place[0] - 12) / k * scale, box[0] + (place[2] - 12) / k * scale))
    return out, api.MeanTextConf()


def lead(L, y):
    """Верхний стан системы, над которым стоит строка: темп пишут только там."""
    near = [(L.staves[sy.staves[0]].y0 - y, sy.staves[0]) for sy in L.systems if L.staves[sy.staves[0]].y0 > y]
    if not near or min(near)[0] > 12 * L.sp:
        return None
    return None if any(st.y0 - .5 * st.sp < y < st.y1 + .5 * st.sp for st in L.staves) else min(near)[1]


def sung_staves(L):
    """Станы, под которыми может стоять текст песни: {стан: (верх, низ) полосы}. У рояля между руками пишут указания,
    а не слова, поэтому нижняя пара станов большой системы не в счёт. Был ли там текст, решает songs()."""
    out = {}
    for n, sy in enumerate(L.systems):
        size = len(sy.staves)
        for place, k in enumerate(sy.staves):
            if size >= 3 and place >= size - 2:
                continue
            here = L.staves[k]
            below = L.staves[sy.staves[place + 1]].y0 if place + 1 < size else \
                min([L.staves[s.staves[0]].y0 for s in L.systems[n + 1:n + 2]] + [here.y1 + 9 * here.sp])
            out[k] = (here.y1 + .6 * here.sp, below - .3 * here.sp)
    return out


def songs(L, lines):
    """Какие места в системе поют: под ними на листе много слов, которых нет среди указаний, и есть слоги через дефис."""
    order = {k: (len(sy.staves), place) for sy in L.systems for place, k in enumerate(sy.staves)}
    words = {}
    for staff, rows in lines.items():
        words.setdefault(order[staff], []).extend(t for _, _, tokens in rows for t, *_ in tokens)
    out = set()
    for key, said in words.items():
        own = [w for w in said if sum(c.isalpha() for c in w) >= 1 and plain(w) not in KEYS]
        letters = sum(len(plain(w)) for w in own)
        split = sum(1 for w in said if re.search(r"\w[-—–]+|^[-—–_]+$", w))
        sure = key[0] >= 3                      # над роялем стоит голос: хватит и пары слов
        if letters >= (12 if sure else 30) and (sure or split >= 2 or letters >= 60) and letters > .55 * sum(len(plain(w)) for w in said):
            out.add(key)
    return {staff: rows for staff, rows in lines.items() if order[staff] in out}


def read(image, rd):
    """({указания для записи}, {номер знака ноты: (слог, вид)}). Движка или языков нет — пусто."""
    from ..screentext import engine
    from .reader import signs
    langs = [k for k in ("eng", "rus") if k not in engine.missing(["eng", "rus"])]
    if not langs:
        return [], {}
    L = rd.layout
    first, last = min(st.y0 for st in L.staves), max(st.y1 for st in L.staves)
    boxes, _ = found(image)
    bands, texts, lines, maybe = sung_staves(L), [], {}, []
    with reader(langs) as api:
        for box, crop in boxes:
            middle, sp = (box[1] + box[3]) / 2, L.sp
            if middle < first - 9 * sp or middle > last + 9 * sp or box[3] - box[1] > 7 * sp or box[2] - box[0] < 1.5 * sp:
                continue
            if any(st.y0 + .5 * st.sp < middle < st.y1 - .5 * st.sp for st in L.staves):
                continue                                            # на самом стане слов не пишут
            tokens, sure = pieces(api, crop, box)
            if not tokens:
                continue
            line = " ".join(t for t, *_ in tokens)
            said = direction(line) if sure >= 35 else None
            top = lead(L, middle)
            speed = pace_of(line) if top is not None else None
            beats = re.search(r"=\s*(\d{2,3})\b", line) if top is not None else None
            if beats and speed:                                     # «♩ = 120», перед ним может стоять слово темпа
                texts.append({"text": said or "", "role": "tempo", "bpm": speed, "beat": True,
                              "xyxy": (tokens[0][1], box[1], tokens[-1][2], box[3])})
                continue
            if any(box[2] < st.x0 + 1.5 * st.sp for st in L.staves if st.y0 - 8 * sp < middle < st.y1 + 8 * sp):
                continue                                            # имя инструмента слева от системы
            home = next((k for k, (a, b) in bands.items() if a <= middle <= b), None)
            note = said and {"text": said, "role": "tempo" if middle < first else "dir", "bpm": pace_of(said) if top is not None else None,
                             "xyxy": (tokens[0][1], box[1], tokens[-1][2], box[3])}
            strange = any(plain(t) not in KEYS and plain(t) not in SMALL for t, *_ in tokens)
            if home is not None and sure >= 45 and not re.match(r"\W*\(", line) and (not said or strange):
                lines.setdefault(home, []).append((box, crop, tokens))
                maybe.append((home, note, sure))                    # под голосом «Sing» — это слово песни, а не «string.»
            elif note:
                texts.append(note)
    kept = songs(L, lines)
    texts += [note for home, note, _ in maybe if note and home not in kept]
    return texts, lyrics(rd, kept, langs, signs)


def verse(rows, sp):
    """Строка первого куплета: верхняя из тех, где букв много. Отдельное слово над ней — это указание."""
    rows = sorted(rows, key=lambda one: (one[0][1] + one[0][3]) / 2)
    levels = []
    for one in rows:
        y, letters = (one[0][1] + one[0][3]) / 2, sum(len(plain(t)) for t, *_ in one[2])
        if levels and y - levels[-1][0] < 1.5 * sp:
            levels[-1][1] += letters
            levels[-1][2].append(one)
            levels[-1][0] = sum((o[0][1] + o[0][3]) / 2 for o in levels[-1][2]) / len(levels[-1][2])
        else:
            levels.append([y, letters, [one]])
    most = max(one[1] for one in levels)
    return next(one[2] for one in levels if one[1] >= .5 * most)


def lyrics(rd, lines, langs, signs):
    L = rd.layout
    letters = "".join(t for rows in lines.values() for _, _, tokens in rows for t, *_ in tokens)
    russian = sum("а" <= c.lower() <= "я" or c in "ёЁ" for c in letters)
    if sum(c.isalpha() for c in letters) < 12:
        return {}
    own = "rus" if russian > sum(c.isascii() and c.isalpha() for c in letters) else "eng"
    out = {}
    with reader([own if own in langs else langs[0]]) as api:         # один язык на весь текст: без «XO» вместо «хо»
        for staff, rows in lines.items():
            sp = L.staves[staff].sp
            tokens = []
            for box, crop, first in verse(rows, sp):
                got, sure = pieces(api, crop, box)
                tokens += [(latin(t), x0, x1) for t, x0, x1 in (got if sure >= 40 else first)]
            notes = {}
            for s in L.syms:
                if s.staff == staff and signs.real(rd, s) and signs.cls(rd, s).startswith("note") and rd.tok[s.i]["grace"]["v"] == "none":
                    near = next((x for x in notes if abs(x - s.cx) < .8 * sp), None)
                    notes.setdefault(s.cx if near is None else near, []).append(s)
            places, before = [], None
            for x in sorted(notes):                                 # на залигованной ноте слог не меняется
                held = before and any(rd.tok[a.i].get("tie", 0) > .5 and rd.tok[a.i]["pos"]["v"] == rd.tok[b.i]["pos"]["v"]
                                      for a in before for b in notes[x])
                before = notes[x]
                if not held:
                    places.append(x)
            for n, word in settle(syllables(sorted(tokens, key=lambda t: t[1])), places, 3.2 * sp).items():
                for s in notes[places[n]]:
                    out[s.i] = word
    return out
