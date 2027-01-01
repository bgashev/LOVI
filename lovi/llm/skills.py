"""Что LOVI AI умеет делать инструментами LOVI Studio прямо из чата (без окон, без Qt).

Каждое действие — это run(files, args, say, cancelled, ctx) → готовые файлы.
say(доля, подпись) двигает плашку в разговоре. Исходные файлы не меняются."""
import os
import shutil
import re
import tempfile
import time

from . import switches
from . import actions, officeskills, qrwords, roles
from .. import compress as press
from .. import convert, pdfmaker, songname, toolwork

VIDEO, AUDIO = convert.VIDEO_TYPES, convert.AUDIO_TYPES
PHOTO = tuple(pdfmaker.TYPES)
PDF = (".pdf",)
ARCHIVES = (".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".cbz", ".cbr", ".iso")
ANY = None
URL = re.compile(r"(?:https?://|magnet:\?)[^\s<>\"']+")

# Всё, что есть в программе: по этому модель помогает выбрать инструмент
ABOUT = """КАТАЛОГ LOVI STUDIO (всё, что есть в программе сейчас). Пометка «из чата» — ты вызываешь это сам инструментом, без пометки — человек делает руками в окне программы.
СКАЧАТЬ И ФАЙЛЫ: Загрузчик (из чата download) — видео, звук, фото, субтитры по ссылке, плейлисты, кусок по времени (start, end). Конвертер (convert) — формат картинки, видео, звука, картинки в PDF, листы PDF в картинки JPG/PNG. Компрессор (compress) — уменьшить вес фото, видео, звука, PDF, можно до нужных МБ. Архив (pack, unpack) — ZIP, 7z, RAR и другие. Торрент — загрузки. Drop (to_phone) — файлы между компьютерами и телефоном. Память (disk_usage) — что занимает диск и одинаковые файлы (find=dupes), удаляет человек кнопкой в карточке.
ВИДЕО: Cut (open_tool tool=editor) — полный монтаж: режимы «Стол», «Лента» и «Рилс» с одним проектом, магнитная лента, титры с анимацией, субтитры по словам, монтаж текстом (стёр слово, его нет в видео), «Убрать паузы и «эм»», переходы, цвет, скорость, стоп-кадр, поиск музыки в интернете (раздел «Музыка»: открытый каталог, можно в рекламу, подписи авторов одной кнопкой), музыка под биты, все форматы разом, SRT; проекты сохраняются сами. Из чата video_edit: склеить, повернуть, сделать 9:16 или квадрат, убрать звук; GIF и звук из видео — через convert. Быстрая обрезка (trim) — отрезать начало или конец без монтажа. Запись экрана (record_screen). Плеер (open_tool tool=viewplayer) — смотреть и слушать: слова песни с подсветкой, субтитры по речи, главы и отметки, повтор отрезка, пропуск тишины, таймер остановки. Всё скачанное лежит в «Улове» (значок стрелки в шапке Загрузчика): поиск, папка, на телефон.
ЗВУК И МУЗЫКА: Очистка голоса прямо из чата (clean_voice) — шумодав, вырезать паузы, громкость по стандарту LUFS. Готовая обработка голоса (чистый голос, подкаст, радио, телефон, робот и другие) и тональность ±12 полутонов тоже из чата (voice_style). Аудиоредактор (обрезка из чата — trim; окно open_tool tool=audio), раньше назывался «Обрезать звук». Режим «Лента»: звук лежит кусками, S режет, Delete убирает кусок или выделенное мышью, куски переставляются рукой, тишина, повтор куска, свои файлы, запись голоса с микрофона, громкость и плавные края у каждого куска. Режим «Голос и музыка»: музыка сама тише под голосом и может закончиться вместе с ним. Ещё: ровная громкость, без шума, моно, скорость, MP3, WAV и M4A. Многодорожечной студии в LOVI нет. Обработка звука (sound) — громкость, тишина по краям, плавные края, скорость, моно. Удалить голос (remove_voice) — минусовка и вокал. Анализ звука (analyze_audio) — темп, тональность, аккорды, MIDI; в окне три вида: Партитура (бегунок идёт по нотам), Клавиши, Разбор; там же «Убрать вокал» для точных аккордов, правка нот щелчком, живой темп, метроном следом за песней. Ноты для фортепиано (piano_notes) — PDF и MIDI, «Аккорды» или «Аккомпанемент» в стиле: поп, джаз, классика, рок, босса-нова, лоу-фай; к роялю можно добавить струнные любым составом (скрипки, альты, виолончели, контрабас, квартет, камерный оркестр) — из песни в mp3 выходят ноты в другом жанре. Готовые ноты в чате меняются словами: «теперь в джазе», «добавь квартет», «без струнных», «на тон ниже», «проще», «открой в редакторе». В «Анализе звука» ещё громкость рояля, голоса и струнных по отдельности. Метроном (metronome, metro_song). Тюнер (tuner). Диктовка везде (dictation) — голос в любое поле. Нотный редактор (open_tool tool=notes) — писать ноты мышью, буквами C…B и с MIDI-клавиатуры: паузы, точки, триоли, лиги (тянуть от ноты к ноте), два голоса, оттенки и вилочки, штрихи, трели, аппликатура с автоподбором, педаль, 8va, ключи, репризы и вольты, темпы, аккорды и текст; строки «композитор», «обработка», «слова» над нотами; сдвинуть пьесу по полутонам, повторить такт (R); метроном, повтор куска по кругу и медленный темп при прослушивании; светлый и тёмный лист; «Состав»: голос, хор, флейта, гитара и бас с табами, ударные, струнные; кода, затакт, до 4 голосов, тремоло, глиссандо; микшер, запись с MIDI-клавиатуры, партии отдельно, печать; сканер нот: телефон или фото и PDF бумажных нот превращаются в партитуру; открывает MusicXML и MIDI, пишет MusicXML, PDF, PNG, MIDI, MP3 и WAV; готовые ноты песни попадают туда из «Анализа звука» кнопкой «В редактор» и из чата кнопкой «Править».
ФОТО И ДИЗАЙН: Photo — один инструмент с тремя режимами. В редакторе есть отмена шагов (Ctrl+Z), «Авто», пипетка белого, кривая с гистограммой и свои фильтры (Фильтры → Мои); фото одно на все режимы: снятый фон и правки переезжают сами. Редактор: кадр, цвет, зерно, фильтры (из чата photo_filter, photo_adjust); во вкладке «Убрать» нейросеть стирает обведённый мелкий предмет (до 6% кадра: крупное, например человека вблизи, она не дорисует и откажется) и дорисовывает фон (из чата erase_object и fill_photo). Увеличить (upscale, ×2, ×4, ×8): Фото, Сильно сжатое, Логотип и «Дорисовать» (redraw, HYPIR: самая резкая, но детали придумывает, только для себя, не для заказов). Убрать фон (remove_background). Из чата ещё photo_show: слайд-шоу, сравнить два фото. При просмотре фото правая кнопка → «Установить как»: обои рабочего стола или экран блокировки. Растр в вектор (vectorize) — SVG и PDF. QR-код (make_qr). CDR (из чата cdr_export: вектор в PDF) — смотреть макеты CorelDRAW: вектор через сам CorelDRAW на Windows, иначе только эскиз.
PDF и документы: PDF (open_tool tool=viewpdf) — внутри программы: читать и искать, листы (повернуть, удалить, переставить перетаскиванием, соединить, разделить, вынести), пометки (маркер, перо, текст, заметки, скрыть), подпись от руки, дата и галочка, пароль, сжатие, водяной знак, номера, распознать скан, пересказ и вопросы к документу. Word и Excel — форматы, с которыми ты работаешь прямо в чате, отдельного редактора в программе нет: прочитать DOCX, XLSX, CSV и PPTX, пересказать, ответить по содержимому, создать DOCX или XLSX (с формулами) с нуля, поправить готовый файл (edit_document: слова в DOCX, ячейки, формулы, строки и столбцы в XLSX). Готовый файл человек открывает своей программой. Таблицы XLSX и CSV между собой и в PDF — doc_convert. Текст .md или .txt в DOCX или PDF — doc_convert; речь в документ — transcribe. PDF из чата: read_aloud (прочитать вслух в MP3), pdf_stamp (надпись или картинка-подпись), pdf_marks (водяной знак, номера страниц), pdf_join, pdf_split, pdf_pages (удалить, переставить), pdf_rotate.
ТЕЛЕФОН: TouchPad (телефон как мышь) и Камера (телефон как вебка и микрофон).
ЕЩЁ ИЗ ЧАТА: Прочитать текст или QR на картинке — человек прикладывает её к сообщению. Править документ или таблицу (edit_document) — .docx, .xlsx, .txt, .md. Собрать документ (make_document) — из текста в DOCX или PDF. Поставить пароль на PDF (pdf_password). Распознать скан или фото страницы (pdf_ocr). Сканер (из чата scan_document; окно open_tool tool=scanner) — фото бумаги в чистый ровный PDF: телефон сам снимает листы по Wi-Fi или берёт готовые фото; девять видов (как есть, документ, яркий, тёплый, серый, ч/б детали, ч/б чёткий, ч/б плотный, карандаш), звёздочка делает вид обычным, детали возвращает маленькая нейросеть, белизна, контраст, резкость, рамка руками, текст внутри PDF ищется. Управлять плашкой в разговоре — пауза, громкость, следующий трек (card_control).
Открытые инструменты: значки в шапке сразу за названием программы. Щелчок по значку переходит в инструмент, стрелка раскрывает список: что открыто и что делается в фоне, где не сохранено, черновики «Не закончено», память программы, «Закрыть лишние»; закрыть можно крестиком в списке, средней или правой кнопкой по значку.
Закреплённые инструменты: полка над полем поиска на экране «Инструменты», до восьми. Закрепить: навести на карточку и нажать булавку, перетащить карточку на полку или правой кнопкой «Закрепить». Открепить: крестик на значке, вытащить его с полки или правой кнопкой.
ОКНА: плеер, архив, торрент, CDR и фото, открытые из программы, живут внутри неё, кнопка в углу выносит их в отдельное окно; файл, открытый из системы, сразу открывается отдельным окном.
ПРОЧЕЕ: QWERTY (open_tool tool=qwerty) — сама чинит слова, набранные не на том языке. Clicker (open_tool tool=clicker) — нажимает и печатает вместо человека: действия записываются с экрана или собираются шагами, кнопку ищет по картинке, поэтому сдвинутое окно не мешает; повторы, ожидание и пропуск, если кнопки нет. Visor (open_tool tool=visor) — мышь рукой перед веб-камерой: указательный ведёт курсор, щипок с большим — клик и перетаскивание, большой со средним — правый клик, два пальца — прокрутка, отведённый большой — точный режим; ладонь на секунду будит, кулак усыпляет, Esc или два кулака выключают; кадры не сохраняются. При первом запуске Visor проводит обучение по всем жестам, повторить — кнопка «Обучение» на вкладке «Камера»; на Windows есть «Магнит» (слегка подтягивает курсор к кнопкам, выключается в настройках Visor), и режим «Пульт» для YouTube и музыки: ладонь — пауза, палец вверх или вниз — лайк и дизлайк (только Windows), взмахи — перемотка и следующее видео, щипок с поворотом — громкость. Свои жесты (вкладка «Жесты», плитка «Свой жест»): показать позу, замереть на пару секунд и назначить ей действие (пауза, треки, без звука, рабочий стол, окна, Enter, Пробел, Esc, блокировка или сценарий HotKey), до шести штук. Вкладка «Лицо»: «Запомнить меня» (тогда чужие руки не управляют), «глазки» в чёлке, и по желанию замок, когда ушёл на 30 секунд, размытие экрана, когда за плечом кто-то есть (кивок открывает), пауза, когда отвернулся (только Windows), курсор на второй монитор за поворотом головы. Locker (open_tool tool=locker) — замок на папки, файлы и программы: папку или файл перетаскивают в окно, он шифруется в «имя.lovilock» и без PIN-кода, лица или кода восстановления не открывается, даже если закрыть LOVI, переименовать или унести на другой компьютер; «Открыть» возвращает файлы на время, потом LOVI сама запирает их снова (ещё при закрытии LOVI и блокировке экрана). Вкладка «Программы» (только Windows): после одного разрешения администратора ставится служба, и запертая программа не запускается без PIN. Забытый PIN меняется кодом восстановления; без PIN и кода файлы не вернуть. Widget (open_tool tool=widget) — виджеты на рабочем столе в пяти размерах: стиль (приборы, предметы, картины), подложка (стекло, сплошное, карточка) и тема (как в LOVI, как в системе, светлые, тёмные), первая карточка «Свой»: описываешь идею, выбираешь ChatGPT или Claude, задание уже скопировано и чат открывается, скопированный ответ LOVI подхватывает сама. Рядом вкладка «Персонажи»: тринадцать героев (Комок, Кот, Призрак, Сердечко, Кубик, Гриб, Кактус, Птенец, Глазик, Туча, Медведь, Викинг, Болт) и «Свой»: описываешь идею или жмёшь «Придумать за меня», выбираешь чат, копируешь ответ и смотришь, как персонаж появляется; у него свой парашют и пять личных занятий, изменить или удалить можно с карточки; шесть стилей рисовки (Плоский, Комикс, Пиксель, Вязаный, Бумага, Карандаш; сначала Пиксель), три размера и активность; герой гуляет по столу, значкам и виджетам, правый клик по нему открывает меню. Dock (open_tool tool=dock, только Windows) — ряд значков у нижнего или бокового края экрана: программы, игры, файлы, папки, сайты и инструменты LOVI. Закрепить: перетащить ярлык или файл прямо на док либо выбрать в «Составе»; убрать: вытащить значок. Четыре стиля, лупа, анимации запуска, живые миниатюры окон, счётчики сообщений, музыка, загрузки веером, часы, корзина, автоскрытие, Alt+цифра, вместо панели задач Windows (она возвращается сама). Действия с файлами (сжать, убрать фон, на телефон) по желанию, сначала выключены. HotKey (из чата hotkey, раздел «Прочее») — горячие клавиши и сценарии: одно нажатие запускает цепочку действий Windows и LOVI. Каждый сценарий хранится только на этом компьютере или в облаке, выбирается в его настройках. Умеет работать с выделенным текстом в любой программе (жирный, зачеркнуть, ударение, раскладка, регистр, перевод, сумма прописью, списки), окна по местам, звук и микрофон, тему, уведомления, файлы и папки, сайты и программы, сон. Запуск: клавишами, по времени, когда файл появился в папке, когда открылась программа, фразой в чате. Там же вкладка «Раскладка», «Чинить раскладку»: ghbdtn само становится «привет» на пробеле, а перед Enter ещё до отправки; знаки переводит вместе со словом, чинит забытый Caps Lock («пРИВЕТ») и казахские слова, если в Windows есть казахская раскладка; включает человек; рядом поле пробы, счёт исправленного и белый список слов, которые не трогать (Backspace сразу после исправления возвращает слово и кладёт его туда). Раздел «Сокращения»: пишешь «=адрес», на месте появляется полный адрес, реквизиты или ответ клиенту, в любой программе. «Откат» (Ctrl+Alt+Z или кнопка «Вернуть») возвращает, что сделал последний сценарий: файлы, имена, окна, громкость. «На всех компьютерах»: сценарии и сокращения общие для своих компьютеров через LOVI ID, Windows и Mac вместе; чего нет на Mac, пропускается. Timer (из чата timer) — выключить, усыпить или перезагрузить компьютер через N минут, ко времени, после задачи или «Не спать» (держит компьютер бодрым); за минуту до отбоя предупреждает, отменить можно в окне Timer.
ТУМБЛЕРЫ (switch): включить и выключить QWERTY, Visor, Clicker, Dock, виджеты; запереть открытое в Locker (отпереть только PIN в окне); сказать, что сейчас включено.\nПЛАШКИ В ЧАТЕ (управление прямо в разговоре): плеер (play_music), Торрент целиком — добавить по magnet или .torrent с выбором файлов, файлы, скорость, убрать, создать .torrent (torrent_status), пульт записи экрана (record_screen), телефон как камера или тачпад (open_tool), обрезка несколькими кусками (trim_card, когда время не названо), проявка фото (photo_adjust), паспорт трека (track_card), настройки программы (app_settings), диктовка (dictation), карточка любого инструмента с кнопкой «Открыть» (open_tool).
LOVI AI — этот чат: одна локальная модель, считает на этом компьютере. Картинки по описанию программа не рисует: так и скажи. Настройки программы — app_settings. Генерации видео, музыки, голоса и 3D в программе нет.

ЦЕПОЧКИ. Задача из нескольких действий: вызывай инструменты по порядку, результат шага идёт на вход следующему. Звук из сжатого видео снимай с оригинала. Нельзя вызвать из чата: дорожки и титры Видеоредактора, правку кадра в Photo: скажи, что это руками. Если нужного файла или настройки нет, спроси одним вопросом.

ПРАВИЛА:
1. Спрашивают, чем что-то сделать: назови инструмент и в двух-трёх шагах объясни, как.
2. Не выдумывай функций и не говори, что сделал, если инструмент не вызывал.
3. Не хватает файла или настройки — спроси."""

BRIEF = """ИНСТРУМЕНТЫ LOVI STUDIO: Загрузчик (видео, звук, фото по ссылке), Конвертер, Компрессор, Архив, Торрент, Drop (передать файл на другое устройство); Быстрая обрезка, Запись экрана, Плеер; Аудиоредактор (обрезать, склеить, записать голос, подложить музыку), Удалить голос, Анализ звука (аккорды, темп, ноты в PDF), Расшифровка, Диктовка, Метроном, Тюнер; Photo (правка, увеличение, убрать фон или предмет), Растр в вектор, QR-код, CDR; PDF; Сканер (бумага телефоном или из фото в чистый PDF); TouchPad, Камера из телефона; Память (что занимает диск), Timer (выключить компьютер), HotKey (горячие клавиши и сценарии), Clicker (нажимает за тебя), Widget (виджеты на рабочем столе).
Картинки, видео и музыку по описанию программа не создаёт. Спрашивают, чем сделать: назови инструмент и объясни в двух-трёх шагах."""

# вопрос про саму программу или про то, чем и как что-то сделать: тут нужен каталог
ASKS_LOVI = re.compile(r"lovi|лови\b|программ|инструмент|функци|умеешь|можешь|\bчем\b|\bкак\b|\bгде\b|настро|"
                       r"видео|звук|аудио|фото|картин|pdf|файл|нот[ыау]\b|музык|песн", re.I)

IN_CHAT = ("Прямо из чата ты можешь вызывать инструменты. Когда человек просит что-то сделать "
           "с файлом или ссылкой, вызови подходящий инструмент, а не объясняй, как это сделать. "
           "Вызываешь инструмент — ничего при этом не пиши: результат человек увидит в карточке.")


class Skill:
    def __init__(self, key, title, accepts, run, say, params=None, many=False, need_files=True):
        self.key, self.title, self.accepts, self.run = key, title, accepts, run
        self.say, self.many, self.need_files = say, many, need_files
        self.params = params or {}

    def fits(self, path):
        return self.accepts is ANY or os.path.splitext(path)[1].lower() in self.accepts

    def schema(self):
        return {"type": "function", "function": {
            "name": self.key, "description": self.say,
            "parameters": {"type": "object", "properties": self.params}}}


def _text(about, *choices):
    return {"type": "string", "description": about, **({"enum": list(choices)} if choices else {})}


def _number(about):
    return {"type": "number", "description": about}


def _each(files, say, one):
    """По очереди над каждым файлом с общей полосой."""
    made = []
    for n, path in enumerate(files):
        def part(share, caption="", n=n):
            say((n + max(0.0, min(1.0, share))) / len(files), caption)
        result = one(path, part)
        made += result if isinstance(result, list) else [result]
    return made


class _Stop:
    """Архиватору нужен объект с is_set()."""

    def __init__(self, cancelled):
        self.is_set = cancelled


# --- действия -------------------------------------------------------------
def remove_voice(files, args, say, cancelled, ctx):
    from .. import voice
    keep = args.get("keep", "minus")
    kind = "wav" if args.get("format") == "wav" else "mp3"

    def one(path, part):
        music, vocal = voice.split(path, ctx["folder"], kind, part, cancelled,
                                   studio=not args.get("fast"))     # по умолчанию лучшая сеть
        for extra, wanted in ((music, ("minus", "both")), (vocal, ("voice", "both"))):
            if keep not in wanted and os.path.exists(extra):
                os.remove(extra)  # только что созданный, не нужный файл
        made = [p for p in (music, vocal) if os.path.exists(p)]
        ctx["tracks"] = list(made)   # их потом можно послушать прямо в чате
        return made

    return _each(files, say, one)


def remove_background(files, args, say, cancelled, ctx):
    problem = toolwork.unsupported()
    if problem:
        raise toolwork.Failed(problem)
    if not toolwork.model_ready():
        toolwork.fetch_model(lambda s: say(s, "Качаю нейросеть фона"), cancelled)
    back = args.get("background", "clear")
    back = back if back in ("clear", "white", "black") else "clear"
    def edge(value):
        try:
            return max(-4, min(4, int(float(value or 0))))
        except (TypeError, ValueError):
            return 0

    def one(path, part):
        part(.1, "Ищу фон")
        target = toolwork.cutout(path, ctx["folder"], back, cancelled=cancelled,
                                 edge=edge(args.get("edge")), clean=bool(args.get("clean")))
        ctx.setdefault("pairs", []).append((path, target))
        return target

    return _each(files, say, one)


def upscale(files, args, say, cancelled, ctx):
    from PIL import Image, ImageOps

    from ..neural import upscaler
    from ..upscale import save
    factor = int(float(args.get("factor") or 2))
    factor = min(upscaler.FACTORS, key=lambda f: abs(f - factor))
    key = args.get("model")
    if key not in upscaler.MODELS:
        # «Дорисовать» придумывает детали и только для себя: сама собой не включается
        key = next((k for k in upscaler.MODELS if k != "redraw" and upscaler.ready(k)), upscaler.DEFAULT)

    def one(path, part):
        upscaler.prepare(key, part, cancelled)
        with Image.open(path) as opened:
            image = ImageOps.exif_transpose(opened)
            image.load()
        made = upscaler.upscale(image, key, factor, lambda s: part(s, "Увеличиваю"), cancelled)
        ext = "jpg" if path.lower().endswith((".jpg", ".jpeg")) else "png"
        target = convert.free_path(ctx["folder"], f"{toolwork._stem(path)} — ×{factor}", ext)
        save(made, target)
        ctx.setdefault("pairs", []).append((path, target))
        return target

    return _each(files, say, one)


def convert_files(files, args, say, cancelled, ctx):
    fmt = str(args.get("format", "")).upper().lstrip(".")
    fmt = {"JPEG": "JPG", "TIF": "TIFF"}.get(fmt, fmt)

    def check(path):
        if path.lower().endswith(".pdf"):
            if fmt not in ("JPG", "PNG"):
                raise toolwork.Failed("PDF переделаю в картинки: JPG или PNG")
            return "pdf"
        kind = convert.kind_of(path)
        allowed = [name for name, _ in convert.FORMATS.get(kind, ())]
        if fmt not in allowed:
            raise toolwork.Failed(f"в {fmt or '?'} не переделаю. Можно: {', '.join(allowed) or '—'}")
        return kind

    def finish(outcome):
        if outcome.error:
            raise toolwork.Failed(outcome.error)
        return list(outcome.outputs)

    def options(kind):
        """Настройки, названные словами или выбранные в плашке."""
        if fmt == "PDF":
            found = {name: args.get(name) for name in ("page", "margin")}
        elif kind == "aud" or fmt in ("MP3", "WAV", "FLAC", "M4A", "OGG", "OPUS"):
            found = {"bitrate": str(args.get("bitrate") or "")}
        else:
            found = {name: str(args.get(name) or "") for name in ("quality", "size")}
            if found["quality"] not in ("max", "great", "light"):
                found.pop("quality")
        return {name: value for name, value in found.items() if value}

    kinds = [check(path) for path in files]
    if "pdf" in kinds:
        if set(kinds) != {"pdf"}:
            raise toolwork.Failed("PDF переделываю отдельно от других файлов")
        return _each(files, say, lambda path, part: actions.pdf_pictures(
            path, fmt, ctx["folder"], part, cancelled))
    if fmt == "PDF":  # все картинки в один документ
        job = convert.Job(list(files), kinds[0], fmt, ctx["folder"], toolwork._stem(files[0]),
                          options(kinds[0]))
        return finish(convert.convert(job, lambda v: say(v, "Собираю PDF"), cancelled))
    return _each(files, say, lambda path, part: finish(convert.convert(
        convert.Job([path], convert.kind_of(path), fmt, ctx["folder"], toolwork._stem(path),
                    options(convert.kind_of(path))),
        lambda v: part(v, f"Конвертирую в {fmt}"), cancelled)))


def compress(files, args, say, cancelled, ctx):
    level = {"light": .75, "medium": .5, "strong": .2}.get(args.get("strength"), .5)
    target = float(args.get("target_mb") or 0) * 1048576

    def one(path, part):
        part(0.0, "Читаю файл")
        source = press.load(path, cancelled)
        if target and source.size <= target:
            ctx.setdefault("notes", []).append(
                f"{os.path.basename(path)}: уже легче {target / 1048576:g} МБ, не сжимал.")
            return path
        k = press.level_for([source], target) if target else level
        result = press.compress(source, k, ctx["folder"], limit=int(target) or None,
                                progress=lambda v: part(v, "Сжимаю"), cancelled=cancelled)
        if result.error or not result.path:
            raise toolwork.Failed(result.error or "меньше сделать не получилось")
        return result.path

    return _each(files, say, one)


def trim(files, args, say, cancelled, ctx):
    def one(path, part):
        length = toolwork.media_info(path)["duration"]
        start = max(0.0, float(args.get("start") or 0))
        end = float(args.get("end") or 0) or length
        end = min(end, length)
        if end - start < .5:
            raise toolwork.Failed("не понял, какой кусок оставить")
        return toolwork.trim(path, start, end, ctx["folder"], progress=lambda v: part(v, "Режу"),
                             cancelled=cancelled)

    return _each(files, say, one)


def process_audio(files, args, say, cancelled, ctx):
    """Всё, что умеет обработка звука из чата: громкость, тишина, плавные края, скорость, моно."""
    def one(path, part):
        part(0.0, "Читаю звук")
        info = toolwork.media_info(path)
        length = info["duration"]
        a, b = 0.0, length
        if args.get("silence"):
            peaks = toolwork.waveform(path, length, 600, cancelled, absolute=True)
            a, b = toolwork.quiet_edges(peaks, length, a, b)
        number = lambda name, usual, low, high: max(low, min(high, float(args.get(name) or usual)))
        edit = {"a": a, "b": b, "cut": False, "norm": bool(args.get("normalize")),
                "mono": bool(args.get("mono")), "fi": number("fade_in", 0, 0, 10),
                "fo": number("fade_out", 0, 0, 10), "vol": number("volume", 1, .1, 4),
                "speed": number("speed", 1, .5, 2)}
        own = os.path.splitext(path)[1].lower().lstrip(".")
        form = str(args.get("format") or own).lower()
        if form not in ("mp3", "wav", "m4a", "flac", "ogg", "opus"):
            form = "mp3"
        return toolwork.export_edit(path, edit, form, ctx["folder"],
                                    lambda v: part(v, "Обрабатываю звук"), cancelled)

    return _each(files, say, one)


def clean_voice(files, args, say, cancelled, ctx):
    """Очистка записи голоса: шумодав, вырезание пауз, громкость по стандарту (LUFS)."""
    from .. import voicelab as core
    noise, pauses = args.get("noise", True), args.get("pauses", False)
    target = args.get("loudness")

    def one(path, part):
        part(.05, "Читаю запись")
        audio = core.read(path)
        if noise:
            part(.2, "Убираю шум")
            audio = core.denoise(audio, {"light": .3, "strong": .9}.get(str(args.get("strength")), .6))
        if cancelled():
            raise toolwork.Failed("остановлено")
        if pauses:
            part(.5, "Убираю паузы")
            spans = core.speech_spans(audio, pause=max(.1, float(args.get("pause") or .4)))
            if spans:
                audio = core.cut_pauses(audio, spans)
        if target:
            part(.7, "Выравниваю громкость")
            audio, _ = core.to_loudness(audio, max(-30.0, min(-6.0, float(target))))
        own = os.path.splitext(path)[1].lower().lstrip(".")
        form = str(args.get("format") or ("wav" if own in ("wav", "flac") else "mp3")).lower()
        form = form if form in core.FORMATS else "mp3"
        out = convert.free_path(ctx["folder"], f"{toolwork._stem(path)} — чистый", form)
        part(.85, "Сохраняю")
        core.write(audio, out)
        return out

    return _each(files, say, one)


def _semitones(args):
    return max(-12.0, min(12.0, float(args.get("semitones") or 0)))


def voice_style(files, args, say, cancelled, ctx):
    """Готовые обработки голоса и сдвиг тональности без смены скорости."""
    from .. import voicelab as core
    style, steps = args.get("style"), _semitones(args)
    effects = [{"kind": kind, "params": {**core.default_params(kind), **params}, "on": True}
               for kind, params in (core.PRESETS[style][1] if style in core.PRESETS else ())]
    if steps:
        effects.insert(0, {"kind": "pitch", "params": {"semitones": steps}, "on": True})
    if not effects:
        raise toolwork.Failed("какую обработку сделать?")
    name = core.PRESETS[style][0].lower() if style in core.PRESETS else f"тон {steps:+g}"

    def one(path, part):
        part(.05, "Читаю звук")
        audio = core.read(path)
        if cancelled():
            raise toolwork.Cancelled()
        part(.3, "Обрабатываю")
        audio = core.run_filter(audio, core.chain(effects))
        if cancelled():
            raise toolwork.Cancelled()
        own = os.path.splitext(path)[1].lower().lstrip(".")
        form = str(args.get("format") or (own if own in ("wav", "flac") else "mp3")).lower()
        out = convert.free_path(ctx["folder"], f"{toolwork._stem(path)} — {name}", form if form in core.FORMATS else "mp3")
        part(.85, "Сохраняю")
        core.write(audio, out)
        return out

    return _each(files, say, one)


def pdf_pages(files, args, say, cancelled, ctx):
    """Убрать листы или переставить их."""
    def one(path, part):
        total = toolwork.page_count(path)

        def numbers(text):
            return [n for group in toolwork.parse_ranges(str(text), total) for n in group]

        edge = args.get("drop")
        delete = {0} if edge == "first" else {total - 1} if edge == "last" else \
            set(numbers(args["delete"])) if args.get("delete") else set()
        if args.get("order"):
            order = numbers(args["order"])
            order += [n for n in range(total) if n not in order]
        else:
            order = list(range(total))[::-1 if args.get("reverse") else 1]
        pages = [(path, n, 0) for n in order if n not in delete]
        if not pages:
            raise toolwork.Failed("так не останется ни одной страницы")
        if pages == [(path, n, 0) for n in range(total)]:
            raise toolwork.Failed("не понял, что поменять в страницах")
        return toolwork.build_pdf(pages, ctx["folder"], toolwork._stem(path) + " — страницы",
                                  lambda v: part(v, "Переставляю"), cancelled)

    return _each(files, say, one)


def to_phone(files, args, say, cancelled, ctx):
    raise toolwork.Failed("мост открывается плашкой в чате")  # page.py перехватывает раньше


def vectorize_picture(files, args, say, cancelled, ctx):
    from PIL import Image

    from .. import vectorize
    from ..vectorpage import build
    form = args.get("format", "svg")
    preset = args.get("style") if args.get("style") in vectorize.PRESETS \
        else next(iter(vectorize.PRESETS))

    def one(path, part):
        with Image.open(path) as opened:
            picture = opened.convert("RGBA")
        svg = build(picture, (preset, 0, 0, 2, "keep", False), {}, path, part, cancelled)[0]
        made = []
        stem = toolwork._stem(path) + " — вектор"
        if form in ("svg", "both"):
            target = convert.free_path(ctx["folder"], stem, "svg")
            with open(target, "w", encoding="utf-8") as file:
                file.write(svg)
            made.append(target)
        if form in ("pdf", "both"):
            target = convert.free_path(ctx["folder"], stem, "pdf")
            vectorize.write_pdf(svg, target)
            made.append(target)
        shown = next((m for m in made if m.endswith(".svg")), "")
        if shown:
            ctx.setdefault("pairs", []).append((path, shown))
        return made

    return _each(files, say, one)


def scan_document(files, args, say, cancelled, ctx):
    """Фото документов → ровные чистые листы одним PDF."""
    from .. import heavy
    from ..scan import flat, ink
    from ..omr.session import sheets
    usual = ink.look_of(((ctx.get("settings") or {}).get("scanner") or {}).get("look"))     # вид со звёздочкой в «Сканере»
    view = {"gray": "grey"}.get(str(args.get("view") or ""), str(args.get("view") or ""))
    look, pages = (usual.turned(view) if view in ink.START else usual).pack(), []
    with tempfile.TemporaryDirectory(prefix="lovi-scan-") as home:
        for n, path in enumerate(files):
            for image in sheets(path):
                if cancelled():
                    raise toolwork.Cancelled()
                say(.5 * n / len(files), f"Расправляю лист {len(pages) + 1}")
                target = os.path.join(home, f"{len(pages)}.jpg")
                flat.sheet(image)[0].save(target, "JPEG", quality=95, subsampling=0)
                pages.append({"flat": target, "look": look})
        made = heavy.book({"pages": pages, "folder": ctx["folder"], "name": str(args.get("name") or ""), "kind": "pdf",
                           "quality": "normal", "size": "a4", "text": args.get("text") is not False,
                           "settings": ctx.get("settings") or {}},
                          lambda share, line="": say(.5 + .5 * share, line), cancelled)
    ctx.setdefault("notes", []).extend(made["notes"])
    return made["files"]


def pdf_join(files, args, say, cancelled, ctx):
    if len(files) < 2:
        raise toolwork.Failed("для склейки нужно хотя бы два PDF")
    pages = [(path, n, 0) for path in files for n in range(toolwork.page_count(path))]
    return [toolwork.build_pdf(pages, ctx["folder"], toolwork._stem(files[0]) + " — вместе",
                               lambda v: say(v, "Склеиваю"), cancelled)]


def pdf_split(files, args, say, cancelled, ctx):
    path = files[0]
    total = toolwork.page_count(path)
    wanted = str(args.get("pages") or "").strip()
    if args.get("mode") == "half" and total > 1:
        middle = (total + 1) // 2
        groups = [list(range(middle)), list(range(middle, total))]
    elif args.get("mode") == "first" and total > 1:
        groups = [[0], list(range(1, total))]
    else:
        groups = toolwork.parse_ranges(wanted, total) if wanted else [[n] for n in range(total)]
    return toolwork.split_pdf(path, groups, ctx["folder"], lambda v: say(v, "Разделяю"), cancelled)


def pdf_rotate(files, args, say, cancelled, ctx):
    quarters = round(float(args.get("degrees") or 90) / 90) % 4

    def one(path, part):
        total = toolwork.page_count(path)
        wanted = str(args.get("pages") or "").strip()
        chosen = {n for g in toolwork.parse_ranges(wanted, total) for n in g} if wanted \
            else set(range(total))
        pages = [(path, n, quarters if n in chosen else 0) for n in range(total)]
        return toolwork.build_pdf(pages, ctx["folder"], toolwork._stem(path) + " — повёрнут",
                                  lambda v: part(v, "Поворачиваю"), cancelled)

    return _each(files, say, one)


def analyze_audio(files, args, say, cancelled, ctx):
    from ..analysis import model
    from . import notesjob

    def one(path, part):
        _, result = notesjob.analysed(path, _heard(ctx), part, cancelled)
        stem, name = songname.tidy(toolwork._stem(path)), songname.short(path)
        ctx["notes"].append(f"{name}: темп {result['bpm']['val']} BPM, тональность "
                            + ", ".join(dict.fromkeys(model.key_title(p["val"])
                                                      for p in result["parts"])))
        made = []
        for label, ext, data in (("разбор", "txt", model.report(result, name)),
                                 ("аккорды", "txt", model.sheet(result, name)),
                                 ("маркеры", "mid", model.midi(result))):
            target = convert.free_path(ctx["folder"], f"{stem} — {label}", ext)
            with open(target, "wb") as file:
                file.write(data if isinstance(data, bytes) else data.encode("utf-8"))
            made.append(target)
        return made

    return _each(files, say, one)


def _heard(ctx):
    """Папка сохранённых разборов: общая с «Анализом звука» и карточкой нот."""
    return ctx.get("analysis_home") or os.path.join(tempfile.gettempdir(), "lovi-analysis")


def piano_notes(files, args, say, cancelled, ctx):
    from .. import store
    from ..analysis import scoreview
    from ..analysis.score import engrave, musicxml
    from . import notesjob
    level = int(float(args.get("level") or 6))
    net = args.get("net") if args.get("net") in ("fast", "song", "piano") else "fast"
    pick = {"task": "notes", "level": notesjob.arrange.level_of(level), "net": net,
            "full": True, "shift": 0, "piano": None, "style": notesjob.styles.style_of(args.get("style")),
            "band": notesjob.band_asked(str(args.get("strings") or "")) or notesjob.strings.band_of(args.get("strings"))}

    def one(path, part):
        data = notesjob.work(path, _heard(ctx), pick, lambda v, line="": part(v * .95, line),
                             cancelled)
        score = data["score"]
        part(.96, "Раскладываю ноты по листам")
        title, artist = scoreview.split_name(path)
        options = engrave.Options(title=title, subtitle=" · ".join(
            x for x in (artist, notesjob.kind(pick)) if x))
        stem = songname.tidy(toolwork._stem(path))
        sheet = str(convert.free_path(ctx["folder"], f"{stem} — ноты", "pdf"))
        engrave.pdf(sheet, [(engrave.layout(musicxml.write(score), options), options)])
        keys = str(convert.free_path(ctx["folder"], f"{stem} — ноты", "mid"))
        with open(keys, "wb") as file:
            file.write(notesjob.midi(score))
        return [sheet, keys]

    return _each(files, say, one)


def make_qr(files, args, say, cancelled, ctx):
    import segno
    items = [str(item).strip() for item in args.get("items") or [] if str(item).strip()]
    if not items:
        items = [str(args.get("text") or "").strip()]
    if not items[0]:
        raise toolwork.Failed("не вижу, что положить в QR-код")
    style = args.get("style")
    look = {key: args[key] for key in qrwords.OPTION if args.get(key)}
    if look.get("logo") is True and ctx.get("images"):
        look["logo"] = ctx["images"][0]   # приложенная картинка встаёт в центр
    if look.get("logo") is True:
        raise toolwork.Failed("для логотипа приложи картинку к просьбе")
    made = []
    for number, text in enumerate(items):
        if cancelled():
            raise toolwork.Cancelled()
        say(number / len(items), "Рисую QR-код")
        name = "QR-код" if len(items) == 1 else f"QR-код {number + 1}"
        if text.startswith("WIFI:"):
            name = "QR-код Wi-Fi"
        elif text.startswith("BEGIN:VCARD"):
            name = "QR-код визитка"
        if look or style in ("brand", "creative"):  # строгий без настроек идёт обычным путём, с SVG
            from . import qrstyle
            target = convert.free_path(ctx["folder"], name, "png")
            try:
                picture = qrstyle.render(text, style or "strict", look=look)
            except ValueError as problem:
                raise toolwork.Failed(str(problem))
            if not picture.save(str(target)):
                raise toolwork.Failed("не смог сохранить картинку")
            made.append(str(target))
            for ext in ("svg", "pdf"):
                extra = str(convert.free_path(ctx["folder"], name, ext))
                qrstyle.render(text, style or "strict", look=look, out=extra)
                made.append(extra)
            continue
        code = segno.make(text, error="m", micro=False)
        for ext, extra in (("png", {"scale": 20}), ("svg", {"scale": 10}), ("pdf", {"scale": 10})):
            target = convert.free_path(ctx["folder"], name, ext)
            code.save(target, border=4, **extra)
            made.append(target)
    if len(items) == 1:   # один код — показываем его карточкой
        from . import qrstyle
        ink = str(args.get("color") or "")
        good = not ink or qrstyle.readable(ink).name().lower() == ink.lower()
        ctx["qr"] = {**{os.path.splitext(p)[1][1:]: str(p) for p in made}, "good": good}
    return made


def picked(pick, videos):
    """«all», «first:5», «last:3» или «1-3,7» → ролики."""
    pick = str(pick or "all")
    if pick == "all":
        return videos
    kind, _, count = pick.partition(":")
    if count:
        return videos[:int(count)] if kind == "first" else videos[-int(count):]
    wanted = set()
    for part in pick.split(","):
        low, _, high = part.strip().partition("-")
        if low.isdigit():
            wanted.update(range(int(low), int(high if high.isdigit() else low) + 1))
    return [video for video in videos if video["n"] in wanted]


def transcribe(files, args, say, cancelled, ctx):
    """Речь из записи в документ: DOCX, TXT или PDF."""
    from ..analysis import words
    from . import docs
    store = ctx["store"]
    language = str(args.get("language") or "auto")
    language = language if language in ("ru", "en", "kk") else "auto"
    fmt = str(args.get("format") or "docx").lower().lstrip(".")
    fmt = fmt if fmt in ("docx", "txt", "pdf", "md") else "docx"
    made = []
    for path in files:
        for key in words.missing(store, language):
            store.download(key, lambda share, line: say(share, f"Скачиваю модель речи · {line}"),
                           cancelled)
        result = words.transcribe(path, store, language, say, cancelled)
        name = os.path.splitext(os.path.basename(path))[0]
        text = f"# {name}\n\n{words.plain(result)}"
        if fmt == "md":   # черновик для следующего шага — make_document
            out = convert.free_path(ctx["folder"], toolwork._stem(path), "md")
            with open(out, "w", encoding="utf-8") as file:
                file.write(text + "\n")
            made.append(out)
        else:
            made.append(docs.write(text, fmt, str(ctx["folder"])))
    return made


def make_document(files, args, say, cancelled, ctx):
    """Шаг «в Word»: готовый текст собирается в DOCX или PDF."""
    from . import docs
    fmt = str(args.get("format") or "docx").lower().lstrip(".")
    fmt = fmt if fmt in ("docx", "pdf") else "docx"
    made = []
    for path in files:
        say(.85, "Собираю документ")
        with open(path, encoding="utf-8-sig") as source:
            made.append(docs.write(source.read(), fmt, str(ctx["folder"])))
    return made


def download(files, args, say, cancelled, ctx):
    from .. import engine
    url = str(args.get("url") or "").strip()
    if not url.startswith("http"):
        raise toolwork.Failed("не вижу ссылку")
    what = args.get("what", "video")
    quality = {"audio": "mp3", "photos": "photos", "cover": "thumb"}.get(what, "best")
    height = int(float(args.get("height") or 0))
    if what == "video" and height:
        quality = str(min(engine.RESOLUTIONS, key=lambda r: abs(r - height)))
    chosen = str(args.get("quality") or "")  # выбрано в плашке
    if chosen and (engine.split_video(chosen)[0] or engine.split_audio(chosen)[0]):
        quality = chosen
    if what == "subs":
        quality = f"sub:{args.get('sub_format') or 'srt'}:{args.get('lang') or 'ru'}"
    settings = dict(ctx["settings"], folder=ctx["folder"])
    playlist = None
    if engine.playlist_of(url) or engine.channel_of(url):
        say(0.0, "Смотрю список роликов")
        try:
            info = engine.probe(url, settings)
        except Exception as problem:
            raise toolwork.Failed(str(problem))
        videos = [item for item in info.get("items", []) if not item.get("dead")]
        videos = picked(args.get("pick"), videos)
        if not videos:
            raise toolwork.Failed("таких роликов в списке нет")
        if what == "subs":
            raise toolwork.Failed("субтитры скачиваю по одному ролику: дай ссылку на ролик")
        playlist = {"title": info.get("title"), "videos": videos, "total": len(info["items"])}
    job = None

    def update(state):
        if cancelled():
            job.stop()
        say(state.get("progress") or 0.0, state.get("state") or "Качаю")

    cut = args.get("cut")
    start, end = float(args.get("start") or 0), float(args.get("end") or 0)
    if not cut and end > start >= 0:
        cut = [int(start), int(end)]
    job = engine.Job(url, quality, settings, update, playlist=playlist, cut=cut)
    try:
        made = [str(path) for path in job.run()]
    except engine.Cancelled:
        raise toolwork.Cancelled()
    except engine.Failure as problem:
        raise toolwork.Failed(str(problem))
    if job.note:
        ctx["notes"].append(job.note)
    return made


def erase_object(files, args, say, cancelled, ctx):
    from PIL import Image

    from ..neural import erasenet, inpaint
    mask = str(args.get("mask") or "")
    if not os.path.isfile(mask):
        raise toolwork.Failed("сначала закрась на фото то, что убрать")
    picture = toolwork.load_picture(files[0])[0]
    if picture.getchannel("A").getextrema()[0] == 255:
        picture = picture.convert("RGB")
    selection = Image.open(mask).convert("L").resize(picture.size, Image.BILINEAR)
    strong = erasenet.wanted()
    if not strong:
        inpaint.prepare(lambda share, caption="": say(share * .5, caption), cancelled)
    result = inpaint.erase(picture, selection, lambda share, caption="": say(.5 + share * .5, caption),
                           cancelled, strong=strong)
    ext = "png" if result.mode == "RGBA" else "jpg"
    target = convert.free_path(ctx["folder"], f"{toolwork._stem(files[0])} — без лишнего", ext)
    result.save(target, **({"quality": 95} if ext == "jpg" else {}))
    ctx["shutter"] = (files[0], str(target))   # в плашке — шторка «стало / было»
    return [str(target)]


def pack(files, args, say, cancelled, ctx):
    from ..viewers import arc
    fmt = args.get("format") if args.get("format") in arc.FORMATS else "zip"
    name = (toolwork._stem(files[0]) if len(files) == 1 else "Архив") + arc.FORMATS[fmt]
    try:
        return [arc.create(list(files), os.path.join(ctx["folder"], name), fmt,
                           password=str(args.get("password") or ""),
                           progress=lambda v, *_: say(v, "Упаковываю"), cancel=_Stop(cancelled))]
    except arc.Cancelled:
        raise toolwork.Cancelled()
    except arc.ArcError as problem:
        raise toolwork.Failed(str(problem))


def unpack(files, args, say, cancelled, ctx):
    from ..viewers import arc

    def one(path, part):
        try:
            return arc.extract(path, ctx["folder"], password=str(args.get("password") or ""),
                               progress=lambda v, *_: part(v, "Распаковываю"), cancel=_Stop(cancelled))
        except arc.Cancelled:
            raise toolwork.Cancelled()
        except arc.NeedPassword:
            raise toolwork.Failed("архив с паролем: напиши «распакуй, пароль …»")
        except arc.ArcError as problem:
            raise toolwork.Failed(str(problem))

    return _each(files, say, one)


# «как у кино» → какой фильтр брать: по описанию, а не только по точному названию
FILTER_WORDS = (
    (("кино", "киношн", "голливуд"), "Кино"), (("вечер", "уют"), "Вечер"),
    (("плёнк", "пленк", "ретро", "старин", "винтаж"), "90-е"), (("архив",), "Архив"),
    (("чб", "ч/б", "черно-бел", "чёрно-бел", "монохром"), "Нуар"), (("нуар", "драм"), "Нуар"),
    (("закат",), "Закат"), (("рассвет",), "Рассвет"), (("золот",), "Золотой час"),
    (("лес", "зелен", "зелён"), "Лес"), (("море", "океан", "вода"), "Море"),
    (("осен",), "Осень"), (("весн",), "Весна"), (("туман", "дымк"), "Туман"),
    (("неон", "киберпанк"), "Неон"), (("дожд",), "Дождь"), (("портрет", "кож"), "Персик"),
    (("сочн", "ярк"), "Сочный"), (("холодн", "север"), "Север"), (("матов",), "Матовый"),
    (("мягк", "нежн"), "Нежный"), (("сепи",), "Сепия"))


def _filter_for(wanted):
    """Фильтр фоторедактора по названию или по описанию («как в кино», «вечерний»)."""
    from .. import photo
    wanted = wanted.lower().replace("ё", "е")
    for name, look in photo.FILTERS:
        if wanted and wanted in name.lower().replace("ё", "е"):
            return look
    for stems, name in FILTER_WORDS:
        if any(stem.replace("ё", "е") in wanted for stem in stems):
            return dict(photo.FILTERS)[name]
    return None


def photo_filter(files, args, say, cancelled, ctx):
    from .. import photo
    names = [name for name, _ in photo.FILTERS]
    look = _filter_for(str(args.get("filter") or ""))
    if look is None:
        raise toolwork.Failed("такого фильтра нет. Есть: " + ", ".join(names[1:12]) + "…")
    full = {**photo.neutral(), **look}
    return _each(files, say, lambda path, part: (
        part(.2, "Обрабатываю"), photo.save(path, ctx["folder"], full, cancelled))[1])


# слова → правка ползунка фоторедактора (в процентах шкалы)
ADJUST_WORDS = (
    (r"тепле|теплее|теплый|тёплый", "te", 30), (r"холодн|холоднее|синее", "te", -30),
    (r"ярче|светлее|осветли", "ex", 22), (r"темнее|темнее|затемни|приглуши", "ex", -22),
    (r"контрастн", "co", 28), (r"мягче|меньше контраст", "co", -24),
    (r"сочн|насыщенн", "sa", 30), (r"блекл|приглуш\w* цвет|менее насыщ", "sa", -30),
    (r"подними тени|тени ярче|осветли тени", "sh", 38), (r"притемни света|света темнее|убери пересвет", "hi", -38),
    (r"виньетк", "vg", 40), (r"резче|чётче|четче|резкост", "sp", 45), (r"зерн", "g", 35))
COLOR_WORDS = (("красн", 0), ("оранжев", 1), ("желт", 2), ("жёлт", 2), ("зелен", 3), ("зелён", 3),
               ("голуб", 4), ("син", 5), ("фиолет", 6), ("пурпур", 7), ("розов", 7))


def _adjust_args(text):
    """«Сделай теплее и подними тени», «зелень сочнее», «небо синее» → настройки."""
    text = text.lower()
    args = {}
    for pattern, key, amount in ADJUST_WORDS:
        if re.search(pattern, text):
            args[key] = amount
    for stem, band in COLOR_WORDS:
        if re.search(stem + r"\w*\s+(сочн|ярч|насыщ)|(сочн|ярч)\w*\s+" + stem, text):
            args["band"], args["band_sat"] = band, 45
        elif re.search(stem + r"\w*\s+(темн|тусклее|приглуш)", text):
            args["band"], args["band_light"] = band, -35
    if re.search(r"зелен\w*\s+(сочн|ярч)|зелень", text):
        args["band"], args["band_sat"] = 3, 45
    if re.search(r"небо\s+(синее|ярче|сочнее)", text):
        args["band"], args["band_sat"] = 5, 45
    return args


def look_from_args(args):
    """Настройки фоторедактора из слов чата (для навыка и для плашки «Проявка»)."""
    from .. import photo
    full = photo.neutral()
    for key in ("te", "ex", "co", "sa", "sh", "hi", "vg", "sp", "g"):
        if args.get(key) is not None:
            low, high = photo.CONTROLS[key][1:3]
            full[key] = int(max(low, min(high, float(args[key]))))
    if full["g"]:
        full["gt"] = 0
    if args.get("band") is not None:
        band = int(max(0, min(7, float(args["band"]))))
        for src, key in (("band_hue", "hh"), ("band_sat", "hs"), ("band_light", "hl")):
            if args.get(src) is not None:
                full[f"{key}{band}"] = int(max(-100, min(100, float(args[src]))))
    return full


def photo_adjust(files, args, say, cancelled, ctx):
    from .. import photo
    full = look_from_args(args)
    if not photo.colored(full):
        raise toolwork.Failed("не понял, что поправить: скажи, например, «теплее и ярче»")
    return _each(files, say, lambda path, part: (
        part(.2, "Правлю цвет"), photo.save(path, ctx["folder"], full, cancelled))[1])


def _disk_path(args):
    from ..disk import scan as disk
    where = str(args.get("where") or "downloads")
    home = os.path.expanduser("~")
    named = {"downloads": "Downloads", "desktop": "Desktop", "documents": "Documents"}
    if where == "home":
        return home
    if where == "drive":
        found = disk.volumes()
        return found[0][0] if found else home
    if where in named:
        return os.path.join(home, named[where])
    return where


def disk_usage(files, args, say, cancelled, ctx):
    from ..disk import scan as disk
    path = _disk_path(args)
    if not os.path.isdir(path):
        raise toolwork.Failed(f"нет такой папки: {path}")
    say(0.0, "Считаю")
    # сколько всего считать, известно только для целого диска: это его занятое место.
    # У обычной папки ход неизвестен, и выдумывать проценты не будем
    used = shutil.disk_usage(path).used if os.path.ismount(path) else 0

    def progress(total, count, where):
        say(min(.97, total / used) if used else 0.0, f"Считаю · {disk.human(total)}")

    result = disk.scan(path, progress, cancelled)
    if result.cancelled:
        raise toolwork.Cancelled()
    disk.remember(path, result)
    kinds = sorted(((disk.NAMES[k], disk.COLORS[k], v[0], v[1])
                    for k, v in result.kinds.items() if v[1]), key=lambda x: -x[2])
    ctx["disk"] = {
        "path": path, "size": result.root.size, "files": result.root.files,
        "kinds": kinds[:6], "denied": result.denied, "seconds": result.seconds,
        "folders": [(c.path, c.size) for c in result.root.children if c.folder][:4],
        "big": [(n.path, n.size) for n in result.top()[:4]]}
    try:   # на каком диске папка: сколько занято и свободно
        here = os.path.normcase(os.path.abspath(path))
        roots = [v for v in disk.volumes() if here.startswith(os.path.normcase(v[0]))]
        if roots:
            root, name, total, free = max(roots, key=lambda v: len(v[0]))
            ctx["disk"]["drive"] = (name, total, free)
    except OSError:
        pass
    if args.get("find") == "dupes":
        groups = disk.duplicates(result.root, lambda v: say(.5 + v * .5, "Ищу одинаковые файлы"),
                                 cancelled)
        if cancelled():
            raise toolwork.Cancelled()
        result.dupes = groups
        ctx["disk"]["dupes"] = [(g[0].size, [n.path for n in g]) for g in groups[:30]]
        if "notes" in ctx:
            ctx["notes"].append(f"Групп одинаковых файлов: {len(groups)}." )
    if "notes" in ctx:   # коротко для самой модели: чтобы могла отвечать на вопросы по цифрам
        top = ", ".join(f"{name} {disk.human(size)}" for name, _, size, _ in kinds[:3])
        ctx["notes"].append(f"{path}: занято {disk.human(result.root.size)}, "
                            f"файлов {result.root.files}. Больше всего: {top}")
    return []


# --- открыть инструмент (то, что без окна не делается) ---------------------
PLACES = {
    "loader": "Загрузчик", "convert": "Конвертер", "compress": "Компрессор", "qr": "QR-код",
    "cutout": "Удалить фон", "photo": "Photo", "editor": "Cut",
    "video": "Быстрая обрезка", "audio": "Аудиоредактор", "analysis": "Анализ звука",
    "voice": "Удалить голос", "record": "Запись экрана", "upscale": "Увеличить изображение",
    "vector": "Растр в вектор", "touchpad": "TouchPad", "webcam": "Камера",
    "disk": "Память", "metro": "Метроном", "tuner": "Тюнер", "split": "Разделить PDF", "join": "Соединить PDF",
    "order": "Порядок страниц", "viewphoto": "Photo", "viewplayer": "Плеер",
    "viewpdf": "PDF", "viewcdr": "CDR", "viewarchive": "Архив",
    "viewtorrent": "Торрент", "phone": "Drop", "timer": "Timer", "hotkey": "HotKey", "qwerty": "QWERTY", "clicker": "Clicker", "widget": "Widget", "dock": "Dock", "visor": "Visor", "locker": "Locker", "chat": "Messenger", "dictate": "Диктовка везде",
    "scanner": "Сканер", "notes": "Нотный редактор",
}


SKILLS = {skill.key: skill for skill in (
    Skill("metronome", "Метроном", ANY, None,
          "Включить метроном: темп (bpm), размер, звук щелчка; или выключить / ускорить / замедлить",
          {"bpm": _number("ударов в минуту, 20–300"), "signature": _text("размер: 4/4, 3/4, 6/8…"),
           "sound": _text("звук", "click", "wood", "tick", "cowbell", "hat", "sticks", "kick",
                          "bell", "beep", "marimba"),
           "sub": _text("деление доли", "1", "2", "3", "4"),
           "action": _text("что сделать", "start", "stop", "faster", "slower"),
           "play_bars": _number("тренажёр: сколько тактов играть"),
           "mute_bars": _number("тренажёр: сколько тактов молчать"),
           "climb_step": _number("тренажёр: на сколько bpm ускоряться"),
           "climb_bars": _number("тренажёр: через сколько тактов ускоряться"),
           "climb_to": _number("тренажёр: до какого темпа ускоряться")}, need_files=False),
    Skill("tuner", "Открываю тюнер", ANY, None,
          "Включить тюнер: человек играет или поёт, а он по микрофону показывает ноту, частоту и "
          "насколько она выше или ниже; можно задать инструмент и эталон A4",
          {"instrument": _text("инструмент", "chrom", "guitar", "bass", "uke", "violin"),
           "a4": _number("эталонная частота ноты ля первой октавы, 430–450 Гц")}, need_files=False),
    Skill("timer", "Ставлю таймер", ANY, None,
          "Таймер компьютера: выключить, усыпить или перезагрузить через N минут, ко времени или после "
          "задачи в LOVI, либо не давать компьютеру спать",
          {"act": _text("что сделать", "off", "sleep", "restart", "awake"),
           "minutes": _number("через сколько минут (для «awake»: на сколько, 0 — пока не выключат)"),
           "at": _text("вместо минут: ко времени, ЧЧ:ММ"),
           "after": {"type": "boolean", "description": "после того как закончится задача в LOVI"}},
          need_files=False),
    Skill("hotkey", "Собираю сценарий", ANY, None,
          "Сценарии и горячие клавиши компьютера: собрать цепочку действий по просьбе, запустить готовый сценарий по имени или открыть список",
          {"act": _text("что сделать", "make", "run", "open", "list"), "text": _text("просьба человека дословно")}, need_files=False),
    Skill("metro_song", "Ловлю темп песни", AUDIO + VIDEO, None,
          "Определить темп приложенной песни и сразу включить метроном в этот темп"),
    Skill("record_screen", "Записываю экран", ANY, None,
          "Записать видео с экрана компьютера (весь экран или область, со звуком или без)",
          {"what": _text("что снимать", "screen", "area", "window"),
           "sound": _text("звук", "system", "mic", "both", "none"),
           "wait": _number("секунд до начала")}, need_files=False),
    Skill("disk_usage", "Считаю, что занимает место", ANY, disk_usage,
          "Посмотреть, что занимает место на диске или в папке (по видам файлов и самое тяжёлое)",
          {"where": _text("где: downloads, desktop, documents, home, drive или путь к папке"),
           "find": _text("dupes — найти одинаковые файлы", "dupes")},
          need_files=False),
    Skill("remove_voice", "Удаляю голос", AUDIO + VIDEO, remove_voice,
          "Разделить песню на минусовку и вокал (убрать голос или музыку)",
          {"keep": _text("что отдать", "minus", "voice", "both"),
           "fast": {"type": "boolean", "description": "true — быстро, но грубее; только если просят побыстрее"},
           "format": _text("формат", "mp3", "wav")}),
    Skill("remove_background", "Убираю фон", PHOTO, remove_background,
          "Удалить фон с картинки",
          {"background": _text("чем заменить: clear (прозрачный), white, black или цвет #rrggbb"),
           "edge": _number("край: от −4 (уже) до 4 (шире)"), "clean": {"type": "boolean"}}),
    Skill("upscale", "Увеличиваю", PHOTO, upscale, "Увеличить картинку нейросетью",
          {"factor": _number("2, 4 или 8"),
           "model": _text("нейросеть: redraw дорисовывает детали", "natural", "web", "art", "redraw")}),
    Skill("convert", "Конвертирую", PHOTO + VIDEO + AUDIO + PDF, convert_files,
          "Переделать файл в другой формат (MP3, WAV, MP4, GIF, JPG, PNG, WEBP, PDF…); "
          "листы PDF в картинки JPG или PNG",
          {"format": _text("нужный формат")}, many=True),
    Skill("compress", "Сжимаю", PHOTO + VIDEO + AUDIO + PDF, compress, "Уменьшить вес файла",
          {"strength": _text("насколько", "light", "medium", "strong"),
           "target_mb": _number("уложиться в столько мегабайт")}),
    Skill("trim", "Обрезаю", AUDIO + VIDEO, trim, "Вырезать кусок звука или видео",
          {"start": _number("начало, секунды"), "end": _number("конец, секунды")}),
    Skill("sound", "Обрабатываю звук", AUDIO, process_audio,
          "Обработать звук: выровнять громкость, убрать тишину по краям, плавные края, скорость, моно",
          {"normalize": {"type": "boolean"}, "silence": {"type": "boolean"},
           "mono": {"type": "boolean"}, "fade_in": _number("секунды"),
           "fade_out": _number("секунды"), "volume": _number("во сколько раз громче, 1 — как было"),
           "speed": _number("от 0.5 до 2"), "format": _text("формат", "mp3", "wav", "m4a", "flac")}),
    Skill("clean_voice", "Чищу голос", AUDIO + VIDEO, clean_voice,
          "Очистить запись голоса: убрать шум, вырезать паузы, выровнять громкость по стандарту (−14 LUFS — "
          "YouTube и Spotify, −16 — подкасты)",
          {"noise": {"type": "boolean", "description": "убрать шум, по умолчанию да"},
           "strength": _text("сила шумодава", "light", "medium", "strong"),
           "pauses": {"type": "boolean", "description": "вырезать паузы между фразами"},
           "pause": _number("паузы длиннее скольки секунд резать, по умолчанию 0.4"),
           "loudness": _number("целевая громкость в LUFS, например -14; не указывай, если не просили"),
           "format": _text("формат", "mp3", "wav", "flac", "m4a")}),
    Skill("voice_style", "Меняю звучание", AUDIO + VIDEO, voice_style,
          "Готовая обработка голоса (подкаст, радио, телефон, робот, зал, бурундук, глубокий) или сдвиг "
          "тональности песни и голоса на полутоны без смены скорости",
          {"style": _text("обработка", "clean", "podcast", "radio", "phone", "robot", "hall", "chip", "deep"),
           "semitones": _number("тональность, полутоны от -12 до 12"),
           "format": _text("формат", "mp3", "wav", "flac", "m4a")}),
    Skill("pdf_marks", "Оформляю листы", PDF, actions.pdf_marks,
          "Водяной знак или номера страниц на всех листах PDF",
          {"watermark": _text("текст водяного знака"),
           "numbers": {"type": "boolean", "description": "поставить номера страниц"}}),
    Skill("pdf_pages", "Меняю страницы", PDF, pdf_pages, "Удалить или переставить страницы PDF",
          {"delete": _text("какие убрать, например 2, 4-6"), "order": _text("новый порядок: 3,1,2"),
           "reverse": {"type": "boolean"}}),
    Skill("to_phone", "Drop", ANY, to_phone,
          "Передать файлы на телефон или принять с телефона (QR-код прямо в чате)", need_files=False),
    Skill("fill_photo", "Открываю заливку", PHOTO, None,
          "Открыть Photo во вкладке «Убрать»: человек сам выделяет область лассо, рамкой или кистью "
          "и убирает лишнее; если названо, что выделить, оно выделится само",
          {"what": _text("что выделить, словами пользователя")}),
    Skill("erase_object", "Стираю лишнее", PHOTO, erase_object,
          "Стереть объект, надпись или человека с фото (найдётся по названию или закрашивается кистью)",
          {"what": _text("что убрать, словами пользователя")}),
    Skill("vectorize", "Перевожу в вектор", PHOTO, vectorize_picture,
          "Перевести растровую картинку в вектор SVG или PDF",
          {"format": _text("формат", "svg", "pdf", "both"),
           "style": _text("режим", "logo", "bw", "art")}),
    Skill("scan_document", "Делаю скан", PHOTO + PDF + (".heic", ".heif"), scan_document,
          "Сделать из фото документов настоящий скан: найти лист, выровнять, убрать тени и собрать чистый PDF с текстом, который ищется",
          {"view": _text("вид, только если назвали: color цветной документ, fine чёрно-белый с деталями, bw чёткий ч/б, bold плотный для бледной печати, pencil карандаш, grey серый, photo без обработки", "color", "fine", "bw", "bold", "pencil", "grey", "photo"),
           "name": _text("имя файла, если назвали")}, many=True),
    Skill("pdf_join", "Склеиваю PDF", PDF, pdf_join, "Соединить несколько PDF в один", many=True),
    Skill("pdf_split", "Разделяю PDF", PDF, pdf_split, "Достать листы из PDF",
          {"pages": _text("например 1-3, 5; пусто — каждый лист отдельно")}),
    Skill("pdf_rotate", "Поворачиваю PDF", PDF, pdf_rotate, "Повернуть страницы PDF",
          {"degrees": _number("90, 180 или 270"), "pages": _text("какие листы; пусто — все")}),
    Skill("analyze_audio", "Разбираю звук", AUDIO + VIDEO, analyze_audio,
          "Определить темп, тональность и аккорды, сделать MIDI"),
    Skill("piano_notes", "Пишу ноты", AUDIO + VIDEO, piano_notes,
          "Фортепианная партия песни: ноты в PDF и MIDI",
          {"level": _number("5 аккорды, 6 аккомпанемент"),
           "style": _text("стиль аккомпанемента", "pop", "jazz", "classic", "rock", "bossa", "lofi"),
           "strings": _text("струнные к роялю словами: квартет, 2 скрипки и виолончель; пусто — без них"),
           "net": _text("для уровня 4: fast любая музыка, song точнее для песен, piano соло рояля", "fast", "song", "piano")}),
    Skill("make_qr", "Делаю QR-код", ANY, make_qr, "Сделать QR-код из текста или ссылки",
          {"text": _text("что зашить в код"),
           "dots": _text("форма точек", "square", "rounded", "dots", "lines"),
           "eyes": _text("форма глаз", "square", "rounded", "circle"),
           "color": _text("цвет #rrggbb"), "color2": _text("второй цвет градиента #rrggbb"),
           "caption": _text("подпись на рамке")}, need_files=False),
    Skill("download", "Скачиваю", ANY, download, "Скачать видео, звук или фото по ссылке",
          {"url": _text("ссылка"), "what": _text("что", "video", "audio", "photos", "cover", "subs"),
           "pick": _text("для плейлиста или канала: all, first:5, 1-3,7"),
           "lang": _text("язык субтитров: ru, en, kk"),
           "height": _number("качество видео, например 1080"),
           "start": _number("скачать кусок: начало, секунды"),
           "end": _number("скачать кусок: конец, секунды")}, need_files=False),
    Skill("video_edit", "Обрабатываю видео", VIDEO, actions.video_edit,
          "Простой монтаж: склеить видео по порядку (join), повернуть (rotate), сделать вертикальным "
          "9:16 (vertical) или квадратным (square), убрать звук (mute)",
          {"op": _text("что сделать", *actions.VIDEO_OPS),
           "degrees": _number("для rotate: 90, 180 или 270")}, many=True),
    Skill("pdf_stamp", "Пишу на странице", PDF, actions.pdf_stamp,
          "Поставить на страницу PDF надпись текстом или картинку-подпись (приложенную)",
          {"text": _text("что написать"), "corner": _text("где", *actions.CORNERS),
           "pages": _text("last, first, all или номера 1-3,5"),
           "size": _number("размер букв в пунктах"), "color": _text("цвет #rrggbb"),
           "image": {"type": "boolean", "description": "поставить приложенную картинку-подпись"}}),
    Skill("read_aloud", "Озвучиваю", (".pdf", ".txt", ".md"), actions.read_aloud,
          "Прочитать вслух PDF или текстовый файл: получается MP3 системным голосом"),
    Skill("play_music", "Включаю музыку", AUDIO, None,
          "Плеер прямо в чате: приложенные треки или папка с музыкой",
          {"where": _text("папка, если треки не приложены", "music", "downloads", "desktop")}, need_files=False),
    Skill("torrent_status", "Смотрю загрузки", ANY, None,
          "Торрент плашкой в чате: что качается, добавить по magnet или .torrent с выбором "
          "файлов, файлы раздачи, лимит скорости, убрать или удалить, создать .torrent",
          {"panel": _text("какой раздел открыть", "add", "files", "speed", "remove"),
           "source": _text("magnet-ссылка из слов человека")}, need_files=False),
    Skill("card_control", "Управляю", ANY, None,
          "Управлять тем, что уже идёт: пауза и треки плеера, стоп записи экрана, пауза торрента",
          {"card": _text("чем управлять", "player", "record", "torrent"),
           "action": _text("что сделать", "pause", "resume", "stop", "next", "prev")}, need_files=False),
    Skill("trim_card", "Открываю обрезку", AUDIO + VIDEO, None,
          "Плашка обрезки, когда куски видео или звука не названы по времени: человек выберет ручками"),
    Skill("track_card", "Слушаю трек", AUDIO + VIDEO, None,
          "Паспорт трека плашкой: темп, тональность, аккорды, метроном"),
    Skill("doc_convert", "Перевожу документ",
          (".docx", ".doc", ".odt", ".rtf", ".md", ".txt", ".html", ".tex",
           ".xlsx", ".xlsm", ".xls", ".csv", ".tsv", ".ods", ".xlsb"), actions.doc_convert,
          "Перевести документ: DOCX, MD, TXT, HTML в DOCX, PDF, TXT или MD (оформление "
          "сохраняется). Таблицы: XLSX↔CSV и в PDF",
          {"format": _text("во что", "pdf", "docx", "odt", "rtf", "md", "html", "txt", "xlsx", "csv",
                           "tsv", "json")}),
    Skill("edit_document", "Вношу правки", (".docx", ".txt", ".md", ".xlsx", ".xlsm"), officeskills.edit_document,
          "Поправить документ или таблицу Excel. Сначала прочитай содержимое, потом передай правки, каждую с новой "
          "строки. Слова: «было => стало», дословно как в файле. В Excel ещё: ячейка «D5 => 1200», формула на "
          "столбец «E2:E9 => =C2*D2» (номера строк сдвинутся сами), новая строка в конец «+ Лак | 3 | 1500», другой "
          "лист «Склад!B2 => 10». Оригинал не меняется, рядом копия",
          {"changes": _text("правки: по одной на строку")}),
    Skill("pdf_password", "Ставлю пароль", PDF, officeskills.pdf_password,
          "Поставить пароль на PDF (action=set) или снять его (action=remove, нужен старый пароль)",
          {"action": _text("что сделать", "set", "remove"), "password": _text("пароль")}),
    Skill("pdf_ocr", "Распознаю скан", PDF + PHOTO, officeskills.pdf_ocr,
          "Распознать текст со скана PDF или фото документа и сложить в DOCX, TXT или PDF "
          "(русский, казахский, английский)",
          {"format": _text("во что", "docx", "txt", "pdf", "md")}),
    Skill("cdr_export", "Достаю вектор из макета", (".cdr",), actions.cdr_export,
          "Выгрузить вектор (PDF) из макета CorelDRAW через сам CorelDRAW"),
    Skill("app_settings", "Меняю настройки", ANY, None,
          "Настройки LOVI Studio: тема, значок в трее, открыть или сменить папку загрузок",
          {"theme": _text("тема", "light", "dark", "system"), "tray": _text("трей", "on", "off"),
           "folder": _text("папка загрузок", "open", "change")}, need_files=False),
    Skill("photo_show", "Открываю фото", PHOTO, None,
          "Photo: слайд-шоу приложенных фото или сравнить два фото (до и после)",
          {"action": _text("что сделать", "open", "slideshow", "compare")}, need_files=False),
    Skill("switch", "Переключаю", ANY, None,
          "Включить или выключить инструмент LOVI: QWERTY, Visor, Clicker, Dock, виджеты, Locker (только запереть). "
          "Без tool: перечислить, что сейчас включено",
          {"tool": _text("какой", *switches.TOOLS), "on": _text("включить, выключить или показать запертое", "on", "off", "show")}, need_files=False),
    Skill("dictation", "Диктовка везде", ANY, None,
          "Диктовка везде: открыть её настройки, включить, выключить или сменить горячую клавишу",
          {"action": _text("что сделать", "open", "on", "off"),
           "key": _text("клавиша", "ctrl_space", "ctrl_alt_space", "f9", "right_ctrl")},
          need_files=False),
    Skill("pack", "Упаковываю", ANY, pack, "Запаковать файлы в архив",
          {"format": _text("формат", "zip", "7z"), "password": _text("пароль")}, many=True),
    Skill("unpack", "Распаковываю", ARCHIVES, unpack, "Распаковать архив",
          {"password": _text("пароль")}),
    Skill("transcribe", "Расшифровываю", AUDIO + VIDEO, transcribe,
          "Выписать речь из аудио или видео в документ (DOCX, TXT или PDF). Для ссылки "
          "сначала download со what=audio, потом этот шаг",
          {"format": _text("формат", "docx", "txt", "pdf"),
           "language": _text("язык речи", "auto", "ru", "en", "kk")}),
    Skill("make_document", "Собираю документ", (".md", ".txt"), make_document,
          "Поместить готовый текст в документ Word (DOCX) или PDF и отдать файл в чат. "
          "Ставится после transcribe (format=md)",
          {"format": _text("формат файла", "docx", "pdf")}),
    Skill("photo_filter", "Накладываю фильтр", PHOTO, photo_filter,
          "Применить к фото фильтр фоторедактора по названию или описанию (как в кино, вечерний, ч/б)",
          {"filter": _text("название фильтра или описание")}),
    Skill("photo_adjust", "Правлю цвет", PHOTO, photo_adjust,
          "Поправить цвет фото словами: теплее, ярче, контрастнее, сочнее, поднять тени, виньетка; "
          "можно один цвет (зелень сочнее, небо синее)",
          {"te": _number("тепло, -100…100"), "ex": _number("свет, -100…100"),
           "co": _number("контраст, -100…100"), "sa": _number("насыщенность, -100…100"),
           "sh": _number("тени, -100…100"), "hi": _number("света, -100…100"),
           "vg": _number("виньетка, 0…100"), "sp": _number("резкость, 0…100"),
           "band": _number("цвет HSL: 0 красный, 1 оранжевый, 2 жёлтый, 3 зелёный, 4 голубой, "
                           "5 синий, 6 фиолетовый, 7 пурпурный"),
           "band_hue": _number("сдвиг тона этого цвета, -100…100"),
           "band_sat": _number("насыщенность этого цвета, -100…100"),
           "band_light": _number("яркость этого цвета, -100…100")}),
)}

OPEN = Skill("open_tool", "Открываю", ANY, None,
             "Открыть инструмент LOVI в окне (запись экрана, видеоредактор, тачпад, камера, "
             "память, торрент, фоторедактор и другое, что без человека не сделать)",
             {"tool": _text("какой", *PLACES)}, need_files=False)


def _checked(skill, result, last):
    """Инструмент отчитался — убедиться, что файлы и правда есть."""
    for path in result:
        if not os.path.exists(path) or (os.path.isfile(path) and not os.path.getsize(path)):
            raise toolwork.Failed(f"готовый файл не записался: {os.path.basename(path)}")
    if not result and (not last or skill.key == "download"):
        raise toolwork.Failed("инструмент не отдал файл")


# после этих шагов исходный файл больше не нужен: есть его новая версия
REPLACES = ("compress", "trim", "sound", "upscale", "remove_background", "erase_object",
            "photo_filter", "photo_adjust", "pdf_pages", "pdf_rotate", "pdf_join", "pdf_stamp",
            "video_edit", "make_document")   # make_document: черновик .md в итог не нужен
LISTENS = ("analyze_audio", "piano_notes", "metro_song")   # им нужна песня, а не минусовка
SOUND_FORMATS = ("MP3", "WAV", "FLAC", "M4A", "OGG", "OPUS")


MAX_STEPS = 6
PDF_OUT = ("pdf_stamp", "pdf_join", "pdf_split", "pdf_pages", "pdf_rotate", "piano_notes")


def _gives(key, args):
    """Какие расширения может отдать шаг; None — неизвестно, считаем, что что угодно."""
    if key == "download":
        what = args.get("what", "video")
        return {"audio": AUDIO, "photos": PHOTO, "cover": PHOTO}.get(what, VIDEO if what == "video" else None)
    if key in ("convert", "sound") and args.get("format"):
        return ("." + str(args["format"]).lower().lstrip("."),)
    if key == "vectorize":
        return (".svg", ".pdf")
    if key == "read_aloud":
        return (".mp3",)
    if key == "make_document":
        return ("." + str(args.get("format") or "docx"),)
    if key == "transcribe":
        return ("." + str(args.get("format") or "docx"),)
    if key == "video_edit":
        return (".mp4",)
    if key == "cdr_export":
        return (".pdf",)
    if key in PDF_OUT:
        return (".pdf", ".mid") if key == "piano_notes" else (".pdf",)
    if key == "remove_voice":
        return AUDIO
    return None


def tidy(steps, files=()):
    """Привести цепочку в порядок до запуска: убрать повторы и лишнее, поставить скачивание первым,
    упаковку последней, проверить, что у каждого шага будет что-то на входе.

    Возвращает (шаги, пояснения): пояснения человеку, что поправлено или почему шаг убран."""
    notes, out = [], []
    for key, args in steps:
        if out and out[-1] == (key, args):          # два раза подряд одно и то же
            continue
        out.append((key, args))
    first = [s for s in out if s[0] == "download"][:1]    # скачивание всегда первое, и одно на цепочку
    if first and out[0] is not first[0]:
        notes.append("Скачивание поставил первым: без файла остальное не начать.")
    last = [s for s in out if s[0] == "pack"][:1]
    rest = [s for s in out if s[0] not in ("download", "pack")]
    ordered = first + rest + last
    if last and out[-1] is not last[0]:
        notes.append("Упаковку поставил в конец: упаковывать надо готовое.")
    have = tuple(files)
    made, kept = None, []         # made: что, возможно, лежит на выходе предыдущих шагов
    for key, args in ordered:
        skill = SKILLS.get(key)
        if skill is None:
            kept.append((key, args))
            continue
        if skill.need_files and skill.accepts is not ANY:
            fed = (made is None and any(skill.fits(p) for p in have)) or \
                  (made is not None and (made is True or any(e in skill.accepts for e in made)))
            if made is None and not have:
                fed = False
            if not fed and kept:
                notes.append(f"Шаг «{skill.title.lower()}» убрал: ему нечего принять, после предыдущих шагов "
                             "подходящего файла не будет.")
                continue
        kept.append((key, args))
        if key in ("download", "convert", "sound", "vectorize", "remove_voice", "draw", "video_edit",
                   "cdr_export", "doc_convert", "read_aloud", "transcribe",
                   "make_document", *PDF_OUT):
            gave = _gives(key, args)
            made = True if gave is None else gave
        elif key not in REPLACES and made is None:
            made = None
    if len(kept) > MAX_STEPS:
        notes.append(f"В цепочке {len(kept)} шагов, оставил первые {MAX_STEPS}: остальное скажи отдельно.")
        kept = kept[:MAX_STEPS]
    return kept, notes


def renamed(steps):
    """Старые разговоры помнят шаг под прежним именем: «Повторить» в них должно работать."""
    return [("make_document" if key == "lovi_word" else key, args) for key, args in steps]


def run_plan(steps, attached, earlier, context, progress, cancelled, made):
    """Шаги по порядку: результат каждого проверяется и идёт в следующий."""
    context["images"] = [p for p in attached if os.path.splitext(p)[1].lower() in PHOTO]
    base = context.get("offset", 0)   # повтор с середины: шаги до него уже сделаны
    outputs, total = list(context.get("kept", [])), len(steps)
    chain = made.get("chain")
    if not chain or len(chain) < base + total:
        chain = made["chain"] = [{"key": key, "state": "wait"} for key, _ in steps]
        base = 0
    whole = len(chain)
    stages = []        # что отдал каждый шаг, свежие в начале
    before = {}        # сжатый файл → из чего его сжали
    for number, (key, args) in enumerate(steps):
        skill = SKILLS[key]
        entry = chain[base + number]
        entry.update(state="live", error="")
        made["at"], made["step_share"] = base + number, 0.0
        began = time.monotonic()
        made["title"] = skill.title + (f" · шаг {base + number + 1} из {whole}" if whole > 1 else "")
        if key == "pack":
            files = inputs(key, (outputs, attached, earlier))
        elif skill.need_files:
            pools = [found for kind, found in stages
                     if not (kind == "remove_voice" and key in LISTENS)]
            files = inputs(key, (*pools, attached, earlier))
        else:
            files = []
        if key == "convert" and str(args.get("format", "")).upper() in SOUND_FORMATS \
                and any(p in before for p in files):
            files = [before.get(p, p) for p in files]
            context.setdefault("notes", []).append("Звук снял с оригинала, не со сжатой копии: так чище.")

        def say(share, caption="", number=number):
            made["step_share"] = max(0.0, min(1.0, share))
            progress((number + share) / total, caption)

        try:
            if skill.need_files and not files:
                raise toolwork.Failed("для этого шага нет подходящего файла")
            for attempt in (1, 2):
                say(0.0, "Пробую ещё раз" if attempt > 1 else "")
                try:
                    result = skill.run(files, args, say, cancelled, context)
                    break
                except toolwork.Failed:  # сеть моргнула: загрузку стоит повторить
                    if key != "download" or attempt > 1 or cancelled():
                        raise
            if cancelled():
                raise toolwork.Cancelled()
            _checked(skill, result, number == total - 1)
        except toolwork.Cancelled:
            entry["state"] = "stop"
            raise
        except toolwork.Failed as problem:
            entry.update(state="err", error=str(problem))
            if whole == 1:
                raise
            ready = " Готовое из прошлых шагов лежит в плашке." if outputs else ""
            raise toolwork.Failed(f"шаг {base + number + 1} из {whole}, «{skill.title.lower()}»: "
                                  f"{problem}.{ready}")
        entry.update(state="done", took=round(time.monotonic() - began), out=_brief(result))
        if key == "compress" and len(result) == len(files):
            before.update({new: old for old, new in zip(files, result) if new != old})
        stages.insert(0, (key, result))
        # заменённое пропадает из итога, а то, из чего сделали новое (звук, ноты), остаётся
        used = files if key in REPLACES else []
        outputs = result + [p for p in outputs if p not in used and p not in result]
        made["files"] = outputs
        roles.mark(made, key, result)
        if context.get("pairs"):   # улучшенное фото: потом покажем «до / после»
            made["compare"] = list(context["pairs"][-1])
        if context.get("qr") and key == "make_qr":
            made["qr"] = context["qr"]
        if context.get("shutter") and key == "erase_object":
            made["shutter"] = list(context["shutter"])
        if context.get("disk"):    # карточка «что занимает место»
            made["disk"] = context["disk"]
        if context.get("tracks"):   # разделённая песня: окно «Послушать»
            made["listen"] = list(context["tracks"])
    made["at"] = -1
    if whole > 1:
        made["title"] = " → ".join(SKILLS[entry["key"]].title for entry in chain if entry["key"] in SKILLS)
    return outputs


def _brief(result):
    """Что отдал шаг — коротко, для строки цепочки."""
    files = [p for p in result or [] if isinstance(p, str)]
    if not files:
        return "Готово"
    if len(files) == 1:
        name = os.path.basename(files[0])
        try:
            size = os.path.getsize(files[0]) / 1024 / 1024
        except OSError:
            return name
        return f"{name} · " + f"{size:.1f}".replace(".", ",") + " МБ" if size >= .1 else name
    return f"{len(files)} файлов" if len(files) > 4 else f"{len(files)} файла"


def near(question, files=(), most=10):
    """Описания только тех действий, что похожи на просьбу и подходят к файлам: для процессора,
    который полный список читает минутами. Ничего похожего — отдаём все."""
    def stems(text):
        return {w[:4] for w in re.findall(r"[a-zа-яё]{3,}", text.lower())}

    asked, found = stems(question), []
    sure = {key for key, pattern, _ in RULES if re.search(pattern, question.lower())}
    for n, skill in enumerate(SKILLS.values()):
        if files and skill.need_files and not any(skill.fits(p) for p in files):
            continue
        score = 3 * len(asked & stems(skill.title)) + len(asked & stems(skill.say))
        if skill.key in sure or (skill.key == "download" and URL.search(question)):
            score += 9
        if score:
            found.append((-score, n, skill))
    return [skill.schema() for _, _, skill in sorted(found, key=lambda f: f[:2])[:most]] or schemas()


def schemas():
    return [skill.schema() for skill in SKILLS.values()] + [OPEN.schema()]


def inputs(key, pools):
    """Файлы для действия: из первого набора (новые, потом прошлые результаты), где подходят."""
    skill = SKILLS[key]
    for pool in pools:
        found = [p for p in pool if skill.fits(p) and os.path.isfile(p)]
        if found:
            return found
    return []


# --- понять просьбу без модели ---------------------------------------------
_TIME = r"(\d{1,2}:\d{2}(?::\d{2})?|\d+(?:[.,]\d+)?)"


def _seconds(text):
    total = 0.0
    for part in text.replace(",", ".").split(":"):
        total = total * 60 + float(part)
    return total


def _voice_args(text):
    if re.search(r"(только|оставь|дай|скинь)[^.]{0,20}(голос|вокал|акапел)", text) \
            or re.search(r"(убери|удали|вырежи)[^.]{0,12}(музык|минус|инструментал)", text):
        return {"keep": "voice"}
    if re.search(r"(обе|оба|и то и другое|разделить на|раздели)", text):
        return {"keep": "both"}
    return {"keep": "minus"}


def _convert_args(text):
    names = {name for group in convert.FORMATS.values() for name, _ in group} | {"JPEG"}
    found = re.findall(r"(?:\bв\b|\bto\b|\bна\b)\s+\.?([a-zа-я0-9]{2,4})\b", text)
    russian = {"мп3": "MP3", "мп4": "MP4", "пдф": "PDF", "гиф": "GIF", "пнг": "PNG", "вав": "WAV"}
    for word in found:
        name = russian.get(word, word.upper())
        if name in names:
            return {"format": name}
    # формат не назван, но просят явно переделать: спросит плашка
    return {} if re.search(r"(конверт|переделай|преобразуй)", text) else None


def _sound_args(text):
    found = {}
    if re.search(r"нормализ|выровня\w*[^.]{0,12}(громк|звук|уров)", text):
        found["normalize"] = True
    if re.search(r"(убер|убрать|обреж|срежь|вырежь)\w*[^.]{0,16}тишин|без тишины", text):
        found["silence"] = True
    if re.search(r"\bмоно\b", text):
        found["mono"] = True
    if re.search(r"плавн\w+[^.]{0,16}(вход|начал|старт|кра[яй])|fade ?in", text):
        found["fade_in"] = 2
    if re.search(r"плавн\w+[^.]{0,24}(выход|конец|конц|кра[яй])|затухани|fade ?out", text):
        found["fade_out"] = 3
    times = re.search(r"в\s*(\d(?:[.,]\d+)?)\s*раз", text)
    if re.search(r"ускор|быстрее", text):
        found["speed"] = float(times[1].replace(",", ".")) if times else 1.15
    elif re.search(r"замедл|медленнее", text):
        found["speed"] = 1 / float(times[1].replace(",", ".")) if times else .9
    if re.search(r"громче", text):
        found["volume"] = 1.41
    elif re.search(r"\bтише\b", text):
        found["volume"] = .71
    return found


def _pages_args(text):
    if re.search(r"\bоткрой", text):
        return None  # просят сам инструмент
    if re.search(r"обратн|(перевер|развер)\w*[^.]{0,12}порядок", text):
        return {"reverse": True}
    numbers = re.search(r"(?:страниц\w*|лист\w*|порядке)\s*((?:\d+(?:\s*[-–]\s*\d+)?(?:\s*(?:,|и)\s*|\s+)?)+)",
                        text)
    if not numbers:
        return {}
    listed = re.sub(r"\s*(?:и|,)\s*|\s+(?=\d)", ",", numbers[1].strip(" ,"))
    return {"delete": listed} if re.search(r"(удали|убери|выкинь)", text) else {"order": listed}


def _compress_args(text):
    size = re.search(r"(\d+(?:[.,]\d+)?)\s*(мб|mb|мегабайт)", text)
    if size:
        return {"target_mb": float(size[1].replace(",", "."))}
    if re.search(r"(сильн|максимальн|очень|жёстк|жестк)", text):
        return {"strength": "strong"}
    if re.search(r"(слегка|немного|чуть|без потер)", text):
        return {"strength": "light"}
    return {}


def _trim_args(text):
    unit = r"(?:\s*(час\w*|мин\w*|сек\w*))?"            # «с 0:00, до 10 минут»: запятая и единицы не мешают
    span = re.search(rf"\b(?:с|от)\s+(?:{_TIME}{unit}|(начала))\s*[,;]?\s*(?:по|до|-|–|—)\s*{_TIME}{unit}", text)
    if span:
        def at(value, word):
            times = 1 if not word or ":" in value else 3600 if word.startswith("час") else 60 if word.startswith("мин") else 1
            return _seconds(value) * times
        end = at(span[4], span[5])
        return {"start": 0.0 if span[3] else at(span[1], span[2] or (span[5] if ":" not in span[4] else None)), "end": end}
    first = re.search(rf"перв\w+\s+{_TIME}\s*(сек|мин)", text)
    if first:
        return {"start": 0, "end": _seconds(first[1]) * (60 if first[2] == "мин" else 1)}
    return None


def _fill_args(text):
    """«выдели человека слева и залей» → что искать на фото. Без названия пусто: выделит сам человек."""
    from ..neural import findobject
    found = re.search(r"(?:выдели\w*|убер\w+|удал\w+|закрась\w*|замажь\w*)\s+(.+)", text.lower().replace("ё", "е"))
    if not found:
        return {}
    rest = findobject.FILLER.sub(" ", found[1].split(".")[0])
    rest = re.split(r"\b(и|а|потом|затем|на|в)\b|[,;!?]", rest)[0]
    word = findobject.english(rest)
    return {"what": " ".join(rest.split()[:4])} if word else {}


def _erase_args(text):
    from ..neural import findobject
    what = findobject.named(text)
    return {"what": what} if what else {}


def _upscale_args(text):
    factor = re.search(r"(?:[x×х]\s*([248])|\bв\s*([248])\s*раз|([248])\s*[x×х]\b)", text)
    args = {"factor": int(next(g for g in factor.groups() if g))} if factor else {}
    if re.search(r"(дорису|восстанов|оживи|реставр|максимальн\w+ (детал|качеств|четк))", text):
        args["model"] = "redraw"
    return args


def _link_args(rest):
    head = re.split(r"\b(?:потом|затем|после|дальше|далее|сожм|анализ|разбор|минус|переведи|конверт|убери|удали)", rest)[0]
    what = "subs" if "субтитр" in rest else \
        "audio" if re.search(r"(звук|аудио|мп3|mp3)", head) else \
        "video" if re.search(r"(клип|видео|ролик)", head) else \
        "audio" if re.search(r"(песн|музык)", head) else \
        "photos" if re.search(r"(фото|картинк)", head) else \
        "cover" if re.search(r"обложк|превью", rest) else "video"
    args = {"what": what}
    height = re.search(r"\b(2160|1440|1080|720|480|360)p?\b", rest)
    if height:
        args["height"] = int(height[1])
    if what == "subs":
        lang = next((code for stem, code in (("русск", "ru"), ("англ", "en"), ("казах", "kk"))
                     if stem in rest), "")
        if lang:
            args["lang"] = lang
            args["sub_format"] = "txt" if re.search(r"txt|текстом", rest) else \
                "vtt" if "vtt" in rest else "srt"
        return args
    span = _trim_args(rest)
    if span and span.get("end", 0) > span.get("start", 0):
        args["cut"] = [int(span["start"]), int(span["end"])]
    first = re.search(r"(перв|последн)\w+\s+(\d+)\s*(?:ролик|видео|шт)", rest)
    numbers = re.search(r"(?:ролики|видео номер\w*|номера)\s+(\d[\d\s,\-]*)", rest)
    if first:
        args["pick"] = f"{'first' if first[1] == 'перв' else 'last'}:{first[2]}"
    elif numbers:
        args["pick"] = re.sub(r"\s+", "", numbers[1].strip(" ,-"))
    elif re.search(r"\bвсе\b|\bцеликом\b|весь (плейлист|канал)", rest):
        args["pick"] = "all"
    return args


# Короткие команды тому, что уже идёт: только целой фразой, чтобы не перехватывать разговор
CONTROLS = (
    ("player", "pause", r"(поставь )?(музыку|трек|плеер) на паузу|(останови|стоп|выключи) (музыку|трек|плеер|песню)|"
                        r"(музыку|трек|плеер) (стоп|на паузу)|пауза (музыки|трека)"),
    ("player", "resume", r"(продолжи|возобнови)\w* (музыку|трек|песню|играть)|играй дальше|сними с паузы"),
    ("player", "next", r"(включи |давай )?следующ\w+ (трек|песн\w*)|следующий трек|дальше трек|переключи трек"),
    ("player", "prev", r"(включи |давай |верни )?(предыдущ\w+|прошл\w+) (трек|песн\w*)"),
    ("record", "stop", r"(стоп|останови|заверши|закончи|прекрати|выключи)\w* запись( экрана)?|запись стоп|хватит записывать"),
    ("record", "pause", r"(поставь )?запись на паузу|пауза записи|приостанови запись"),
    ("record", "resume", r"(продолжи|возобнови)\w* запись( экрана)?"),
    ("torrent", "pause", r"(останови|стоп|пауза|приостанови)\w* (торрент\w*|раздач\w+|загрузк\w+ торрент\w*)|"
                         r"(поставь )?торрент\w* на паузу|пауза торрента"),
    ("torrent", "resume", r"(продолжи|возобнови)\w* (торрент\w*|раздач\w+)"),
    ("", "pause", r"пауза|на паузу|поставь на паузу"),
)


def _control(text):
    said = " ".join(re.sub(r"[.!,]+", " ", text).split())
    said = re.sub(r"^(пожалуйста|бро|а теперь|теперь) | пожалуйста$", "", said)
    for card, action, pattern in CONTROLS:
        if re.fullmatch(pattern, said):
            return {"card": card, "action": action}
    return None


_TORRENT = r"(торрент\w*|раздач\w+)"


def _torrent_args(question, text, files):
    """Что просят у Торрент: {настройки плашки} или None."""
    magnet = re.search(r"magnet:\?\S+", question, re.I)
    if magnet and not re.search(r"\b(qr|кьюар|куар)", text):
        return {"source": magnet[0].rstrip(".,)")}
    given = [p for p in files if p.lower().endswith(".torrent")]
    if given and re.search(r"(добав|скача|загруз|качни|качай|открой|покажи|торрент|что (там |в )|внутри)", text):
        return {"source": given[0]}
    if re.search(r"(сделай|создай|собери)\w* (мне )?(из [^.]{0,30})?\.?торрент", text) \
            or (files and re.search(r"раздай (это|этот|эту|эти)", text)):
        return {"make": files[0]} if files else {"panel": "add"}
    if not re.search(_TORRENT, text):
        return None
    if re.search(r"(сними|убери|отключи|выключи)\w* [^.]{0,14}(лимит|ограничени)", text):
        return {"limit": 0}
    speed = re.search(r"(\d+(?:[.,]\d+)?)\s*(мб|мегабайт\w*|кб|килобайт\w*)", text)
    if speed and re.search(r"(ограничь|ограничи|лимит|урежь|не быстрее|не больше|скорост)", text):
        kb = float(speed[1].replace(",", ".")) * (1024 if speed[2].startswith("м") else 1)
        up = bool(re.search(r"(отдач|на раздачу|скорост\w* раздачи)", text))
        return {"limit": max(1, int(kb)), "up": up}
    if re.search(r"(лимит|ограничь|ограничи|настрой\w*)[^.]{0,20}(скорост|" + _TORRENT + ")|"
                 r"скорост\w* " + _TORRENT, text):
        return {"panel": "speed"}
    if re.search(r"(убери|убрать|удали|удалить|выкинь)\w* ([^.]{0,24} )?(из )?" + _TORRENT, text):
        return {"panel": "remove"}
    if re.search(r"(добав|скача|качни|закинь)\w* (еще )?(нов\w+ )?(торрент|раздачу)", text):
        return {"panel": "add"}
    if re.search(r"(сколько [^.]{0,16}(осталось|еще)|когда (скачается|докачается))", text):
        return {}
    if re.search(r"(файлы|что внутри|список файлов)[^.]{0,14}" + _TORRENT, text):
        return {"panel": "files"}
    return None


def _record_args(text):
    args = {}
    if re.search(r"\bокн[оа]\b", text):
        args["what"] = "window"
    elif re.search(r"област|кусок|часть экрана|выдел", text):
        args["what"] = "area"
    elif re.search(r"весь экран|целиком", text):
        args["what"] = "screen"
    if re.search(r"без звук", text):
        args["sound"] = "none"
    elif re.search(r"микрофон|голос", text):
        args["sound"] = "both" if re.search(r"систем|компьютер", text) else "mic"
    elif re.search(r"со звуком|звук компьютера|системн", text):
        args["sound"] = "system"
    if re.search(r"сразу|без отсчёта|без отсчета", text):
        args["wait"] = 0
    return args


METRO_SOUNDS = (("wood", r"дерев"), ("tick", r"механ|маятник|классическ"), ("cowbell", r"колокол|ковбелл|cowbell"),
                ("hat", r"хэт|хет|hat"), ("sticks", r"палоч"), ("kick", r"бочк|бас[- ]?бараб|кик"),
                ("bell", r"звоноч|колокольчик"), ("beep", r"электро|бип|писк"), ("marimba", r"маримб"),
                ("click", r"\bклик"))


def _metro_args(text):
    args = {}
    if re.search(r"(выключ|останов|отключ|стоп|хватит|заглуш|вырубь)", text):
        return {"action": "stop"}
    bpm = re.search(r"(\d{2,3})\s*(bpm|бпм|уд\w*|бит\w*)", text) or re.search(r"\bна\s+(\d{2,3})\b", text) \
        or re.search(r"\bметроном\w*\s+(\d{2,3})\b", text)
    if bpm:
        args["bpm"] = int(bpm[1])
    meter = re.search(r"\b(\d{1,2})\s*/\s*(2|4|8|16)\b", text)
    if meter:
        args["signature"] = f"{meter[1]}/{meter[2]}"
    for key, pattern in METRO_SOUNDS:
        if re.search(pattern, text):
            args["sound"] = key
            break
    for value, pattern in (("4", r"шестнадцат"), ("3", r"триол"), ("2", r"восьм")):
        if re.search(pattern, text):
            args["sub"] = value
            break
    _trainer_args(text, args)
    if not bpm and re.search(r"(быстрее|ускор|побыстрее)", text):
        args["action"] = "faster"
    elif not bpm and re.search(r"(медленнее|замедл|помедленнее)", text):
        args["action"] = "slower"
    return args


def _trainer_args(text, args):
    """«Играй 3 такта, молчи 1», «ускоряй на 5 каждые 4 такта до 160»."""
    said = re.search(r"молч\w*\s+(\d{1,2})\s*такт\w*\s+из\s+(\d{1,2})", text)
    if said:
        args["mute_bars"], args["play_bars"] = int(said[1]), max(1, int(said[2]) - int(said[1]))
    else:
        play = re.search(r"игра\w*\s+(\d{1,2})\s*такт", text)
        mute = re.search(r"молч\w*\s+(\d{1,2})(?:\s*такт|\b)", text)
        if play:
            args["play_bars"] = int(play[1])
        if mute:
            args["mute_bars"] = int(mute[1])
    climb = re.search(r"ускор\w*\s+на\s+(\d{1,2})(?:\s*(?:bpm|бпм|уд\w*))?\s+кажд\w*\s+(\d{1,2})\s*такт\w*"
                      r"(?:\s+до\s+(\d{2,3}))?", text)
    if climb:
        args["climb_step"], args["climb_bars"] = int(climb[1]), int(climb[2])
        if climb[3]:
            args["climb_to"] = int(climb[3])
    return args


def _video_rotate(text):
    found = re.search(r"\b(90|180|270)\b", text)
    degrees = int(found[1]) if found else 270 if re.search(r"влево|против", text) else 90
    return {"op": "rotate", "degrees": degrees}


def _settings_args(text):
    """«Включи тёмную тему», «открой папку загрузок», «убери из трея»."""
    if re.search(r"(тем\w+ тем|тему на темн|темную тему)", text):
        return {"theme": "dark"}
    if re.search(r"светл\w+ тем|тему на светл", text):
        return {"theme": "light"}
    if re.search(r"(системн\w+ тем|тему как в системе)", text):
        return {"theme": "system"}
    if re.search(r"(открой|покажи) (мне )?папк\w+ (загрузок|с загрузками)", text):
        return {"folder": "open"}
    if re.search(r"(смени|поменяй|измени)\w* папк\w+ (загрузок|для загруз)", text):
        return {"folder": "change"}
    if re.search(r"\bтре[йея]\b", text):
        if re.search(r"(убери|выключи|отключи|не показывай)", text):
            return {"tray": "off"}
        if re.search(r"(включи|добавь|показывай|сверни)", text):
            return {"tray": "on"}
    return None


def _dictate_args(text):
    if re.search(r"(выключи|отключи)\w* диктовк", text):
        return {"action": "off"}
    if re.search(r"включи\w* диктовк", text):
        return {"action": "on"}
    if re.search(r"(открой|настрой|покажи)\w* диктовк", text):
        return {"action": "open"}
    return None


def _timer_args(text):
    """«Выключи комп через час» → {"act": "off", "minutes": 60}. Время не названо — minutes нет."""
    args = {}
    if re.search(r"(не\s+(дава\w+|дай\w*)\s+(\w+\s+)?(засыпа\w*|спать)|не\s+(засып|спать)|бодр|"
                 r"(комп\w*|ноут\w*)\s+не\s+(спал|засыпал))", text):
        args["act"] = "awake"
    elif re.search(r"(перезагруз|рестарт|reboot)", text):
        args["act"] = "restart"
    elif re.search(r"(усып|в сон|режим сна|таймер сна|спящ|засып\w+ через)", text):
        args["act"] = "sleep"
    elif re.search(r"(выключ|вырубь|отключ|shutdown)", text):
        args["act"] = "off"
    minutes = None
    if re.search(r"полтора\s+час", text):
        minutes = 90
    elif re.search(r"пол\s*часа", text):
        minutes = 30
    else:
        found = re.search(r"(\d+(?:[.,]\d+)?)\s*(час\w*|ч\b|мин\w*|м\b)", text)
        if found:
            value = float(found[1].replace(",", "."))
            minutes = round(value * 60) if found[2].startswith("ч") else round(value)
        elif re.search(r"через\s+час\b|на\s+час\b|час\b", text):
            minutes = 60
    if re.search(r"(пока не|насовсем|до выключения|без огранич)", text) and args.get("act") == "awake":
        minutes = 0
    when = re.search(r"\bв\s+([01]?\d|2[0-3])[:.]([0-5]\d)\b", text)
    if when and args.get("act") != "awake":
        args["at"] = f"{int(when[1]):02d}:{when[2]}"
        minutes = None
    elif re.search(r"после (того как|задач|загрузк|скачивани|экспорт|рендер)|когда (все )?(докачает|закончит|доделает)", text):
        args["after"] = True
    if minutes is not None:
        args["minutes"] = minutes
    return args


def _tuner_args(text):
    from ..tuner import engine as tuned
    args = {}
    for word, key in tuned.WORDS.items():
        if word in text:
            args["instrument"] = key
            break
    found = re.search(r"(?:\ba4\b|ля)\s*(?:=|по|на)?\s*(4[3-5]\d)", text)
    if found:
        args["a4"] = int(found[1])
    return args


def _disk_args(text):
    for key, pattern in (("downloads", r"загрузк|downloads"), ("desktop", r"рабоч\w+ стол"),
                         ("documents", r"документ"), ("drive", r"\bдиск[ае]?\b|систем"),
                         ("home", r"домашн|пользовател")):
        if re.search(pattern, text):
            return {"where": key}
    return {}


STYLES = (("podcast", r"подкаст"), ("radio", r"\bради"), ("phone", r"телефон\w* (голос|разговор|звонк)|(как|будто) (по|из) телефон"),
          ("robot", r"робот"), ("hall", r"(концертн\w+ зал|как в зале|\bэхо\b|реверб)"), ("chip", r"бурундук|писклив"),
          ("deep", r"(глубок|низк|груб)\w* голос|голос\w* (глубже|ниже|грубее)"))


def _style_args(text):
    """«Сделай голос как по радио», «подними на 2 полутона». None — не про это."""
    tone = re.search(r"(?:на\s*)?([+\-−]?)\s*(\d{1,2}(?:[.,]5)?)\s*(полутон|тон)", text)
    args = {}
    if tone:
        steps = float(tone[2].replace(",", ".")) * (1 if tone[3] == "полутон" else 2)
        down = tone[1] in ("-", "−") or re.search(r"(ниже|опусти|понизь|вниз)", text)
        args["semitones"] = max(-12.0, min(12.0, -steps if down else steps))
    if not tone or "голос" in text:
        style = next((key for key, pattern in STYLES if re.search(pattern, text)), "")
        if style:
            args["style"] = style
    return args or None


def _marks_args(text):
    args = {}
    if re.search(r"водян\w+ знак", text):
        said = re.search(r"[«\"]([^»\"]+)[»\"]", text)
        args["watermark"] = said[1].upper() if said else "КОПИЯ"
    if re.search(r"(пронумеруй|номера (страниц|листов)|нумераци)", text):
        args["numbers"] = True
    return args or None


RULES = (
    ("voice_style", r"((сделай|преврати|обработай|наложи|добавь|озвучь|пусть)\w*[^.]{0,30}(подкаст|\bради|телефон|робот|зал|эхо|реверб|бурундук|"
                    r"глуб|низк|груб)|\d\s*(полутон|тон)|(подними|опусти|повысь|понизь)\w*[^.]{0,14}(тональност|тон\b))", _style_args),
    ("pdf_marks", r"((постав|добав|наложи|сделай)\w*[^.]{0,20}(водян\w+ знак|номера (страниц|листов)|нумераци)|пронумеруй)", _marks_args),
    ("video_edit", r"(склей|соедини|объедини)\w*", lambda t: {"op": "join"}),
    ("video_edit", r"(поверн|переверн)\w*", _video_rotate),
    ("video_edit", r"(вертикальн\w+|9 ?[:x×х] ?16|для (сторис|рилс|reels|shorts|тикток))", lambda t: {"op": "vertical"}),
    ("video_edit", r"(квадратн\w+ видео|видео\w* квадратн\w+|1 ?[:x×х] ?1\b)", lambda t: {"op": "square"}),
    ("video_edit", r"((убер|удал|выключ|отключ)\w* (весь )?звук\b|без звука)", lambda t: {"op": "mute"}),
    ("convert", r"((извлеки|достань|вытащи|сохрани)\w* (только )?(звук|аудио)( дорожку)?)", lambda t: {"format": "MP3"}),
    ("convert", r"((сделай|сделать|переведи)\w*[^.]{0,12}\b(gif|гиф)\w*)", lambda t: {"format": "GIF"}),
    ("convert", r"(\bв (картинк\w+|изображени\w+))", lambda t: {"format": "PNG" if "png" in t else "JPG"}),
    ("read_aloud", r"(прочитай|прочти|зачитай|озвучь)\w*( мне)?( это| этот \w+| файл| документ| pdf)?( вслух)?", lambda t: {}),
    ("cdr_export", r"(вектор|в pdf|в пдф|экспорт)\w*", lambda t: {}),
    ("remove_voice", r"((убер|удал|вырежь|вырежи|убрать)\w*[^.]{0,20}(голос|вокал|музык)|минус(овк\w*)?\b|"
                     r"караоке|акапел|раздел\w+[^.]{0,20}(голос|вокал)|(оставь|только|дай|скинь)[^.]{0,20}(вокал|голос\b))", _voice_args),
    ("erase_object", r"((сотри|стереть|замажь)\w*|(убери|удали|убрать)\w*[^.]{0,24}"
                     r"(объект|предмет|надпис|водян\w+ знак|прохож|человек|лишне|провод))", _erase_args),
    ("remove_background", r"((убер|удал|убрать|вырежь|вырежи)\w*[^.]{0,20}фон|без фона)",
     lambda t: {"background": "white"} if "бел" in t else {}),
    ("upscale", r"(увелич|апскейл|upscale|(повыс|улучш)\w* (качество|разрешение|четкост)|дорисуй\w* детал|(восстанови|отреставрируй|оживи)\w*[^.]{0,16}(фото|снимок|лицо))", _upscale_args),
    ("vectorize", r"(в вектор|векториз|отрассируй|трассир|в svg|в свг|(сделай|нужен)\w* вектор)", lambda t: {}),
    ("pdf_join", r"((соедини|объедини|склей)\w*)", lambda t: {}),
    ("pdf_split", r"((раздели|разрежь|разбей)\w*(?=[^.]{0,20}(pdf|пдф|лист|страниц))|"
                  r"(раздели|разрежь|разбей)\w*(?=\s*$)|(достань|вытащи)\w*[^.]{0,12}(лист|страниц))",
     lambda t: {"pages": m[1].strip(" ,")} if (m := re.search(r"(?:лист\w*|страниц\w*|стр\.?)\s*"
                                                         r"([\d\s,\-–]+)", t)) else {}),
    ("pdf_pages", r"((удали|убери|выкинь)\w*[^.]{0,12}(страниц|лист(?!в))\w*|"
                  r"(перевер|развер)\w*[^.]{0,12}порядок|в обратном порядке|"
                  r"(поставь|переставь|расставь)\w*[^.]{0,20}(страниц|лист|порядк)\w*|порядок страниц)",
     _pages_args),
    ("sound", r"(нормализ|выровня\w*[^.]{0,12}(громк|звук|уров)|тишин|\bмоно\b|плавн\w+[^.]{0,16}(вход|выход|начал|конец|конц|кра)|"
              r"затухани|громче|\bтише\b|ускор|замедл|(обработай|улучши|почисти)\w*[^.]{0,12}звук)", _sound_args),
    ("pdf_rotate", r"(поверн|переверн)\w*",
     lambda t: {"degrees": int(m[1])} if (m := re.search(r"\b(90|180|270)\b", t)) else {}),
    ("analyze_audio", r"(тональност|аккорд|темп\b|bpm|бпм|проанализ|анализ\w*\s+(песн|трек|аудио|звук|музык|композиц)|разбор\w*\s+(песн|трек|аудио|звук|музык)|разбери (трек|песню|музыку)|что за песня)",
     lambda t: {}),
    ("piano_notes", r"(\bнот(ы|ами|ки)?\b|партитур|фортепиан\w+\s+парт|парти\w+\s+(для\s+)?(фортепиано|пианино)|сними на слух)",
     lambda t: {}),
    ("trim", r"(обреж|обрез|вырежь кусок|вырежи кусок|оставь (кусок|фрагмент)|оставь с )", _trim_args),
    ("compress", r"(сожми|сжать|сожмите|уменьш\w+[^.]{0,12}(вес|размер))", _compress_args),
    ("unpack", r"(распакуй|разархивируй|извлеки из архива)",
     lambda t: {"password": m[1]} if (m := re.search(r"пароль\s+(\S+)", t)) else {}),
    ("pack", r"(запакуй|заархивируй|в архив|в zip|в зип)", lambda t: {"format": "7z"} if "7z" in t else {}),
    ("convert", r"(конверт|переделай|переведи(?:\s+\w+){0,2}\s+в\b|сделай из|сохрани как|преобразуй|формат)", _convert_args),
    ("to_phone", r"((отправ|скинь|перекинь|передай|кинь)\w*[^.]{0,20}на телефон|на телефон\w* (отправ|скинь|перекинь)\w*)",
     lambda t: {}),
    ("pdf_password", r"((постав|сними|убери|сбрось|защити)\w*[^.]{0,25}парол|парол\w*[^.]{0,15}(на|с) (pdf|пдф))",
     lambda t: {"action": "remove" if re.search(r"(сними|убери|сбрось)", t) else "set",
                **({"password": m[1]} if (m := re.search(r"парол\w*\s+[«\"]?([^\s«»\"]+)", t)) else {})}),
    ("pdf_ocr", r"(распознай|оцифруй|вытащи текст из скан|скан\w* в (текст|word|ворд|docx))",
     lambda t: {"format": "txt" if "txt" in t else "pdf" if re.search(r"в (pdf|пдф)", t) else "docx"}),
)
DOC_WORDS = (("pdf", r"пдф|pdf"), ("docx", r"docx|ворд|word"), ("xlsx", r"xlsx|эксел|excel"),
             ("csv", r"csv"), ("tsv", r"tsv"), ("json", r"json"), ("html", r"html"),
             ("md", r"markdown|маркдаун|\bmd\b"), ("odt", r"odt"), ("rtf", r"rtf"), ("txt", r"txt|простой текст"))


def _doc_target(text, files):
    """«Переведи в PDF» про документ или таблицу: во что, или пусто."""
    kinds = SKILLS["doc_convert"]
    if not files or not all(kinds.fits(p) for p in files):
        return ""
    found = re.search(r"(конверт\w*|переведи|переделай|преобразуй|сохрани|сделай)\b[^.]*?\b(?:в|как|из него)\s+(\S+)", text)
    if not found:
        return ""
    return next((key for key, pattern in DOC_WORDS if re.match(pattern, found[2])), "")


OPENERS = (
    ("viewpdf", r"(lovi pdf|pdfcraft)"),
    ("notes", r"(нотн\w* редактор)"),
    ("record", r"(запи[сш]\w* экран|скринкаст)"), ("touchpad", r"(тачпад|touchpad)"),
    ("webcam", r"(вебкамер|веб-камер|lovi камер)"), ("disk", r"(lovi память)"),
    ("editor", r"(видеоредактор|смонтир|lovi cut|concat)"), ("viewtorrent", r"(торрент)"),
    ("phone", r"(с телефона|на телефон)"),
)


def _rules(text, files):
    """Действия над файлами в том порядке, в каком их назвали."""
    found, rules_text = [], text
    exts = {os.path.splitext(p)[1].lower() for p in files}
    for key, pattern, args in RULES:
        match = re.search(pattern, rules_text)
        if not match or not files:
            continue
        skill = SKILLS[key]
        if skill.accepts is not ANY and not exts & set(skill.accepts):
            continue
        values = args(text)
        if values is None:  # без обязательной настройки (формат, границы) пусть уточняет модель
            continue
        found.append((match.start(), key, values))
        rules_text = rules_text[:match.start()] + " " * len(match[0]) + rules_text[match.end():]
    return [(key, values) for _, key, values in sorted(found, key=lambda f: f[0])]


# что окажется на диске после загрузки: под это подбираются следующие шаги
LOADED = {"video": ".mp4", "audio": ".mp3", "photos": ".jpg", "cover": ".jpg"}


def _after_link(rest, what):
    """«…и убери голос», «…потом сожми»: шаги над тем, что скачается."""
    kind = LOADED.get(what)
    if not kind:
        return []
    steps = []
    for key, args in _rules(rest, ["скачанное" + kind]):
        if key == "trim" or (key == "convert" and "." + str(args.get("format", "")).lower() == kind):
            continue  # кусок и нужный формат загрузчик берёт сам
        steps.append((key, args))
    return steps


# «скачай из видео текст», «расшифруй это видео», «что там говорят»
SPEECH_TEXT = (r"(расшифр|транскриб|(скача|вытащ|достан|получ|выпиш|вытян|извлек|сдела)\w*[^.:]{0,30}\bтекст\b"
               r"|\bтекст\w* (из|с) (эт\w+ )?(видео|ролик|запис)|(из|с) (эт\w+ )?(видео|ролика)\w*[^.:]{0,16}\bтекст\b)")
# после «потом» названо действие, которого правила не знают: пусть цепочку соберёт модель
SEQUEL = (r"\b(потом|затем|после (этого|чего)|а дальше)\b.*?(сдела|помест|встав|переве|пришл|выдай|отправ|"
          r"сохран|напиши|перескаж|открой|добав)")


IN_WORD = re.compile(r"(lovi word|\bворд)", re.I)


def _speech_steps(rest):
    """Расшифровка и, если нужен документ, сборка DOCX отдельным шагом."""
    fmt = "pdf" if re.search(r"pdf|пдф", rest) else \
        "txt" if re.search(r"\btxt\b|простой текст|блокнот", rest) else "docx"
    language = next((code for stem, code in (("на русск", "ru"), ("на англ", "en"), ("на казах", "kk"))
                     if stem in rest), "auto")
    if fmt == "txt" and not IN_WORD.search(rest):
        return [("transcribe", {"format": "txt", "language": language})]
    return [("transcribe", {"format": "md", "language": language}),
            ("make_document", {"format": "pdf" if fmt == "pdf" else "docx"})]


def _speech_chain(url, rest):
    if "субтитр" in rest or not re.search(SPEECH_TEXT, rest):
        return []
    return [("download", {"url": url, "what": "audio"}), *_speech_steps(rest)]


def _voice_args(text):
    """«Убери шум и паузы», «почисти голос», «сделай громкость −14»: очистка записи голоса. Иначе None."""
    noise = re.search(r"(шум|шипен|фон\w* гул|пощелк|почисти\w* (голос|запис|звук)|очисти\w* (голос|запис|звук))", text)
    pauses = re.search(r"(пауз|затяжк)", text)
    level = re.search(r"(-|−|минус )\s?(\d{1,2})\s?(lufs|лафс|люфс)|(lufs|лафс|люфс)", text)
    if not (noise or pauses or level):
        return None
    if re.search(r"(минус\w* (из|от)|убери\w* (голос|вокал)|удали\w* (голос|вокал)|без (голоса|вокала)|ноты|аккорд|темп\b)", text):
        return None
    args = {"noise": bool(noise)}
    if pauses:
        args["pauses"] = True
    if level:
        number = re.search(r"(\d{1,2})", level.group(0))
        args["loudness"] = -float(number.group(1)) if number else -14.0
    elif re.search(r"(подкаст)", text):
        args["loudness"] = -16.0
    if re.search(r"(сильн|жестк|жёстк|максимальн)", text):
        args["strength"] = "strong"
    elif re.search(r"(слегка|чуть|аккуратн|мягк)", text):
        args["strength"] = "light"
    return args


def _scan_args(text, files):
    """Просят скан бумаги? Настройки или None. «Распознай скан» и ноты — другие инструменты."""
    if re.search(r"распозна|\bнот[ыа]?\b|партитур|экран|qr|кьюар|\bв (word|ворд|docx)|текст из", text):
        return None
    asked = re.search(r" (отскан|просканир|сканир)\w*|(сделай|сделать|преврати|собери|переделай|нужен|хочу)[^.?]{0,30} скан(ы|а|ом)?\b|"
                      r"(как|будто) (со )?скан(ер|а)|скан (документ|договор|паспорт|чек|страниц|лист|бумаг)", text)
    if not asked:
        return None
    if files and not all(os.path.splitext(p)[1].lower() in (*PHOTO, *PDF, ".heic", ".heif") for p in files):
        return None
    mono = re.search(r"ч/б|\bчб\b|ч[её]рно-? ?бел", text)
    view = "pencil" if re.search(r"карандаш", text) else "bold" if re.search(r"бледн|выцвет|плотн", text) else \
        "fine" if mono and re.search(r"детал|полутон|подробн", text) else "bw" if mono else "color" if re.search(r"цветн", text) else "grey" if re.search(r"сер(ый|ым|ом)|оттенк", text) else ""
    return {"view": view} if view else {}


def _switch_args(text):
    return switches.parse(text)


def understand(question, files=()):
    """[(действие, настройки)] по простым правилам. Пустой список — пусть думает модель.

    Только явные просьбы: вопрос «как убрать фон?» без файла — это разговор."""
    text = " " + question.lower().replace("ё", "е") + " "
    control = _control(text)
    if control:
        return [("card_control", control)]
    flip = None if files else switches.parse(question)
    if flip is not None:
        return [("switch", flip)]
    if not files and switches.SCRIPTS.match(question.lower().replace("ё", "е")):
        return [("hotkey", {"act": "list", "text": question})]
    tool = "" if files else switches.shown(text.strip())
    if tool:
        return [("open_tool", {"tool": tool})]
    if re.search(r"(что (там )?(сейчас )?(кача(ется|ются|ет)|с торрент|с раздач)|мои (торрент|раздач)|"
                               r"(как там|покажи|статус) (мои )?(торрент|раздач))", text):
        return [("torrent_status", {})]
    if re.match(r"\s*(как|почему|зачем|что такое|можешь ли|умеешь|где)\b", text):
        return []
    from ..hotkey import words as hotkey
    wish = None if files else hotkey.wants(question)
    if wish is None and not files and hotkey.RUN.match(question) and re.search(r"сценари", text):
        wish = "run"
    if wish:
        return [("hotkey", {"act": wish, "text": question})]
    torrent = _torrent_args(question, text, files)
    if torrent is not None:
        return [("torrent_status", torrent)]
    # телефон как камера или тачпад — раньше плеера: «включи вебкамеру» не должно запускать музыку
    if re.search(r"(подключи|включи|запусти|сделай)\w* .{0,20}(тачпад|touchpad)|телефон\w* (как |вместо )(тачпад|мыш)", text):
        return [("open_tool", {"tool": "touchpad"})]
    if re.search(r"(подключи|включи|запусти|сделай)\w* .{0,24}(вебк|веб[- ]?камер)|телефон\w* (как |вместо )?(вебк|веб[- ]?камер)", text):
        return [("open_tool", {"tool": "webcam"})]
    if not files:
        for key, parse in (("app_settings", _settings_args), ("dictation", _dictate_args)):
            found = parse(text)
            if found:
                return [(key, found)]
    if not files and re.search(r"слайд[- ]?шоу\w* (из|по) папк", text):
        return [("photo_show", {"action": "slideshow"})]
    if not files and re.search(r"(прими|получи|забери|скинь мне|перекинь)\w*[^.]{0,24}с телефона", text):
        return [("to_phone", {})]
    if not files and re.search(r"(дубликат|одинаков\w+ файл|повторяющ\w+ файл)", text) \
            and re.search(r"(найди|покажи|поищи|убери|удали|проверь)", text):
        return [("disk_usage", {**_disk_args(text), "find": "dupes"})]
    if files and all(p.lower().endswith(AUDIO + VIDEO) for p in files) and IN_WORD.search(text) \
            and re.search(SPEECH_TEXT, text):
        return _speech_steps(text)
    media = [p for p in files if p.lower().endswith(AUDIO + VIDEO)]
    songs = [p for p in files if p.lower().endswith(AUDIO)]
    cleaning = _voice_args(text) if media else None
    if cleaning:
        return [("clean_voice", cleaning)]
    play = re.search(r" (включи|поставь|проиграй|сыграй|воспроизведи)\w* (мне )?(что[- ]нибудь |немного )?"
                     r"(музык|трек|песн|минус\b|плейлист)", text)
    if play or (songs and re.search(r" (включи|проиграй|сыграй|воспроизведи|дай послушать)\b", text)
                and not re.search(r"(метроном|тюнер|тем[уа]\b|диктовк|таймер|запис|субтитр)", text)):
        where = "downloads" if "загруз" in text else "desktop" if "рабоч" in text else ""
        return [("play_music", {"where": where} if where else {})]
    if media and re.search(r"(паспорт трек|(какая|какой|какие|что за|узнай|определи|скажи)[^.?]{0,20}"
                           r"(тональност|темп\b|bpm|бпм|аккорд))", text) \
            and not re.search(r"(ноты|проанализ|разбор|разбери|метроном)", text):
        return [("track_card", {})]
    if media and re.search(r" (обреж|вырежь|вырежи|порежь|нарежь|обрезать|вырезать)", text) and not _trim_args(text) \
            and not re.search(r"(голос|вокал|фон\b|сожми|конверт|переведи|тишин|ноты|склей)", text):
        return [("trim_card", {})]
    pictures = [p for p in files if os.path.splitext(p)[1].lower() in PHOTO]
    if pictures and any(p.lower().endswith(".pdf") for p in files) and re.search(r"(подпиши|поставь подпись|поставь печать)", text):
        return [("pdf_stamp", {"image": True})]
    if pictures and re.search(r"слайд[- ]?шоу", text):
        return [("photo_show", {"action": "slideshow"})]
    if len(pictures) == 2 and re.search(r"сравни", text):
        return [("photo_show", {"action": "compare"})]
    if pictures and re.search(r"(подправ|поправ|доработ)\w*[^.]{0,20}(кист|фон\w* вручную)|разбер\w* на слои", text):
        return [("open_tool", {"tool": "cutout", "brush": True})]
    wanted = _doc_target(text, files)
    if wanted:
        return [("doc_convert", {"format": wanted})]
    scan = _scan_args(text, files)
    if scan is not None:
        return [("scan_document", scan)] if files else [("open_tool", {"tool": "scanner"})]
    link = URL.search(question)
    code = qrwords.parse(question)
    if code:
        if code.get("logo"):
            code["logo"] = next((p for p in files if os.path.splitext(p)[1].lower() in PHOTO), True)
        return [("make_qr", code)]
    if link and not files:
        url = link[0].rstrip(".,)")
        if re.search(r"\b(qr|кьюар|куар)", text):
            return [("make_qr", {"text": url})]
        rest = text.replace(link[0].lower(), " ").strip(" .,!")
        speech = _speech_chain(url, rest)
        if speech:
            return speech
        args = _link_args(rest)
        then = _after_link(rest, args["what"])
        if not then and re.search(SEQUEL, rest):
            return []
        if not rest or then or re.search(r"(скача|загруз|сохрани|download|качни|субтитр|фрагмент|выреж)", rest):
            return [("download", {"url": url, **args}), *then]
        return []
    if files and any(os.path.splitext(p)[1].lower() in PHOTO for p in files):
        picked = _adjust_args(text)
        if picked and re.search(r"(сделай|поправь|добавь|подними|убери|сделать|чтобы|пусть|стало|"
                                r"правк|цвет|фото)", text) and not re.search(
                r"(фильтр|заливк|убери (фон|объект|человека|предмет))", text):
            return [("photo_adjust", picked)]
        if re.search(r"(фильтр|как в кино|как кино|киношн|черно-бел|чб\b|ч/б|в стиле плен)", text) \
                and _filter_for(text):
            return [("photo_filter", {"filter": text.strip()})]
    if files and any(os.path.splitext(p)[1].lower() in PHOTO for p in files) and re.search(
            r"(заливк|залей\b|залить\b|закрась\w* (област|участ|фрагмент)|замажь\w* (област|участ|фрагмент)|"
            r"выдели\w* (област|участ|объект)|дорисуй\w* (област|участ|фон)|достро\w+ (област|фон))", text):
        return [("fill_photo", _fill_args(text))]
    if files and any(p.lower().endswith(AUDIO + VIDEO) for p in files) and re.search(
            r"метроном", text) and re.search(r"(темп|под|как в|по) (эт\w+|мо\w+|песн\w+|трек\w*|файл\w*)|"
                                            r"темп (песни|трека|файла)", text):
        return [("metro_song", {})]
    if not files and re.search(
            r"((выключ|вырубь|усып|перезагруз|отключ)\w*\s+(мой |этот |мне |наш )?(комп|ноут|пк|компьютер|систем)|"
            r"(комп\w*|ноут\w*|пк)\s+(выключ|усып|перезагруз)|таймер\s+(сна|выключ|отключ)|"
            r"не (дава\w+ |дай )?(компьютер\w* |компу |ноутбук\w* )?(засыпа|спать)|"
            r"(компьютер|комп|ноутбук)\w* не (спал|засыпал)|режим[а]? «?не спать)", text):
        return [("timer", _timer_args(text))]
    if not files and re.search(r"(тюнер|настро\w+ (мою |свою |эту )?(гитар|бас|укулеле|скрипк)|"
                               r"настрой\w* (струн|инструмент)|камертон|какая (это |сейчас )?нота|"
                               r"определи (мою )?нот|проверь строй)", text) \
            and not re.search(r"(открой|запусти) (инструмент|окно|тюнер)", text):
        return [("tuner", _tuner_args(text))]
    if not files and re.search(r"метроном", text) and not re.search(r"(открой|запусти) (инструмент|окно)|открой метроном", text):
        return [("metronome", _metro_args(text))]
    if re.search(r"(запи[сш]\w* (мой |весь |этот )?экран|запи[сш]\w* (мне )?(это |вот это )?окно|сними (мой |весь )?экран|скринкаст|"
                               r"начни запись экрана)", text) \
            and not re.search(r"(открой|запусти) ", text):
        return [("record_screen", _record_args(text))]
    if not files and re.search(r"(что (занимает|съедает|жрёт|жрет) (место|диск|память)|чем забит\w*|"
                               r"куда (делось|пропало|ушло) (место|память)|сколько (места|памяти) (занято|занима))",
                               text):
        return [("disk_usage", _disk_args(text))]
    found = _rules(text, files)
    if found:
        return found
    for tool, pattern in OPENERS:
        if re.search(pattern, text) and re.search(r"(открой|запусти|включи|начни|запиши|отправ|покажи)", text):
            return [("open_tool", {"tool": tool})]
    named = re.match(r"\s*(?:открой|запусти)\s+(?:мне\s+)?(.+?)[\s.!]*$", question, re.I)
    if named:
        wanted = named[1].lower()
        for tool, title in PLACES.items():
            if wanted in (title.lower(), title.lower().replace("lovi ", "")):
                return [("open_tool", {"tool": tool})]
    return []
