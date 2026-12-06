"""PERSONA и «Память» LOVI AI: данные и правила. Всё лежит на этом компьютере, без окон и сети."""
import os
import re
import shutil
import time
import uuid

from .. import store as appstore
from . import voices

MOST = 5                      # персон можно сохранить
SKILL_TYPES = (".md", ".txt")
# Память локальной модели невелика (8192 токена на всё), поэтому добавка к указаниям ограничена.
SKILL_LIMIT = 3000      # знаков из одного файла навыка
FACTS_LIMIT, MEMORY_LIMIT = 800, 1000
ALL_LIMIT = 6000        # вся добавка: персона, навыки и память
CATEGORIES = ("Основное", "Личное", "Интересы", "Сфера деятельности", "Предпочтения: любит",
              "Предпочтения: не терпит", "Окружение", "Имущество")
FEMALE_VOICE, MALE_VOICE = voices.PAIR


def folder():
    path = appstore.data_dir() / "persona"
    path.mkdir(parents=True, exist_ok=True)
    return path


def today():
    return time.strftime("%d.%m.%Y")


# --- персоны ------------------------------------------------------------------------
def fresh(number=FEMALE_VOICE):
    return {"id": uuid.uuid4().hex[:12], "name": "Новая персона", "goal": "", "rules": "",
            "voice": number, "mood": voices.MOOD, "speed": 1.0, "facts": [], "skills": [],
            "avatar": "", "prompt": "", "met": False, "orb": "swarm", "tint": "", "art": ""}


class Book:
    """Персоны и выбранная из них."""

    def __init__(self):
        data = appstore._read("llm_personas.json", {})
        self.items = []
        for raw in data.get("list", [])[:MOST]:
            if isinstance(raw, dict) and raw.get("id"):
                self.items.append({**fresh(), **raw})
        self.active_id = data.get("active", "")

    def save(self):
        appstore._write("llm_personas.json", {"active": self.active_id, "list": self.items})

    def find(self, key):
        return next((p for p in self.items if p["id"] == key), None)

    @property
    def active(self):
        return self.find(self.active_id)

    def select(self, key):
        self.active_id = key if self.find(key) else ""
        self.save()

    def add(self):
        if len(self.items) >= MOST:
            return None
        item = fresh()
        self.items.append(item)
        self.save()
        return item

    def remove(self, key):
        self.items = [p for p in self.items if p["id"] != key]
        shutil.rmtree(folder() / key, ignore_errors=True)
        if self.active_id == key:
            self.active_id = ""
        self.save()

    # навыки: копия файла лежит рядом с персоной, модель читает её только как текст
    def attach(self, item, path):
        if not path.lower().endswith(SKILL_TYPES):
            raise ValueError("навык — это файл .md или .txt")
        if os.path.getsize(path) > 200_000:
            raise ValueError("файл навыка слишком большой")
        with open(path, "rb") as source:
            data = source.read()
        if b"\0" in data:
            raise ValueError("это не текстовый файл")
        place = folder() / item["id"]
        place.mkdir(parents=True, exist_ok=True)
        name = os.path.basename(path)
        (place / name).write_bytes(data)
        item["skills"] = [s for s in item["skills"] if s["name"] != name]
        item["skills"].append({"name": name, "on": True, "size": len(data)})
        self.save()

    def write(self, item, name, text, old=""):
        """Навык, написанный руками: новый или правка старого (old — прежнее имя)."""
        stem = "".join(c if c.isalnum() or c in " -_" else "" for c in name).strip()[:40]
        if not stem:
            raise ValueError("дай навыку название")
        if not text.strip():
            raise ValueError("навык пустой: напиши, что персона должна делать")
        data = text.strip()[:SKILL_LIMIT * 20].encode("utf-8")
        if len(data) > 200_000:
            raise ValueError("текст слишком длинный")
        file = stem.replace(" ", "-") + ".md"
        if file != old and any(s["name"] == file for s in item["skills"]):
            raise ValueError("навык с таким названием уже есть")
        place = folder() / item["id"]
        place.mkdir(parents=True, exist_ok=True)
        (place / file).write_bytes(data)
        on = next((s["on"] for s in item["skills"] if s["name"] == old), True)
        if old and old != file:
            self.detach(item, old)
        item["skills"] = [s for s in item["skills"] if s["name"] != file]
        item["skills"].append({"name": file, "on": on, "size": len(data), "own": True})
        self.save()

    def detach(self, item, name):
        item["skills"] = [s for s in item["skills"] if s["name"] != name]
        try:
            (folder() / item["id"] / os.path.basename(name)).unlink()
        except OSError:
            pass
        self.save()

    def skill_text(self, item, name):
        try:
            raw = (folder() / item["id"] / os.path.basename(name)).read_bytes()
        except OSError:
            return ""
        return raw.decode("utf-8-sig", "replace")[:SKILL_LIMIT]


# --- память о человеке ------------------------------------------------------------------
class Memory:
    def __init__(self):
        data = appstore._read("llm_memory.json", {})
        self.auto = bool(data.get("auto", True))
        self.smart = bool(data.get("smart", True))
        self.items = [i for i in data.get("items", []) if isinstance(i, dict) and i.get("text")]

    def save(self):
        appstore._write("llm_memory.json", {"auto": self.auto, "smart": self.smart,
                                            "items": self.items})

    def add(self, category, text, key=""):
        """key — для того, что бывает только одно (имя, город): новое заменяет старое."""
        text = text.strip().rstrip(".")[:200]
        if not text or secret(text):
            return None
        same = text.lower().replace("ё", "е")
        for item in self.items:
            if item["text"].lower().replace("ё", "е") == same:
                return None
        if key:
            self.items = [i for i in self.items if i.get("key") != key]
        item = {"id": uuid.uuid4().hex[:10], "cat": category, "text": text, "date": today(),
                "new": True, "key": key}
        self.items.append(item)
        del self.items[:-300]
        self.save()
        return item

    def edit(self, key, text):
        for item in self.items:
            if item["id"] == key:
                item["text"], item["new"] = text.strip()[:200], False
        self.items = [i for i in self.items if i["text"]]
        self.save()

    def forget(self, key=None):
        self.items = [] if key is None else [i for i in self.items if i["id"] != key]
        self.save()

    def grouped(self):
        return [(cat, [i for i in self.items if i["cat"] == cat]) for cat in CATEGORIES]


def secret(text):
    """Пароли, номера карт и документов не запоминаем."""
    return bool(re.search(r"парол|пин-?код|cvv|\bиин\b|паспорт|удостоверени", text, re.I)
                or re.search(r"(\d[ -]?){12,}", text))


THINGS = (r"айфон|iphone|телефон|смартфон|ноутбук|компьютер|макбук|планшет|наушник|колонк|"
          r"светильник|ламп|чайник|телевизор|камер|фотоаппарат|пианино|синтезатор|гитар|машин|"
          r"автомобил|велосипед|часы|принтер|плоттер|монитор|микрофон|квартир|дом\b|приставк")
PEOPLE = (r"друг|подруг|жена|муж\b|мама|папа|родител|брат|сестр|сын|дочь|ребен|коллег|начальник|"
          r"босс|сосед|знаком|бабушк|дедушк|девушка|парень")
SORT = (("Предпочтения: не терпит", r"не люблю|не нрав|ненавижу|терпеть не могу|бесит|раздража"),
        ("Предпочтения: любит", r"люблю|нравит|нравят|обожаю|предпочитаю|в восторге"),
        ("Окружение", rf"\b(мой|моя|мои|моего|моей)\s+({PEOPLE})|адрес|\bулиц|кафе|часто бываю"),
        ("Имущество", rf"у меня (есть |)\S*\s*.*({THINGS})|\bмой ({THINGS})|\bмоя ({THINGS})|"
                      rf"купил[а]? .*({THINGS})"),
        ("Сфера деятельности", r"работаю|работа в|должност|профессия|фирм|компани|клиент|учусь"),
        ("Интересы", r"хобби|увлекаюсь|занимаюсь|играю|коллекциониру|хожу на|смотрю|читаю"),
        ("Личное", r"меня зовут|мое имя|мне \d|я живу|я из|родил|день рождения"))


def sort_into(text):
    said = text.lower().replace("ё", "е")
    return next((cat for cat, pattern in SORT if re.search(pattern, said)), "Основное")


# Фразы, из которых память пополняется сама. Только то, что человек сказал о себе прямо.
SINGLE = (("name", "Личное", r"\bменя зовут\s+([A-ZА-ЯЁӘҒҚҢӨҰҮҺІ][\w-]{1,30})", "Зовут {0}"),
          ("age", "Личное", r"\bмне\s+(\d{2})\s+(?:лет|год)", "Возраст: {0}"),
          ("city", "Личное", r"\bя\s+живу\s+в\s+([^.,!?\n]{2,40})", "Живёт в {0}"),
          ("job", "Сфера деятельности", r"\bя\s+работаю\s+([^.!?\n]{3,90})", "Работает {0}"))
MANY = (r"\b(?:я\s+(?:очень\s+|тоже\s+)?(?:люблю|обожаю|ненавижу|не люблю|увлекаюсь|занимаюсь|"
        r"играю на|коллекционирую)|мне\s+(?:очень\s+)?(?:не\s+)?нрав\w+|терпеть не могу|"
        r"у меня есть|мо[йяи]\s+(?:" + PEOPLE + r"))\b[^.!?\n]{2,90}")


def learn(memory, said):
    """Что нового о человеке в его сообщении. Возвращает добавленные записи."""
    if not memory.auto or len(said) > 1500 or "?" in said and len(said) < 60:
        return []
    found = []
    for key, category, pattern, form in SINGLE:
        match = re.search(pattern, said, re.I)
        if match:
            found.append(memory.add(category, form.format(match.group(1).strip()), key))
    for match in re.finditer(MANY, said, re.I):
        phrase = match.group(0).strip()
        found.append(memory.add(sort_into(phrase), phrase[0].upper() + phrase[1:]))
    return [item for item in found if item]


REMEMBER = re.compile(r"^\s*(?:пожалуйста,?\s+)?(?:запомни|запиши (?:себе|в память)|"
                      r"сохрани в память)(?:\s+себе)?[\s:,—-]+(?:что\s+)?(.{3,})$", re.I | re.S)


def asked_to_remember(said):
    match = REMEMBER.match(said)
    if not match or re.match(r"(это|его|ее|её)\s*$", match.group(1).strip(), re.I):
        return ""
    return match.group(1).strip()


# --- «умная» память: факты выделяет сама модель --------------------------------------
ABOUT_SELF = re.compile(r"\b(я|мне|меня|мной|мой|моя|мои|мо[её]|у нас|мы|наш[аеи]?)\b", re.I)
EXTRACT = ("Выпиши из сообщения прочные факты, которые человек ПРЯМО сказал о себе, своей работе, "
           "вкусах, близких и вещах. Ничего не додумывай. Сиюминутные просьбы и вопросы — не "
           "факты. Каждый факт отдельной строкой: Категория | факт. Категории: "
           + "; ".join(CATEGORIES) + ". Если таких фактов нет, ответь одним словом: НЕТ.")


def worth_reading(said):
    """Стоит ли отдавать сообщение модели: человек говорит о себе и без секретов."""
    return 15 <= len(said) <= 1500 and bool(ABOUT_SELF.search(said)) and not secret(said)


def _stems(text):
    return {word[:4] for word in re.findall(r"\w{3,}", text.lower().replace("ё", "е"))}


def extracted(memory, said, answer):
    """Разобрать ответ модели и добавить новое. Берём только то, что опирается на слова
    человека: так выдумки модели в память не попадают."""
    heard, added = _stems(said), []
    for line in answer.splitlines()[:8]:
        category, bar, fact = line.strip(" -•*\t").partition("|")
        fact = fact.strip(" .*")
        category = next((c for c in CATEGORIES if c.lower() == category.strip(" *").lower()), "")
        words = _stems(fact)
        if not bar or not category or not words or secret(fact) \
                or len(words & heard) * 2 < len(words) \
                or any(words <= _stems(i["text"]) for i in memory.items):
            continue
        item = memory.add(category, fact[0].upper() + fact[1:])
        if item:
            added.append(item)
        if len(added) == 3:
            break
    return added


# --- что получает модель --------------------------------------------------------------
def newest(lines, limit):
    """Свежие строки, пока помещаются."""
    kept, size = [], 0
    for line in reversed(lines):
        if size + len(line) <= limit:
            kept.insert(0, line)
            size += len(line)
    return kept


def instructions(book, memory):
    """Добавка к указаниям модели: выбранная персона и то, что известно о человеке.

    Навыки идут последними и занимают только оставшееся место."""
    out = []
    item = book.active
    if item:
        out.append(f"Сейчас ты — персона по имени «{item['name']}».")
        if item["goal"]:
            out.append("Твоя цель: " + item["goal"][:500])
        if item["rules"]:
            out.append("Правила общения:\n" + item["rules"][:3000])
        facts = newest(["- " + f["text"] for f in item["facts"]], FACTS_LIMIT)
        if facts:
            out.append("Тебя просили запомнить:\n" + "\n".join(facts))
    known = newest([f"- {category}: {entry['text']}" for category, items in memory.grouped()
                    for entry in items], MEMORY_LIMIT)
    if known:
        out.append("Что известно о собеседнике (учитывай молча, не пересказывай без повода):\n"
                   + "\n".join(known))
    room = ALL_LIMIT - len("\n\n".join(out))
    for skill in item["skills"] if item else ():
        head = f"Навык «{skill['name']}»:\n"
        if not skill["on"] or room - len(head) - 2 < 100:
            continue
        text = book.skill_text(item, skill["name"])[:room - len(head) - 2]
        if text:
            out.append(head + text)
            room -= len(head) + len(text) + 2
    return "\n\n".join(out)


# --- «Быстрое знакомство» ----------------------------------------------------------------
QUESTIONS = tuple((part, q) for part, qs in (
    ("Цель", ("Зачем ты меня создаёшь?", "В какой сфере помогать: работа, музыка, учёба, здоровье "
              "или личное?", "Какой результат через месяц будет успехом?",
              "Что тебе нужнее: готовый результат, объяснения, идеи или контроль?",
              "Какие задачи будешь давать чаще всего?", "Как часто будем общаться?")),
    ("О пользователе", ("Какой у тебя уровень в этой теме?", "Что уже пробовал и что не сработало?",
                        "Сколько времени готов тратить за раз?", "Что тебя в этой теме раздражает?",
                        "Какими инструментами пользуешься?", "Ты работаешь один или с людьми?")),
    ("Характер", ("Кем мне быть: коллегой, наставником, другом или строгим критиком?",
                  "Обращаться на «ты» или на «вы»?", "Какой нужен тон разговора?",
                  "Как говорить о твоих ошибках?", "Мне с тобой спорить?",
                  "Чьей манере общения мне подражать?")),
    ("Ответы", ("Какой длины делать ответы?", "Что удобнее: сплошной текст, списки или таблицы?",
                "Сколько вариантов предлагать?", "На каком языке отвечать?",
                "Задавать ли уточняющие вопросы?", "Приведи пример идеального ответа.")),
    ("Границы", ("Чего мне не делать никогда?", "О чём не заговаривать первым?",
                 "Напоминать ли о твоих целях?", "Что мне обязательно помнить о тебе?",
                 "Как поймёшь, что я полезен?", "Что ещё важно, о чём я не спросил?")),
) for q in qs)
# Знакомство в «Памяти»: не про задачи персоны, а про самого человека. Живые вопросы,
# где можно ответить в одну строку. (раздел, вопрос, как запомнить, куда в память)
ME_QUESTIONS = (
    ("Знакомство", "Для начала просто: как тебя называть? Имя, прозвище, как удобно.",
     "Зовут", "Основное"),
    ("Знакомство", "Откуда ты и где сейчас живёшь? Город или даже район, если не секрет.",
     "Живёт", "Основное"),
    ("Знакомство", "Чем занимаешься днём? Работа, учёба или что-то своё: рассказывай, "
                   "как другу, который спросил «ну, как ты там?».", "Занимается", "Сфера деятельности"),
    ("Знакомство", "Что в этом деле у тебя получается лучше всего? Можно похвастаться.",
     "Сильные стороны", "Сфера деятельности"),
    ("Вкусы", "Представь свободный вечер без дел и обязательств. Чем бы его занял?",
     "Свободное время", "Интересы"),
    ("Вкусы", "Назови три вещи — музыка, фильмы, игры, еда, что угодно, — от которых ты "
              "в восторге.", "Любит", "Предпочтения: любит"),
    ("Вкусы", "А теперь тёмная сторона: что тебя бесит так, что хочется закрыть вкладку?",
     "Не терпит", "Предпочтения: не терпит"),
    ("Вкусы", "Ты скорее сова или жаворонок, и как переносишь понедельники?",
     "Режим", "Личное"),
    ("Люди", "Кто рядом и о ком мне стоит знать: семья, друзья, коллеги, питомцы? "
             "Достаточно имён и кто кем приходится.", "Рядом", "Окружение"),
    ("Люди", "Кто для тебя пример или кого ты мог бы слушать часами?",
     "Вдохновляет", "Интересы"),
    ("Мечты", "Над чем ты работаешь сейчас или о чём мечтаешь? Хоть крошечная цель, хоть безумная.",
     "Цель", "Личное"),
    ("Мечты", "Что хотел бы уметь через год, чего не умеешь сегодня?",
     "Хочет научиться", "Личное"),
    ("Общение", "Как со мной разговаривать: коротко и по делу, с шутками и сарказмом, "
                "или подробно и с душой? Можно «на ты» или «на вы».", "Манера общения",
     "Предпочтения: любит"),
    ("Общение", "Последний: что ещё нужно знать, чтобы я не попадал впросак? Любая мелочь, "
                "которую обычно приходится объяснять заново.", "Важно", "Основное"),
)
SKIP = re.compile(r"^\s*(пропусти\w*|дальше|не знаю|пропуск)\W*$", re.I)
BACK = re.compile(r"^\s*(назад|вернись)\W*$", re.I)
STOP = re.compile(r"^\s*(хватит|стоп|закончи\w*|достаточно|подведи итог)\W*$", re.I)
SUMMARY = ("Ниже вопросы и ответы знакомства. Составь из них правила для ассистента: короткие "
           "пункты от второго лица («Отвечай…», «Не…»), потом абзац «О пользователе». Только то, "
           "что есть в ответах, без домыслов и без вступления.")


class Interview:
    def __init__(self, key, way, questions=None):
        self.key, self.way = key, way          # way: text | voice | call
        self.questions = questions or QUESTIONS
        self.step, self.answers = 0, {}

    @property
    def me(self):
        """Знакомство из «Памяти»: вопросы про человека, а не про задачи персоны."""
        return self.questions is ME_QUESTIONS

    @property
    def done(self):
        return self.step >= len(self.questions)

    def question(self):
        return self.questions[self.step][1]

    def facts(self):
        """Ответы как факты для памяти: (раздел памяти, текст)."""
        return [(self.questions[i][3], f"{self.questions[i][2]}: {a}")
                for i, a in sorted(self.answers.items())]

    def hear(self, said):
        """Принять ответ. Дальше смотри done и question()."""
        if STOP.match(said):
            self.step = len(self.questions)
        elif BACK.match(said):
            self.step = max(0, self.step - 1)
        else:
            if not SKIP.match(said):
                self.answers[self.step] = said.strip()[:600]
            self.step += 1

    def talk(self):
        return "\n".join(f"{self.questions[i][1]}\n— {a}" for i, a in sorted(self.answers.items()))

    def plain_summary(self):
        """Без языковой модели: ответы по разделам как есть."""
        parts = {}
        for i, answer in sorted(self.answers.items()):
            parts.setdefault(self.questions[i][0], []).append(f"- {self.questions[i][1]} {answer}")
        return "\n".join(f"{name}:\n" + "\n".join(lines) for name, lines in parts.items())


# --- аватарка ---------------------------------------------------------------------------
BANNED = re.compile(r"эрот|голы[йхме]|голая|голое|обнаж|\bню\b|порн|секс|нижн\w+ бель|купальник|"
                    r"реб[её]н|\bдет(и|ей|ск)|школьн|подрост|малыш|девочк|мальчик|nude|naked|"
                    r"nsfw|sex|erotic|child|kid|teen|lolita|underage|bikini|lingerie", re.I)
# Всегда реализм; приписка зашита, чтобы у всех персон аватарки были в одном стиле.
AVATAR, RENDER = 300, 320  # размер файла и кадра, который просим у движка
STYLE = ("realistic ID photo of an adult {who}, {what}, head and shoulders portrait, square frame, "
         "facing the camera, fully clothed in modest everyday clothes, plain light grey "
         "background, soft studio light, no text")


def avatar_prompt(item, wish):
    """Зашитая приписка стиля + то, что написал человек. ValueError — такое не рисуем."""
    wish = " ".join(wish.split())[:200]
    if not wish:
        raise ValueError("Сначала напиши, что нарисовать")
    if BANNED.search(wish):
        raise ValueError("Такое не нарисую: только взрослые в обычной одежде")
    who = "woman" if voices.female(item["voice"]) else "man"
    return STYLE.format(what=wish, who=who)
