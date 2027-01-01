"""От живой фразы к действию: «фото мутное, спаси» — это «Увеличить», хотя общих слов нет.

У каждого действия здесь лежат примеры, как о нём просят люди. Фраза сравнивается с ними по кускам
слов, поэтому окончания и мелкие опечатки не мешают. Ничего не скачивается, ответ мгновенный.

Похоже уверенно — действие запускается сразу. Подходят два — спрашиваем кнопками. Не похоже ни на
что — думает модель, но действия под файл ей выданы всегда. Меряется экзаменом tests/test_exam.py:
фраза понята неправильно — добавь её туда, потом похожий пример сюда."""
import functools
import math
import re

from . import skills

SURE = .50          # похоже настолько, что можно делать
NEAR = .34          # похоже, но рядом есть второй вариант: спросить
GAP = .10           # насколько первый должен оторваться от второго
MOST = 8            # столько действий видит модель на слабом компьютере

# (действие, настройки или как достать их из фразы, примеры через «;»)
EXAMPLES = (
    ("sound", "_sound_args", "сделай громче; прибавь громкость; звук тихий; слишком тихо, подними; ничего не слышно; "
     "усиль звук; сделай тише; убавь громкость; выровняй громкость; ускорь песню; сделай быстрее; замедли; "
     "сделай медленнее; снизь скорость; плавное начало и конец; затухание в конце; убери тишину по краям; "
     "в моно; один канал"),
    ("clean_voice", {"noise": True}, "убери шум; почисти запись; убери фоновый шум; шумит, почисти; убери гул и шипение; "
     "шипит, исправь; очисти голос от помех; шум ветра мешает"),
    ("clean_voice", {"pauses": True}, "вырежи паузы; убери молчание между фразами; сократи паузы"),
    ("voice_style", "_style_args", "подними тональность; опусти на тон ниже; на полтона выше; транспонируй; петь ниже; "
     "спеть на тон ниже; голос робота; как робот; голос как по радио; как по телефону; эффект зала; "
     "добавь реверберацию; эхо; голос глубже; бас в голосе; голос бурундука; звучит как подкаст"),
    ("remove_voice", {"keep": "minus"}, "сделай минус; минусовка; убери голос; убери вокал; убери слова; только музыка без слов; "
     "оставь музыку; спеть караоке; версия без певца; инструментал"),
    ("remove_voice", {"keep": "voice"}, "только голос; оставь вокал; акапелла; вытащи голос из песни; голос без музыки"),
    ("track_card", {}, "какая тональность; какой bpm; сколько ударов в минуту; какой темп у песни; какие аккорды; "
     "что за аккорды; в каком ключе; паспорт трека"),
    ("analyze_audio", {}, "разбери песню; проанализируй трек; анализ звука; разбор по частям; сделай midi"),
    ("piano_notes", {}, "ноты; ноты песни; партия для фортепиано; сыграть на пианино; переложи на пианино; партитура; ноты с квартетом; ноты для скрипки и рояля; переделай песню в джаз"),
    ("transcribe", {}, "расшифруй; что говорят; что тут говорят; о чем говорят; выпиши текст; текст песни; "
     "переведи речь в текст; запиши слова; сделай субтитры; расшифровка интервью; что он сказал; напиши что сказано"),
    ("trim", "_trim_args", "обрежь; отрежь начало; отрежь конец; отрежь хвост; убери начало; укороти; оставь первые секунды; "
     "первые 30 секунд; вырежи кусок; вырежи с по; слишком длинное; фрагмент; порежь; нарежь; сделай рингтон; "
     "отрежь первые секунды"),
    ("metro_song", {}, "метроном под песню; метроном в темпе трека"),
    ("play_music", {}, "послушать; дай послушать; поставь песню; включи трек; проиграй"),
    ("convert", "_format", "переведи в mp3; в wav; в mp4; в png; в jpg; в webp; в m4a; сделай jpg; нужен png; преврати в png; "
     "перегони в mp4; другой формат; смени формат; не открывается, нужен mp4; пересохрани; сохрани в формате"),
    ("convert", {"format": "MP3"}, "вытащи звук из видео; только звук из ролика; аудио из видео; достань музыку из видео; звук отдельно; "
     "нужна только звуковая дорожка"),
    ("convert", {"format": "GIF"}, "гифка; сделай gif; анимация из видео; зацикленная картинка"),
    ("convert", {"format": "PDF"}, "собери фото в pdf; картинки в один пдф; из фото сделай pdf; все фото одним pdf"),
    ("convert", {"format": "JPG"}, "страницы pdf в картинки; листы картинками; каждую страницу в jpg; pdf в фото; сделай картинками"),
    ("compress", "_compress_args", "сожми; уменьши вес; весит много; слишком тяжелый; файл большой; не лезет в почту; не отправляется; "
     "сделай легче; полегче; уменьши размер файла; сайт не принимает, большой вес; максимум мегабайт; влезть в 10 мб"),
    ("video_edit", {"op": "vertical"}, "вертикальное видео; вертикалка; для рилса; для сторис; под тикток; 9:16; формат телефона"),
    ("video_edit", {"op": "square"}, "квадратное видео; сделай квадратным; 1:1"),
    ("video_edit", {"op": "mute"}, "убери звук из видео; видео без звука; заглуши видео; выключи звук"),
    ("video_edit", "_video_rotate", "поверни видео; видео на боку; видео лежит; переверни ролик; вверх ногами; снято боком; картинка набок"),
    ("video_edit", {"op": "join"}, "склей видео; соедини ролики; объедини клипы; собери в один ролик; одно видео из нескольких"),
    ("remove_background", "_back", "убери фон; без фона; удали фон; прозрачный фон; прозрачность вместо фона; на белом фоне; белый фон; "
     "вырежи объект; вырежи человека из фото; вырежи предмет; отдели от фона; фон не нужен; убери задний план"),
    ("upscale", "_upscale_args", "увеличь фото; повысь качество; мутное фото; размыто; нечеткое; сделай четче; резче; плохое качество; "
     "улучши фото; мало пикселей; низкое разрешение; для печати большое; спаси фото; пиксели видно; "
     "увеличь без потери качества; размер больше"),
    ("erase_object", "_erase_args", "убери провод; сотри надпись; убери человека с фото; удали прохожего; убери лишнее; замажь; "
     "убери водяной знак с фото; сотри дату; убери предмет; убери прыщ; убери мусор"),
    ("photo_adjust", "_adjust_args", "теплее; потеплее; холоднее; ярче; светлее; темное фото, осветли; темнее; контрастнее; сочнее; "
     "насыщеннее цвета; подними тени; желтит; поправь цвет; баланс белого; виньетка; слишком темное; пересвечено"),
    ("photo_filter", "_said", "фильтр; черно-белое; чб; как в кино; пленка; в пленочном стиле; ретро; под старину; винтаж; вечерний"),
    ("vectorize", {}, "в вектор; в кривые; сделай svg; для плоттера; для резки; логотип в вектор; трассировка; контур для плоттера"),
    ("photo_show", {"action": "slideshow"}, "слайдшоу; покажи фото по очереди; показ фотографий"),
    ("photo_show", {"action": "compare"}, "сравни фото; до и после; какая разница между ними; сравнить два снимка"),
    ("scan_document", "_scan_words", "сделай скан; отсканируй; отсканируй документ; фото документа в скан; как со сканера; чистый скан; "
     "убери тени с документа; выровняй фото документа; чек в pdf; скан паспорта; ровный документ из фото"),
    ("pdf_ocr", {"format": "docx"}, "распознай скан; текст из скана; скан в текст; это скан, нужен текст; что здесь написано; что написано на фото; вытащи текст; "
     "оцифруй; из pdf в word; pdf в ворд; сделай из него word; нужен текст, а не картинка"),
    ("pdf_split", "_split", "раздели pdf; разбей по страницам; достань страницу; вытащи листы; каждую страницу отдельно; "
     "отдельные файлы из pdf; только 3 страница; разрежь документ"),
    ("pdf_pages", "_pages_args", "удали страницу; убери последний лист; выкинь лист; поменяй страницы местами; переставь листы; "
     "порядок страниц; пустая страница, удали"),
    ("pdf_rotate", "_turn", "поверни страницы; переверни лист; страница вверх ногами; лист боком; страницы лежат на боку; поверни pdf"),
    ("pdf_marks", "_marks_args", "номера страниц; пронумеруй страницы; водяной знак на листы; надпись копия на всех страницах; нумерация"),
    ("pdf_password", "_lock", "поставь пароль; защити паролем; запароль; сними пароль; убери пароль; закрой документ паролем"),
    ("pdf_join", {}, "соедини pdf; склей документы; объедини в один pdf; один файл из нескольких pdf; соедини их"),
    ("pdf_stamp", None, "добавь надпись; напиши на странице; подпиши внизу; поставь подпись; поставь печать; впиши фамилию; вставь дату"),
    ("read_aloud", {}, "прочитай вслух; озвучь; зачитай; сделай аудио из текста; аудиокнига"),
    ("doc_convert", "_doc", "в pdf; сохрани в пдф; сделай pdf; в docx; в word; в csv; в excel; переведи документ в пдф; из таблицы pdf"),
    ("edit_document", None, "исправь ошибки; поправь текст; замени слово; поменяй цену; добавь строку; посчитай сумму; посчитай столбец; "
     "добавь колонку; строка итого; удали строку; исправь опечатки; измени дату; впиши в таблицу; поставь запятые; "
     "замени одно на другое"),
    ("pack", {}, "в архив; заархивируй; запакуй; в zip; сложи в зип; один архив; упакуй все"),
    ("unpack", {}, "распакуй; открой архив; достань из архива; что в архиве; что внутри; вытащи файлы; разархивируй"),
    ("cdr_export", {}, "вектор из макета; экспорт в pdf; сохрани макет; выгрузи из корела; макет в пдф; достань вектор"),
    # без файлов
    ("timer", "_timer_args", "выключи компьютер через час; усыпи комп; перезагрузи пк; не давай засыпать; чтобы комп не уснул; "
     "выключи ноут ночью; перезагрузка через"),
    ("metronome", "_metro_args", "метроном; включи метроном; метроном на 100"),
    ("tuner", {}, "настрой гитару; тюнер; проверь строй; настроить укулеле; какая нота звучит"),
    ("disk_usage", {}, "что занимает место; диск забит; нет места; куда делось место; почему диск полный"),
    ("disk_usage", {"find": "dupes"}, "найди дубликаты; одинаковые файлы; повторы файлов"),
    ("make_qr", None, "сделай qr; кьюар код; куар на сайт; qr на ссылку"),
    ("record_screen", "_record_args", "запиши экран; запись экрана; сними что на экране; скринкаст"),
    ("app_settings", "_settings_args", "темная тема; светлая тема; включи темную тему; поменяй тему; папка загрузок"),
    ("switch", "_switch_args", "включи visor; выключи виджеты; включи qwerty; останови кликер; спрячь dock; что сейчас включено"),
    ("dictation", "_dictate_args", "включи диктовку; диктовать голосом; печатать голосом"),
    ("to_phone", {}, "отправь на телефон; перекинь с телефона; прими файлы с телефона; скинь на айфон"),
)
# разговор о файле, а не просьба: похоже на это больше, чем на действие, — отвечает модель
CHAT = ("отличный трек; классная песня; красивое фото; хорошее видео; мне нравится; не нравится; слишком сильно; не то; "
        "нет, другое; другой вариант; еще раз; да; нет; так лучше; плохо получилось; что скажешь про песню; что думаешь; "
        "как тебе; что не так с макетом; что тут изображено; кто на фото; какие цвета подойдут; о чем документ; "
        "сколько страниц; на казахском; на русском; компьютер тормозит; телефон сел; зацепить клиента; "
        "привет; здравствуй; добрый день; спасибо; благодарю; понял; супер; класс; круто; все супер; "
        "верни как было; исправь второй абзац; короче")
LONE = {"timer", "metronome", "tuner", "disk_usage", "make_qr", "record_screen",
        "app_settings", "dictation", "to_phone", "switch"}       # им файлы ни к чему
FILLER = re.compile(r"\b(пожалуйста|плиз|мне|бы|можно|можешь|этот|эту|это|эти|файл\w*|хочу|надо|нужно|нужн\w*|ну|"
                    r"давай|сделай|сделать|пусть|чтобы|немного|чуть|очень|просто|а|и|теперь|еще|уже|там|тут)\b")
TALK = re.compile(r"^\W*(как\b(?! (в кино|кино|робот|по ради|по телеф|из телеф))|почему|зачем|чем\b(?! забит)|что такое|что лучше|"
                  r"что будет|можешь ли|умеешь|можно ли|стоит ли|правда ли|в чем разниц|объясни|расскажи|посоветуй|"
                  r"сколько стоит|когда)\b|\b(что|чем|какой|какая|какие|какое)\b[^.,]{0,20}\bлучше\b|\bлучше\b[^.]*\?|\b(отличается|посоветуешь)\b", re.I)
# одно и то же другими словами: здесь нечего спрашивать кнопками
# просят слова, а не файл: «напиши пост про тёмную тему», «перескажи», «переведи на казахский»
WORDS = re.compile(r"^\W*(?:(?:ну|а|и|теперь|пожалуйста)\W+)*(?:(?:напиши|придумай|сочини|составь|перескажи|предложи|подскажи)\b"
                   r"(?!\W+(?:что (?:сказан|говор|он|она|там)|на (?:странице|листе|pdf|пдф)|внизу|вверху))|"
                   r"переведи на \w+ском?\b|переведи на \w+ский\b)", re.I)
# «громче не надо», «не убирай фон»; «сожми, но качество не меняй» — просьба остаётся просьбой
DONT = re.compile(r"\bне (надо|нужно|стоит|хочу|трогай|убирай|удаляй|меняй|делай|обрезай|сжимай|увеличивай|ускоряй|"
                  r"включай|выключай|запускай)\b", re.I)
PLAIN = re.compile(r"(песн|трек|музык|фото|картин|снимо|видео|видос|ролик|клип|докумен|голос|звук|компью|комп|ноут|"
                   r"телефо|макет|текст|таблиц)")      # само слово «песня» ещё не просьба
SAME = ({"track_card", "analyze_audio"}, {"trim", "trim_card"}, {"sound", "clean_voice"})


def talk(question):
    """Это разговор, вопрос или «не надо», а не просьба что-то сделать с файлом."""
    text = question.lower().replace("ё", "е")
    if DONT.search(text) and all(DONT.search(part) for part in re.split(r"[,.;!]|\bно\b", text) if part.strip()):
        return True
    return bool(TALK.search(text) or WORDS.search(text))


NAMES = {"мп3": "MP3", "мп4": "MP4", "пдф": "PDF", "гиф": "GIF", "пнг": "PNG", "вав": "WAV", "вебп": "WEBP",
         "жпг": "JPG", "джпег": "JPG", "jpeg": "JPG"}
SHEETS = ("перв", "втор", "трет", "четверт", "пят", "шест", "седьм", "восьм", "девят", "десят")


def _format(text):
    from .. import convert
    known = {name for group in convert.FORMATS.values() for name, _ in group}
    for word in re.findall(r"[a-zа-я0-9]+", text):
        name = NAMES.get(word, word.upper())
        if name in known:
            return {"format": name}
    return {}


def _sheet(text):
    """«второй лист», «страницу 5», «листы 2-4» → какие листы."""
    said = re.search(r"\b(" + "|".join(SHEETS) + r")\w*\W+(?:страниц|лист)", text)
    if said:
        return str(SHEETS.index(said[1]) + 1)
    said = re.search(r"(?:страниц\w*|лист\w*|стр\.?)\s*([\d][\d\s,\-–]*)|(\d+)\W*(?:ю|я|й|ую|ая|ий)?\s*(?:страниц|лист)", text)
    return (said[1] or said[2]).strip(" ,") if said else ""


def _back(text):
    return {"background": "white"} if "бел" in text else {}


def _said(text):
    return {"filter": text.strip()}


def _scan_words(text):
    return skills._scan_args(f" {text} ", ("лист.jpg",)) or {}


def _split(text):
    pages = _sheet(text)
    return {"pages": pages} if pages else {}


def _turn(text):
    degrees = re.search(r"\b(90|180|270)\b", text)
    args = {"degrees": int(degrees[1])} if degrees else {"degrees": 180} if re.search(r"вверх ног|кверху", text) else {}
    pages = _sheet(text)
    return {**args, "pages": pages} if pages else args


def _lock(text):
    said = re.search(r"парол\w*\s+[«\"]?([^\s«»\"]+)", text)
    return {"action": "remove" if re.search(r"(сними|убери|сбрось|удали)", text) else "set",
            **({"password": said[1]} if said else {})}


def _doc(text):
    return {"format": next((key for key, pattern in skills.DOC_WORDS if re.search(pattern, text)), "pdf")}


def _clean(text):
    text = " " + text.lower().replace("ё", "е") + " "
    kept = " ".join(re.findall(r"[a-zа-я0-9:]+", FILLER.sub(" ", text)))
    return kept or " ".join(re.findall(r"[a-zа-я0-9:]+", text))


def _marks(text):
    """Куски слов: начало слова весит больше, внутренние тройки ловят опечатки и приставки."""
    found = {}
    for word in _clean(text).split():
        if word.isdigit():
            word = "7"
        much = .3 if PLAIN.match(word) else 1.0
        found["=" + word[:5]] = found.get("=" + word[:5], 0) + 1.6 * much
        padded = f" {word} "
        for n in (3, 4):
            for i in range(len(padded) - n + 1):
                piece = padded[i:i + n]
                found[piece] = found.get(piece, 0) + .5 * much
    return found


@functools.lru_cache(maxsize=1)
def _index():
    rows = [(n, _marks(said)) for n, (_, _, examples) in enumerate(EXAMPLES)
            for said in examples.split(";") if said.strip()]
    rows += [(-1, _marks(said)) for said in CHAT.split(";")]
    seen = {}
    for _, marks in rows:
        for mark in marks:
            seen[mark] = seen.get(mark, 0) + 1
    rare = {mark: math.log(1 + len(rows) / count) for mark, count in seen.items()}
    return [(n, *_weigh(marks, rare)) for n, marks in rows], rare


def _weigh(marks, rare):
    unknown = math.log(1 + 400)
    vector = {mark: value * rare.get(mark, unknown * .45) for mark, value in marks.items()}
    return vector, math.sqrt(sum(v * v for v in vector.values())) or 1.0


def _suits(key, files):
    skill = skills.SKILLS[key]
    if key == "pdf_join":
        return len(files) > 1 and all(p.lower().endswith(".pdf") for p in files)
    if not files:
        return key in LONE
    if key in LONE:
        return key in ("to_phone",)
    return any(skill.fits(p) for p in files)


def _group_suits(n, files):
    """Настройки действия тоже выбирают файлы: «склей» не для одного ролика, GIF не из песни."""
    key, args, _ = EXAMPLES[n]
    if not _suits(key, files):
        return False
    low = [p.lower() for p in files]
    video = any(p.endswith(skills.VIDEO) for p in low)
    if key == "video_edit" and args == {"op": "join"}:
        return len(files) > 1
    if key == "photo_show" and args == {"action": "compare"}:
        return len(files) == 2
    if key == "convert" and isinstance(args, dict):
        if args["format"] in ("MP3", "GIF"):
            return video
        pdf = any(p.endswith(".pdf") for p in low)
        return pdf if args["format"] == "JPG" else not pdf and not video \
            and not any(p.endswith(skills.AUDIO) for p in low)
    return True


# действие без файла по одному сходству слов не запускаем: нужно слово по делу, иначе «выключи свет» выключало компьютер
NEEDS = {"timer": r"комп|ноут|пк\b|спать|засып|сон|сна\b|перезагруз|ребут|таймер|через|\bчас|минут|ноч",
         "disk_usage": r"диск|мест[оа]|памят|дубл|одинаков|повтор|копи|занима|забит|освобод|файл|папк",
         "record_screen": r"^(?!.*(скриншот|снимок экрана))",
         "voice_style": r"^(?!.*(добав|налож|подлож)\w* музык)"}


def allowed(key, question):
    return key not in NEEDS or bool(re.search(NEEDS[key], question.lower().replace("ё", "е")))


def rank(question, files=()):
    """([(похожесть 0…1, номер строки EXAMPLES)], похожесть на разговор): лучшее первым, у действия одна строка."""
    rows, rare = _index()
    vector, size = _weigh(_marks(question), rare)
    best = {}
    for n, other, length in rows:
        small, big = (vector, other) if len(vector) < len(other) else (other, vector)
        value = sum(v * big[mark] for mark, v in small.items() if mark in big) / size / length
        if value > best.get(n, 0):
            best[n] = value
    found, taken = [], set()
    for n, value in sorted(best.items(), key=lambda item: -item[1]):
        if n < 0:
            continue
        key = EXAMPLES[n][0]
        if key not in taken and _group_suits(n, files):
            taken.add(key)
            found.append((value, n))
    return found, best.get(-1, 0.0)


def step(n, question):
    """(действие, настройки) по строке EXAMPLES или None: настройки может назвать только модель."""
    key, args, _ = EXAMPLES[n]
    if args is None:
        return None
    if isinstance(args, str):
        text = " " + question.lower().replace("ё", "е") + " "
        args = (globals().get(args) or getattr(skills, args))(text)
        if args is None and key in ("app_settings", "dictation", "switch"):
            return None
    return key, dict(args or {})


def guess(question, files=()):
    """("do", [шаг]) — ясно; ("ask", [шаг, шаг]) — спросить кнопками; ("", []) — думает модель."""
    if talk(question) or len(question) > 140:
        return "", []
    found, chat = rank(question, files)
    found = [row for row in found if allowed(EXAMPLES[row[1]][0], question)]
    if not found or found[0][0] < NEAR or chat >= found[0][0] - .04:
        return "", []
    (top, first), rest = found[0], found[1:]
    second = next(((value, n) for value, n in rest
                   if not any({EXAMPLES[first][0], EXAMPLES[n][0]} <= pair for pair in SAME)), (0, 0))
    mine = step(first, question)
    if mine is None:
        return "", []
    if top - second[0] >= GAP and top >= SURE - .06 * (top - second[0] >= GAP * 2):
        return "do", [mine]
    other = step(second[1], question) if second[0] >= NEAR else None
    return ("ask", [mine, other]) if other else ("", [])


def kit(question, files=(), before=(), most=MOST):
    """Имена действий для модели на слабом компьютере: самые похожие, следом ходовые для файла.
    before — что она видела в прошлый раз: подходит и сейчас — оставляем, тогда уже прочитанное
    не читается заново."""
    close = [EXAMPLES[n][0] for _, n in rank(question, files)[0]]
    if not files and (talk(question) or not close):
        return list(before)
    if before and set(close[:3]) <= set(before):
        return list(before)
    usual = [key for key in dict.fromkeys(row[0] for row in EXAMPLES) if _suits(key, files)]
    return list(dict.fromkeys(close[:most] + usual))[:most]


def schemas(question, files=(), before=()):
    return [skills.SKILLS[key].schema() for key in kit(question, files, before)]
