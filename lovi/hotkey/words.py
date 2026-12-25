"""Просьба словами → сценарий. Сначала понятные правила: они мгновенные и не выдумывают. Не хватило — собирает
модель LOVI AI, но её ответ проходит через список узлов: незнакомое и опасное отбрасывается."""
import json
import re

from . import ready, steps as nodes, textwork
from .ready import s

NOUN = r"(сценари\w*|горяч\w+ клавиш\w*|хот[- ]?ке\w*|hot ?key\w*|шорткат\w*|сочетани\w+( клавиш)?|автоматизаци\w*|макрос\w*)"
MAKE = r"(созда\w*|сдела\w*|настро\w*|добав\w*|придума\w*|собер\w*|постав\w*|назнач\w*|хочу|нуж\w+|запрограммиру\w*|предлож\w*)"
RUN = re.compile(r"^\s*(запусти|выполни|включи|прогони|сделай)\w*\s+(мой\s+|мне\s+)?(сценарий\s+)?[«\"]?(.+?)[»\"]?\s*[.!]?\s*$", re.I)
COMBO = re.compile(r"(?i)\b((?:(?:ctrl|control|контрол|ктрл|alt|альт|lalt|ralt|shift|шифт|win|вин)\s*\+\s*)+)([a-zа-яё]{4,7}|[a-zа-яё0-9]|f\d{1,2})\b|\b(f\d{1,2})\b")
MODS = {"ctrl": "ctrl", "control": "ctrl", "контрол": "ctrl", "ктрл": "ctrl", "alt": "alt", "альт": "alt", "lalt": "alt", "ralt": "alt", "shift": "shift", "шифт": "shift", "win": "win", "вин": "win"}
APPS = {"корел": "CorelDRAW", "corel": "CorelDRAW", "фотошоп": "Photoshop", "photoshop": "Photoshop", "хром": "Chrome", "chrome": "Chrome", "телеграм": "Telegram", "telegram": "Telegram",
        "ворд": "Word", "word": "Word", "эксел": "Excel", "excel": "Excel", "фигм": "Figma", "figma": "Figma", "иллюстратор": "Illustrator", "illustrator": "Illustrator", "блокнот": "Notepad",
        "браузер": "Chrome", "obs": "OBS", "fl studio": "FL Studio", "whatsapp": "WhatsApp", "ватсап": "WhatsApp", "steam": "Steam", "spotify": "Spotify", "яндекс": "Yandex"}
PLACES = {"загрузк": "~/Downloads", "рабоч\\w+ стол": "~/Desktop", "документ": "~/Documents", "картинк": "~/Pictures", "изображени": "~/Pictures"}
SITES = {"ютуб": "youtube.com", "youtube": "youtube.com", "инстаграм": "instagram.com", "instagram": "instagram.com", "почт": "mail.google.com", "gmail": "mail.google.com", "вк": "vk.com"}


def combo_of(text):
    """Сочетание, названное в тексте, как хранит программа; "" — не названо."""
    for m in COMBO.finditer(text):
        if m[3]:
            return ready.key(m[3].upper()) if ready.keys.custom("custom::" + m[3].upper()) else ""
        mods = list(dict.fromkeys(MODS[p.strip().lower()] for p in m[1].split("+") if p.strip()))
        last = m[2].lower()
        last = "SPACE" if last in ("space", "пробел") else last.upper()
        if len(last) == 1 and "А" <= last <= "Я":
            last = textwork.swap_layout(last).upper()
        found = "custom:" + "+".join(mods) + ":" + last
        if ready.keys.custom(found):
            return found
    return ""


def app_in(text):
    return next((name for word, name in APPS.items() if re.search(r"\b" + word, text)), "")


def place_in(text, usual="~/Downloads"):
    return next((path for word, path in PLACES.items() if re.search(r"\b" + word, text)), usual)


def when_in(text):
    """Чем запускать: клавиши, время, файл в папке или программа."""
    combo = combo_of(text)
    if combo:
        return {"kind": "keys", "combo": combo}
    m = re.search(r"\b(?:в|к)\s+([01]?\d|2[0-3])(?:[:.]([0-5]\d)|\s*(?:час\w*|утра|вечера|ч\b))", text)
    if m and re.search(r"кажд|по будн|по выходн|ежедневн|утр|вечер|понедельник|вторник|сред[уы]|четверг|пятниц|суббот|воскресен", text):
        hour = int(m[1]) + (12 if "вечера" in m[0] and int(m[1]) < 12 else 0)
        names = ("понедельник", "вторник", "сред", "четверг", "пятниц", "суббот", "воскресен")
        days = [n for n, w in enumerate(names) if re.search(r"\b" + w, text)] or ([0, 1, 2, 3, 4] if "по будн" in text else [5, 6] if "по выходн" in text else list(range(7)))
        return {"kind": "time", "at": f"{hour}:{m[2] or '00'}", "days": days}
    if re.search(r"(когда|если|как только)[^,.]{0,40}(появ|упад|скача|полож|кину|прид)\w*", text) and re.search(r"папк|загрузк|рабоч\w+ стол|файл|pdf|пдф|фото|картинк|видео", text):
        mask = next((m_ for w, m_ in (("пдф|pdf", "*.pdf"), ("фото|картинк|jpg|png", "*.jpg,*.jpeg,*.png,*.webp"), ("видео|mp4", "*.mp4,*.mov"), ("архив|zip", "*.zip,*.rar"), ("cdr|макет", "*.cdr")) if re.search(w, text)), "*")
        return {"kind": "file", "folder": place_in(text), "mask": mask}
    m = re.search(r"(когда|если|как только)[^,.]{0,24}(откро|запу(щ|ст)|включ)\w*([^,.]{0,24})", text)
    if m and app_in(m[0]):
        return {"kind": "app", "app": app_in(m[0])}
    return {"kind": "keys", "combo": ""}


ORIGINAL = [""]


def quoted(text):
    text = ORIGINAL[0] or text              # регистр в кавычках важен: «ИП Бгашев»
    m = re.search(r"[«\"“]([^»\"”]+)[»\"”]", text)
    return m[1] if m else ""


SIGN = {"градус": "°", "тенге": " ₸", "рубл": " ₽", "доллар": " $", "евро": " €", "процент": "%", "ударени": "\u0301", "авторск": "©", "копирайт": "©", "номер": "№", "точк": ".", "запят": ",", "восклицат": "!"}
LOOK = (("bold", r"жирн"), ("italic", r"курсив|наклонн"), ("strike", r"зач[её]ркн|перечеркн"), ("under", r"подч[её]ркн"), ("super", r"верхн\w+ индекс|степен|надстрочн"), ("sub", r"нижн\w+ индекс|подстрочн"),
        ("spoiler", r"спойлер"), ("mark", r"маркер|подсвет"), ("middle", r"текст\w* по центру|центрир"), ("clear", r"(сними|убер\w*|сброс\w*) (формат|оформ)"))
CHANGE = (("layout", r"раскладк"), ("upper", r"капс|заглавн|верхн\w+ регистр|больш\w+ букв"), ("lower", r"строчн|нижн\w+ регистр|маленьк\w+ букв"), ("typography", r"[её]лочк|кавычк|типограф"),
          ("oneline", r"перенос\w*( строк)?"), ("translit", r"транслит|латиниц"), ("money", r"прописью"), ("noemoji", r"(убер|удал)\w* (все )?(эмодзи|смайл)"), ("number", r"пронумер"),
          ("sort", r"по алфавиту|отсортир\w* строк"), ("unique", r"(повтор|дубл)\w*( строк)"), ("spaced", r"разряд"))


def sign_step(m, text):
    word = m[0]
    mark = quoted(text) or next((v for k, v in SIGN.items() if k in word), "")
    if len(mark) > 6 and not re.search(r"(после|до|перед|вокруг|выделенн)", text):
        return None
    if not mark:
        found = re.search(r"(?:знак|символ|смайл\w*|эмодзи)\s+([^\w\s]+)", text)
        mark = found[1] if found else ""
    if "ударени" in word or "ударени" in text and not quoted(text):
        return s("accent")
    if not mark:
        return None
    pair = {"«": "»", "(": ")", "[": "]", "{": "}"}
    if re.search(r"(с двух сторон|вокруг|оберни|обрами|скобк|в кавычк)", text):
        return s("wrap", before=mark, after=pair.get(mark, mark))
    return s("wrap", before=mark, after="") if re.search(r"(перед|до) (выдел|слов|букв|числ|текст)", text) else s("wrap", before="", after=mark)


def ai_step(how, back):
    return lambda m, t: s("ai", how=how, back=back)


# (что ищем, как сделать шаг). Порядок шагов — по месту в просьбе, а не в этом списке
RULES = (
    (r"ударени\w*", lambda m, t: s("accent")),
    (r"(знак|символ|приставк|скобк|добав\w*|допиш\w*|встав\w*|постав\w*|оберн\w*)[^.]{0,30}(градус|тенге|рубл|доллар|евро|процент|скобк|кавычк|авторск|копирайт|[«\"“][^»\"”]+[»\"”]|знак [^\w\s])\w*", sign_step),
    *((pattern, lambda m, t, how=how: s("look", how=how)) for how, pattern in LOOK),
    *((pattern, lambda m, t, how=how: s("change", how=how)) for how, pattern in CHANGE),
    (r"(замен\w*) [«\"“]([^»\"”]+)[»\"”] на [«\"“]([^»\"”]*)[»\"”]", lambda m, t: s("swap", rule=False, **dict(zip(("find", "to"), re.findall(r"[«\"“]([^»\"”]*)[»\"”]", ORIGINAL[0])[:2])))),
    (r"(исправ\w*|провер\w*) (мне )?(ошибк|опечатк|текст|грамот|выделен)\w*", ai_step("fix", True)),
    (r"(перев(ед|од|ест)\w*)[^.]{0,30}(казах)\w*", ai_step("to:kk", True)), (r"(перев(ед|од|ест)\w*)[^.]{0,30}(англ)\w*", ai_step("to:en", True)),
    (r"(перев(ед|од|ест)\w*)[^.]{0,20}(текст|выделен|русск|письм)\w*", ai_step("to:ru", True)),
    (r"(сократи|короче|ужми)\w*( текст| письм)?\w*", ai_step("brief", True)), (r"дел(овой|овым) (тон|стил)\w*", ai_step("formal", True)), (r"(ответ\w* на (письм|сообщ))\w*", ai_step("reply", False)),
    (r"(достан|вытащ|собер|найд)\w* (все )?(телефон|номер)\w*", lambda m, t: s("dig", what="phones")), (r"(достан|вытащ|собер|найд)\w* (все )?(почт|email|мейл)\w*", lambda m, t: s("dig", what="mails")),
    (r"(посчита\w*|сосчита\w*) (сумм|всё|все|числ)\w*", lambda m, t: s("dig", what="total")), (r"(посчита\w*|реш\w*) (пример|выражен|выделен)\w*", lambda m, t: s("count", keep=True)),
    (r"(напечата\w*|встав\w*|пиш\w*|пис\w*|напиш\w*|печата\w*) (мой |мою |текст |фразу |адрес |реквизит\w* )*[«\"“]([^»\"”]{2,})[»\"”]", lambda m, t: s("type", text=quoted(t) or m[3])),
    (r"рыб[уыа]\b|lorem", lambda m, t: s("invent", what="fish", size=300)), (r"(встав|придума|создай|сгенерир)\w* (дат[уа]|сегодняшн)\w*", lambda m, t: s("invent", what="date", size=8)), (r"(придума|сгенерир|встав)\w* (сложн\w+ |нов\w+ )?парол\w*", lambda m, t: s("invent", what="password", size=16)),
    (r"скача\w*[^,.]{0,24}(песн|музык|звук|трек|аудио|mp3)\w*", lambda m, t: s("download", what="audio")), (r"скача\w*[^,.]{0,24}(видео|ролик|клип|ссылк)\w*", lambda m, t: s("download", what="video")),
    (r"(минус(овк\w*)?\b|убер\w* голос|удал\w* голос|без голоса|караоке)", lambda m, t: s("minus", keep="minus")), (r"(только голос|остав\w* голос|акапел)\w*", lambda m, t: s("minus", keep="voice")),
    (r"(сожми|сжать|сожм|сжима|уменьш\w* вес)\w*", lambda m, t: s("press")), (r"(убер\w*|удал\w*|выреж\w*) фон", lambda m, t: s("bg")), (r"(увелич\w*) (фото|картинк|изображ)\w*", lambda m, t: s("up")),
    (r"(в|формат\w*) (jpg|png|webp|mp3|wav|mp4|gif)\b", lambda m, t: s("convert", format=m[2].upper())),
    (r"(текст с экрана|прочита\w* (с )?экран|считай с экрана)", lambda m, t: s("screen")),
    (r"(отправ|скин|перекин|пошл)\w*[^,.]{0,20}(телефон|айфон)\w*|на телефон", lambda m, t: s("phone")),
    (r"(спря(ч|т)|скр(ой|ы)|сверн)\w*[^,.]{0,16}(вс[её]|окн|стол)\w*", lambda m, t: s("hide")), (r"(верн\w*|вторым нажатием)[^,.]{0,20}(окн|обратно|вс[её]|назад)\w*", lambda m, t: [s("second"), s("show")]),
    (r"(выключ\w*|отключ\w*|вырубь?|заглуш\w*)( весь| мой)? (звук|музык)\w*|тишин[ау]", lambda m, t: s("mute", what="sound", mode="on")), (r"(микрофон)\w*", lambda m, t: s("mute", what="mic", mode="switch")),
    (r"громкост\w*[^\d,.]{0,12}(\d{1,3})", lambda m, t: s("volume", level=min(100, int(m[1])))), (r"(пауз|останов\w* музык|следующ\w+ трек)\w*", lambda m, t: s("media", what="next" if "следующ" in m[0] else "play")),
    (r"(выключ\w*|отключ\w*|убер\w*) уведомлени\w*|не беспокоить", lambda m, t: s("notices", mode="off")), (r"включ\w* уведомлени\w*", lambda m, t: s("notices", mode="on")),
    (r"т[её]мн\w+ тем\w*", lambda m, t: s("theme", kind="dark")), (r"светл\w+ тем\w*", lambda m, t: s("theme", kind="light")), (r"(смени|переключ)\w* тем\w*", lambda m, t: s("theme", kind="switch")),
    (r"яркост\w*[^\d,.]{0,12}(\d{1,3})", lambda m, t: s("bright", level=min(100, int(m[1])))),
    (r"(окн\w*|его|программ\w*)[^,.]{0,14}(слева|влево|на лев\w+)", lambda m, t: s("place", spot="left", app="", screen=1)), (r"(окн\w*|его|программ\w*)[^,.]{0,14}(справа|вправо|на прав\w+)", lambda m, t: s("place", spot="right", app="", screen=1)),
    (r"поверх (всех|остальн|окон)\w*", lambda m, t: s("pin", app="")), (r"закр(ой|ы)\w* (все )?(программ|окн|вс[её])\w*", lambda m, t: s("close", app="")),
    (r"заблокир\w*|блокировк\w* (экран|комп)\w*", lambda m, t: s("lock")), (r"усып\w*|в сон\b|режим сна", lambda m, t: s("sleep", act="sleep")), (r"выключ\w* (комп|ноут|пк)\w*", lambda m, t: s("sleep", act="off")), (r"перезагруз\w*", lambda m, t: s("sleep", act="restart")),
    (r"(разлож|рассортир|наведи порядок|разбер)\w*[^,.]{0,24}(загрузк|папк|файл|стол)\w*", lambda m, t: s("sort", folder=place_in(t))), (r"(очист|убер|почист)\w* (мусор|временн|temp|кэш)\w*", lambda m, t: s("sweep", bin=False)),
    (r"созда\w* (нов\w+ )?(папк)\w*", lambda m, t: [s("ask", question="Как назвать?"), s("folders", tree="{ответ}", folder=place_in(t, "~/Desktop"))]),
    (r"переимен\w*", lambda m, t: s("rename", name="{имя} {дата-файл}")), (r"выделенн\w+ файл\w*", lambda m, t: s("picked")),
    (r"(свеж|последн)\w+ (файл|pdf|пдф|скачанн)\w*", lambda m, t: s("newest", folder=place_in(t), mask="*.pdf" if re.search("pdf|пдф", m[0]) else "*", count=1)),
    (r"открой\w* папк\w*|покаж\w* в папке", lambda m, t: s("reveal", folder="")), (r"(в|на) (ссылк|буфер)\w*", lambda m, t: None),
    (r"(https?://\S+|\b[a-z0-9-]+\.(com|ru|kz|org|net|io|ai|app|me)(/\S*)?)", lambda m, t: s("site", url=m[1].rstrip(".,"))),
    (r"(подожд\w*|через) (\d+) сек\w*", lambda m, t: s("wait", seconds=int(m[2]))),
)
DANGER = ("command", "kill")            # это человек добавляет только сам


def wants(text):
    """Просит ли человек сделать сценарий: "make", "run", "open" или None."""
    low = text.lower().replace("ё", "е")
    if re.match(r"\s*(как|почему|зачем|что такое)\b", low):
        return None
    if re.search(MAKE + r"\b[^.]{0,40}" + NOUN, low) or re.search(NOUN + r"[^.]{0,20}(чтобы|котор|:|для|на )", low):
        return "make"
    if COMBO.search(low) and re.search(r"\b(по|на|чтобы|когда|при нажатии|нажим\w*|жму)\b", low) and collect(low):
        return "make"
    if re.search(r"(когда|как только|каждый день|кажд\w+ утр\w+|по будням)", low) and re.search(r"(автоматическ|сам(а|о)?\b|запускай|делай|открывай|сжимай)", low) and when_in(low).get("kind") != "keys" and collect(low):
        return "make"
    if re.search(r"(покажи|открой|где|мои)\w* [^.]{0,12}" + NOUN, low):
        return "open"
    return None


def collect(text):
    """Шаги, найденные в просьбе, по порядку."""
    ORIGINAL[0] = text
    low = " " + text.lower().replace("ё", "е") + " "
    found = []
    head = re.search(r"(когда|если|как только)[^,.:]{0,60}(появ|упад|скача|полож|кину|прид|откро|запу(щ|ст))\w*[^,.:]{0,30}[,.:]", low)       # условие — не действие
    start = head.end() if head else 0
    for pattern, make in RULES:
        m = re.compile(pattern).search(low, start)
        if m:
            step = make(m, low)
            for n, one in enumerate(step if isinstance(step, list) else [step] if step else ()):
                found.append((m.start(), n, m.end(), one))
    for word, name in APPS.items():
        for m in re.finditer(r"(открой|открыва|запуст|запуска|включ|и|,)\w*\s+(\w+\s+){0,1}(" + word + r")\w*", low[start:]):
            if re.search(r"открой|открыва|запуст|запуска|включ", low[start:start + m.end()]):
                found.append((start + m.start(3), 0, start + m.end(), s("app", app=name)))
    for word, url in SITES.items():
        m = re.compile(r"открой\w*[^.]{0,60}\b" + word).search(low, start)
        if m:
            found.append((m.end(), 0, m.end(), s("site", url=url)))
    found.sort(key=lambda one: one[:2])
    out, until, last = [], -1, None
    for at, _, end, step in found:
        if step in out or at < until and step["do"] in ("change", "look", "ai", "wrap") and last in ("accent", "wrap", "swap", "type", "change"):
            continue                            # один и тот же кусок просьбы — один шаг
        out.append(step)
        until, last = max(until, end), step["do"]
    if any(one["do"] == "accent" for one in out):
        out = [one for one in out if one["do"] != "wrap"]
    return out


def shaped(steps, when):
    """Дописать очевидное: откуда взять файл, что показать в конце."""
    names = [one["do"] for one in steps]
    files = {"press", "convert", "bg", "up", "scan", "glue", "pack", "transcribe", "minus", "phone", "rename", "carry", "trash"}
    gives = {"picked", "newest", "download", "folders"}
    first = next((n for n, name in enumerate(names) if name in files), None)
    if first is not None and when["kind"] != "file" and not gives & set(names[:first]):
        steps = [s("picked"), *steps]
    if steps and steps[-1]["do"] in ("press", "convert", "bg", "up", "minus", "glue", "pack", "download"):
        steps = [*steps, s("reveal", folder="")]
    if "screen" in names and names[-1] == "screen":
        steps = [*steps, s("copy", text="{текст}")]
    return steps


def title(steps):
    """Имя по делу: первые два шага."""
    named = []
    for one in steps:
        step = nodes.STEPS[one["do"]]
        if one["do"] in ("picked", "newest", "reveal", "ask", "wait", "second", "take", "copy"):
            continue
        choice = next((dict(f[4]).get(one.get(f[0])) for f in step.fields if f[2] == "choice"), None)
        named.append(choice if one["do"] in ("look", "change", "ai", "invent", "dig") and choice else step.title)
    return (" и ".join([named[0], *(n[0].lower() + n[1:] if not n.startswith("LOVI") else n for n in named[1:2])]) if named else "Мой сценарий")[:44]


def build(text):
    """Просьба → сценарий или None, если правил не хватило."""
    low = text.lower().replace("ё", "е")
    when, steps = when_in(low), collect(text)
    if steps:
        made = ready.blank()
        steps = shaped(steps, when)
        made.update(name=title(steps), note=text.strip()[:88], when=when, steps=steps, icon=nodes.STEPS[next((o for o in steps if o["do"] not in ("picked", "ask")), steps[0])["do"]].icon)
        return ready.tidy(made)
    best, most = None, 0
    for _, name, head, note, *_ in ready.READY:
        stems = {w[:5] for w in re.findall(r"\w{4,}", f"{head} {note}".lower().replace("ё", "е"))}
        hit = len(stems & {w[:5] for w in re.findall(r"\w{4,}", low)})
        if hit > most:
            best, most = name, hit
    if best is None or most < 2 and not re.search(NOUN, low):
        return None
    if most:
        made = ready.template(best)
        if when["kind"] != "keys" or when["combo"]:
            made["when"] = ready.when_of(when)
        return made
    return None


def prompt():
    rows = []
    for step in nodes.STEPS.values():
        if step.key in DANGER or any(f[2] == "layout" for f in step.fields):
            continue
        args = ", ".join(f"{f[0]}: " + ("|".join(k for k, _ in f[4]) if f[2] == "choice" else "true|false" if f[2] == "toggle" else "number" if f[2] in ("number", "seconds", "percent") else "text") for f in step.fields)
        rows.append(f"{step.key} — {step.title}, {step.about}" + (f" ({args})" if args else ""))
    return ("You turn a request into an automation for Windows. Use ONLY these steps:\n" + "\n".join(rows)
            + '\nAnswer with one JSON object and nothing else: {"name": "short Russian name", "steps": [{"do": "key", ...}]}. At most 8 steps. '
            'If the request cannot be done with these steps, answer {"steps": []}.')


def think(text, settings, say=lambda *_: None, stopped=lambda: False):
    """Собрать сценарий моделью LOVI AI. None — не вышло."""
    from ..llm import engine
    from ..screentext import deeds, smart
    key, path = deeds.thinker(settings)
    server = engine.shared()
    if not key or smart.busy(server):
        return None
    say(.1, "Продумываю шаги")
    if not (server.alive and str(server.model) == str(path)):
        server.start(path, say, stopped)
    try:
        answer, _ = server.chat([{"role": "system", "content": prompt()}, {"role": "user", "content": text}], False, lambda *_: None, stopped, temperature=.1)
    finally:
        smart.release(server)
    return from_answer(answer, text)


def from_answer(answer, text):
    found = re.search(r"\{.*\}", answer or "", re.S)
    try:
        got = json.loads(found[0]) if found else {}
    except ValueError:
        return None
    steps = [one for one in nodes.check(got.get("steps") if isinstance(got, dict) else None) if one["do"] not in DANGER]
    if not steps:
        return None
    made = ready.blank()
    made.update(name=str(got.get("name") or title(steps))[:44], note=text.strip()[:88], when=when_in(text.lower().replace("ё", "е")), steps=steps, icon=nodes.STEPS[steps[0]["do"]].icon)
    return ready.tidy(made)


def named(text, all_):
    """Сценарий, который просят запустить: «запусти рабочее место»."""
    m = RUN.match(text)
    if not m:
        return None
    asked = {w[:5] for w in re.findall(r"\w{3,}", m[4].lower().replace("ё", "е"))}
    for one in all_:
        mine = {w[:5] for w in re.findall(r"\w{3,}", one["name"].lower().replace("ё", "е"))}
        if mine and mine <= asked and len(asked) <= len(mine) + 1:
            return one
    return None
