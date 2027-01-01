"""Экзамен LOVI AI: просьбы так, как их пишут люди, и что из них должно получиться.

Строка: «просьба | файлы | действия». Файлы: a песня, v видео, p фото, d PDF, w Word, x Excel, z архив,
c макет CorelDRAW, буква дважды — два файла, «-» — без файлов. Несколько действий через «/» —
подходит любое; «нет» — запускать ничего нельзя, это разговор.

TUNE можно смотреть, когда правишь правила и примеры. CONTROL — контрольная: по ней только мерить.
Добавляй сюда живые фразы, которые LOVI AI понял неправильно."""

TUNE = """
покажи мои сценарии | | hotkey
какие у меня сценарии? | | hotkey
что заперто? | | switch
покажи запертые папки | | switch
запри мои папки | | switch
включи qwerty | | switch
отключи dock | | switch
убери виджеты | | switch
останови clicker | | switch
выключи визор пожалуйста | | switch
а теперь выключи qwerty | | switch
бро включи виджеты | | switch
открой локер | | open_tool
открой dock | | open_tool
открой кликер | | open_tool
выключи qwerty | | switch
выключи visor | | switch
выключи локер | | switch
выключи dock | | switch
выключи виджеты | | switch
выключи кликер | | switch
запусти clicker | | switch
включи визор | | switch
спрячь виджеты | | switch
запри всё | | switch
что сейчас включено? | | switch
открой визор | | open_tool
выключи компьютер через час | | timer
хочу чтобы голос звучал громче | a | sound/clean_voice
слишком тихо, подними | a | sound/clean_voice
мне бы на тон ниже спеть | a | voice_style
нужны ноты этой песни | a | piano_notes
почисти запись от шума | a | clean_voice
хочу спеть под неё, дай минус | a | remove_voice
ускорь в полтора раза | a | sound
в какой она тональности? | a | track_card/analyze_audio
что тут говорят? | a | transcribe
оставь только первые 30 секунд | v | trim
нужна вертикалка для рилса | v | video_edit
не лезет в почту, макс 25 мегабайт | v | compress
вытащи звук | v | convert
сделай гифку | v | convert
убери звук | v | video_edit
видео лежит на боку | v | video_edit
мне бы без фона | p | remove_background
фото мутное, спаси | p | upscale
убери провод сверху | p | erase_object
сделай потеплее | p | photo_adjust
под плоттер в кривые | p | vectorize
преврати в png | p | convert
в плёночном стиле | p | photo_filter
разбей по страницам | d | pdf_split
поставь пароль 123 | d | pdf_password
сделай картинками | d | convert/pdf_pages
второй лист вверх ногами, исправь | d | pdf_rotate
добавь надпись ОБРАЗЕЦ | d | pdf_stamp/pdf_marks
сделай из него ворд | d | doc_convert/pdf_ocr/convert
распознай скан | d | pdf_ocr
убери паузы между фразами | a | clean_voice
сделай как по радио | a | voice_style
пусть звучит как из телефона | a | voice_style
вытащи только голос | a | remove_voice
нужна акапелла | a | remove_voice
сколько ударов в минуту | a | track_card/analyze_audio
разбери по аккордам | a | analyze_audio/track_card
обрежь тишину в начале | a | sound
сделай плавное затухание в конце | a | sound
переведи в wav | a | convert
текст песни выпиши | a | transcribe
расшифруй интервью в ворд | a | transcribe
вырежи с 10 по 25 секунду | a | trim
отрежь хвост после третьей минуты | a | trim
включи метроном под эту песню | a | metro_song
поставь послушать | a | play_music
сделай полегче, не отправляется | a | compress
голос глубже сделай | a | voice_style
замедли немного | a | sound
выровняй громкость под ютуб | a | clean_voice/sound
порежь видос | v | trim_card/trim
сожми до 16 мб для ватсапа | v | compress
переверни на 90 | v | video_edit
сделай квадратным | v | video_edit
расшифруй что говорят | v | transcribe
субтитры из видео сделай | v | transcribe
в mp4 перегони | v | convert
мне нужен только звук отсюда | v | convert
убери шум ветра | v | clean_voice/sound
слишком длинное, оставь первые 15 секунд | v | trim
склей по порядку | vv | video_edit
объедини в один ролик | vv | video_edit
вырежи человека | p | remove_background/erase_object
нужна прозрачность вместо фона | p | remove_background
поставь белый фон | p | remove_background
увеличь в 4 раза | p | upscale
повысь качество | p | upscale
для баннера маловато пикселей | p | upscale
сотри надпись | p | erase_object
убери прохожего сзади | p | erase_object
сделай чб | p | photo_filter/photo_adjust
поярче и контрастнее | p | photo_adjust
тени подними | p | photo_adjust
как в кино | p | photo_filter
переведи логотип в svg | p | vectorize
весит много, уменьши | p | compress
собери в один пдф | pp | convert/pdf_join
сравни их | pp | photo_show
покажи слайдшоу | pp | photo_show
что здесь написано | p | pdf_ocr/transcribe
нужен jpg | p | convert
сделай эскиз в вебп | p | convert
соедини их вместе | dd | pdf_join
склей договор и приложение | dd | pdf_join
достань 3 страницу | d | pdf_split
выкинь последний лист | d | pdf_pages
поменяй страницы местами | d | pdf_pages
пронумеруй листы | d | pdf_marks
поставь водяной знак черновик | d | pdf_marks/pdf_stamp
сними пароль | d | pdf_password
сожми для почты | d | compress
прочитай вслух | d | read_aloud
листы в картинки | d | convert
подпиши внизу Бгашев | d | pdf_stamp
переверни страницы | d | pdf_rotate
в экселе посчитай сумму столбца | x | edit_document
добавь строку итого | x | edit_document
в csv | x | doc_convert
исправь ошибки в тексте | w | edit_document
замени ООО на ТОО | w | edit_document
в пдф переведи | w | doc_convert
распакуй | z | unpack
что внутри, достань | z | unpack
заархивируй всё это | pp | pack
сложи в зип с паролем | d | pack
вектор достань | c | cdr_export
сохрани макет в pdf | c | cdr_export
выключи комп через час | - | timer
не давай ноуту засыпать | - | timer
включи метроном на 120 | - | metronome
настрой гитару | - | tuner
чем забит диск | - | disk_usage
найди одинаковые файлы | - | disk_usage
сделай qr на сайт lovi.voob.kz | - | make_qr
запиши экран | - | record_screen
включи тёмную тему | - | app_settings
как сделать минусовку? | - | нет
чем отличается mp3 от wav | - | нет
привет | - | нет
"""

CONTROL = """
сделай погромче пожалуйста | a | sound/clean_voice
звук еле слышно | a | sound/clean_voice
подними на два полутона | a | voice_style
дай партию для пианино | a | piano_notes
шипит на фоне, убери | a | clean_voice/sound
караоке хочу | a | remove_voice
оставь музыку без слов | a | remove_voice
какой темп? | a | track_card/analyze_audio
помедленнее процентов на 20 | a | sound
о чём запись, выпиши текст | a | transcribe
нужен рингтон на 30 секунд с припева | a | trim/trim_card
отрежь первые 5 секунд | a | trim
переделай под айфон в m4a | a | convert
хочу эффект большого зала | a | voice_style
сделай моно | a | sound
голос как у робота | a | voice_style
какие там аккорды | a | track_card/analyze_audio
файл здоровый, уменьши | a | compress
обрежь начало | v | trim/trim_card
хочу в сторис выложить, подгони | v | video_edit
вес бы поменьше | v | compress
без звука нужно | v | video_edit
анимацию для чата из этого | v | convert
картинка перевёрнута | v | video_edit
выдерни музыку из ролика | v | convert
телефон не открывает, нужен mp4 | v | convert
напиши что сказано в видео | v | transcribe
сделай из двух одно | vv | video_edit
соедини клипы | vv | video_edit
вырежи товар на белом | p | remove_background
задний план не нужен | p | remove_background
убери лишнего человека справа | p | erase_object
сотри водяной знак | p | erase_object
расплывчато, сделай чётче | p | upscale
нужен размер побольше без потери качества | p | upscale
холодновато, добавь тепла | p | photo_adjust
слишком темно | p | photo_adjust
цвета посочнее | p | photo_adjust
состарь как на плёнку | p | photo_filter
сделай вектор для резки | p | vectorize
контур в свг | p | vectorize
сайт не принимает, тяжёлая | p | compress
сохрани в webp | p | convert
из этих фоток один pdf | pp | convert/pdf_join
до и после покажи | pp | photo_show
вытащи страницы 2-4 | d | pdf_split
раздели на отдельные файлы | d | pdf_split
удали пустую страницу 5 | d | pdf_pages
листы лежат боком | d | pdf_rotate
объедини файлы | dd | pdf_join
закрой паролем qwerty | d | pdf_password
нужны номера страниц | d | pdf_marks
это скан, нужен нормальный текст | d | pdf_ocr
каждый лист отдельной картинкой | d | convert
озвучь документ | d | read_aloud
впиши дату внизу первой страницы | d | pdf_stamp
большой, на почту не лезет | d | compress
из таблицы сделай пдф | x | doc_convert
поменяй цену в третьей строке на 500 | x | edit_document
поправь запятые | w | edit_document
сделай пдфкой | w | doc_convert
открой архив и вытащи файлы | z | unpack
упакуй в один файл | pp | pack
всё в архив | dd | pack
экспортни в пдф | c | cdr_export
усыпи компьютер через 40 минут | - | timer
перезагрузи пк в полночь | - | timer
метроном 90 на три четверти | - | metronome
проверь строй у гитары | - | tuner
куда делось место на диске | - | disk_usage
кьюар на инстаграм instagram.com/voob | - | make_qr
сделай запись экрана со звуком | - | record_screen
поставь светлую тему | - | app_settings
включи диктовку | - | dictation
перекинь с телефона файлы | - | to_phone
какой формат лучше для печати? | - | нет
почему mp3 хуже wav? | - | нет
спасибо, всё супер | - | нет
зачем нужен водяной знак? | d | нет
"""

CHAT = """
не то | | нет
что ты не так понял? | | нет
как выключить qwerty? | | нет
почему не включается визор? | | нет
локер это что такое? | | нет
у меня упал dock, почему? | | нет
выключи свет |
найди музыку для ролика |
добавь музыку к видео | va
сделай скриншот |
отличный трек получился | a
мне нравится этот голос | a
какая классная гитара | a
что скажешь про эту песню? | a
не то | a
нет, другое | p
красивое фото | p
какие цвета сюда подойдут | p
что не так с этим макетом | p
придумай подпись к фото | p
напиши текст для рилса про это видео | v
придумай название ролику | v
о чём этот документ | d
перескажи | d
сколько тут страниц | d
переведи на казахский | d
придумай слоган для маникюра | -
напиши сценарий радиоролика | -
какой у меня диск нужен для монтажа | -
расскажи про метроном | -
напиши пост про тёмную тему | -
компьютер тормозит | -
телефон сел | -
слишком сильно | p
громче не надо | a
не убирай фон | p
верни как было | p
классно вышло, спасибо | v
кто поёт? | a
что посоветуешь сделать с громкостью | a
можно ли это печатать на баннере? | p
"""

FILES = {"a": ".mp3", "v": ".mp4", "p": ".jpg", "d": ".pdf", "w": ".docx", "x": ".xlsx",
         "z": ".zip", "c": ".cdr"}


def rows(text):
    """[(просьба, файлы, {действия})]"""
    made = []
    for line in text.strip().splitlines():
        ask, kinds, want = (part.strip() for part in (line + "| нет").split("|")[:3])
        files = [f"/x/файл{n}{FILES[k]}" for n, k in enumerate(kinds) if k in FILES]
        made.append((ask, files, set() if want == "нет" else set(want.split("/"))))
    return made
