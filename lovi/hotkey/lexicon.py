"""Свой словарь поверх больших: города, имена, бренды, техника, дизайн, музыка, современная речь. Русский и английский.

Эти слова настоящие: их не правят как опечатку и не переворачивают, а набранные не той раскладкой узнают. Частоту им даём скромную
(HERE): длинное слово починится, а короткое из списка само правку не вызовет. Сленг, который трогать нельзя совсем, живёт в slang.py."""
import functools

from .slang import _man, _such, _verb, _woman

HERE = 3.0                          # «частота» нашего слова, если большие словари знают его хуже или не знают

# --- русский: склоняем как мужские (Павлодар, Павлодара…) ---
RU_MEN = """screencast offboarding navbar denoise rotoscope brandbook styleguide cropmark webhook bugfix rebase павлодар экибастуз темиртау семей туркестан кокшетау талдыкорган актобе актау атырау уральск петропавловск костанай жезказган балхаш риддер
байконур конаев косшы сатпаев аксай аркалык лисаковск зайсан шаульдер щучинск степногорск кентау арысь жаркент сарань шахтинск
павлодаррайон каратау текели есик каскелен талгар
влад владислав алишер ерлан нурлан данияр дамир эльдар ринат рустем темирлан даулет ерасыл бауржан асхат санжар алихан
ернар ерасыл досжан жанибек мади мирас нурасыл рамазан ислам имран арсен мирон демьян савелий платон елисей прохор захар тихон
токаев искаков треппинг оверпринт цветоделение глеб матвей тимофей арсений артём артем кирилл даниил данил максим марк лев роман руслан ильдар арман ильяс айдар айбек азамат аскар асхат бауыржан берик болат ержан ерболат жандос ильдар куаныш марат мурат нуржан нурсултан
олжас рустам санжар серик талгат тимур чингиз санёк димон колян толян вован стасик костян макс илюха
озон каспи халык билайн кселл алтел яндекс сбер тинькофф вайлдберриз алиэкспресс спотифай шазам дискорд мидджорни дипсик копилот перплексити вацап телеграм инстаграм тикток ютуб
ситилайт пилон лайтбокс штендер ролл-ап роллап пресс-волл прессволл шоурум лонгрид лид-магнит кикшеринг каршеринг кэшбэк маркетплейс промокод лукбук фотобук
мокап референс мудборд брендбук гайдлайн лайнап сетлист лайв опенэйр квиз квест
биткрашер сайдчейн пэд арпеджиатор секвенсор сэмплер синт вокодер питч автотюн мастеринг даунмикс
 эквайринг мерчант эмбосс конгрев тампопечать кашировщик ламинатор плоттер термопресс
вайбкодинг промптинг файнтюнинг эмбеддинг инференс датасет чатбот нейросервис
билборд ситиборд призматрон медиафасад брандмауэр аплайт штакетник постерок стикерок стикерпак роллерок баннер лейбл ярлычок
оракал самоклей композит поликарбонат пенокартон пенопласт вспененный холст люверс дюбель саморез акрил оргстекло дибонд
плоттер резак биговщик фальцовщик термоклей переплёт переплет скрапбукинг брелок значок магнитик календарик буклетик
трекинг кернинг интерлиньяж градиент пантон растр вектор слой пресет плагин фильтр мокапчик исходник макет артборд
креатив креативчик лендинг оффер прелендинг квиз лидогенератор копирайтинг нейминг ребрендинг редизайн апсейл
саундтрек саунддизайн джингл аудиоролик видеоролик хронометраж таймкод футаж переход рендер прокси битрейт кодек кадр
эквалайзер компрессор лимитер ревербератор дилей дисторшн хорус фленжер фейзер гейт деэссер клиппинг даблтрек эдлиб
квантайз сэмплинг семплинг трек бит луп пресет микшер пульт конденсатор поп-фильтр аудиоинтерфейс метроном камертон
ротоскоп кеинг кейинг цветокор грейдинг стабилизатор софтбокс хромакей суфлёр суфлер гимбал квадрокоптер
смартфон ноутбук монитор роутер пауэрбанк моноблок видеокарта процессор кулер термопаста флешка переходник хаб
свитшот худи шоппер мерч бомбер оверсайз лонгслив джоггер
лагман куырдак бешбармак баурсак курт кумыс шубат донер шаурма фалафель рамен бабл-ти
коворкинг митап воркшоп вебинар интенсив челлендж лайфхак гивевей коллаб анбоксинг
скрипт эндпоинт репозиторий коммит пулреквест деплой фреймворк фронтенд бэкенд кэш лог баг фикс релиз апдейт лаунчер виджет установщик""".split()
# --- русский: склоняем как женские (Астана, Астаны…) ---
RU_WOMEN = """астана караганда алма-ата балхашка жанаозенка
 мадина дана диана айжана айнура асема гульнара гульмира динара жанара жанна камила карина меруерт сабина самал томирис
настюха танюшка юлька ленка светка маринка катюха
нейронка минусовка фонограмма аранжировка верстальщица дизайнерка маникюрша
листовка плоттерка этикетка бирка визитка открытка наклейка табличка вывеска плашка подложка обтравка кашировка ламинация гравировка сублимация шелкография пленка плёнка самоклейка люверса
фреза фреска кутикула
визитка флаерка афиша брошюра листовка растяжка перетяжка штендерка футболка кружка ручка папка
вырубка биговка фальцовка перфорация тиснение шелкуха термопечать флексография офсетка цифровка порезка сборка
раскадровка озвучка сведёнка сводка дорожка педалька гарнитура петличка звуковуха колонка наушник
самса манты шурпа
нейросетка нейросеть промоакция рассылка подписка посадочная заставка перебивка обложка превьюшка
база выгрузка загрузка прошивка обнова обновка ссылка кнопка иконка галочка вкладка плашка менюшка""".split()
# прилагательные: павлодарский, павлодарская…
RU_SUCH = """павлодарский экибастузский астанинский алматинский карагандинский семейский шымкентский костанайский актюбинский атырауский кокшетауский талдыкорганский петропавловский уральский
нейросетевой маркетплейсный плоттерный широкоформатный интерьерный самоклеящийся люверсный""".split()
# глаголы: промптить, промптил…
RU_DO = """промптить вайбкодить таргетить задеплоить пофиксить затестить отрендерить накреативить ретушить отретушить кадрировать откадрировать вектеризовать векторизовать затрейсить
скрапить спарсить закоммитить запушить смержить захардкодить отдебажить отрефакторить залогировать кешировать кэшировать
сверстать переверстать заламинировать скадрировать отмасштабировать замиксовать отмастерить засемплить перезалить залайкать расшерить""".split()
# как есть: не склоняются или склоняются по-своему
RU_AS_IS = """алматы шымкент тараз аксу орал оскемен өскемен астане бурабай боровое чимбулак медеу баянаул
бгашев бгашева бгашеву бгашевы влада владу владом владик владика владику вадимович вадимовна
айгерим асель алия айдана аружан салтанат назгуль инкар
димаш алихан ерасыл нурали алдияр амир амина айша медина раяна
айгуль жулдыз гаухар акбота балжан дильназ аяна мияна сымбат толкын эльмира эльвира алсу акмарал айнур нургуль
лови вуб коворк корелдро корела фотошопе премьере айбиэс онлайн офлайн оффлайн
иртыш ертис ертіс
кэшбэк кешбэк кэшбэка кэшбэке кэшбэком промокод
шедевриально минималка минималку минималки нищеброд жиробас
флаерок флаерка флаерки баннерок баннерочек баннерка баннерки макетик макетика дизайнерка кнопочка плашечка бирочка этикеточка визиточка листовочка
инфографика инфографику инфографики инфографикой айдентика айдентику айдентики айдентикой леттеринг леттеринга леттеринге
лофай фонк бумбэп синтвейв гиперпоп дрилл грайм брейкбит эмбиент даунтемпо тайп-бит
рилс рилса рилсе рилсы рилсов рилсам шортс сторис""".split()

# --- английский. Заглавные там, где так пишет сам владелец: набранное не той раскладкой вернётся с ними же ---
EN = """corel coreldraw Pavlodar Astana Almaty Shymkent Karaganda Aktau Atyrau Aktobe Kostanay Ekibastuz Semey Taraz Oskemen Kokshetau Taldykorgan Turkistan Temirtau Irtysh Ertis Kazakhstan Kazakh
Bishkek Tashkent Samarkand Tbilisi Batumi Yerevan Baku Dubai Antalya Istanbul Phuket Pattaya Bali Ljubljana Reykjavik Kyiv Lviv Minsk Novosibirsk Omsk Yekaterinburg Kazan Sochi
Vlad Vladislav Bgashev Aigerim Daniyar Nurlan Yerlan Arman Aidar Aibek Askar Dauren Zhanna Madina Asel Aruzhan Inkar Dimash Alikhan Sergei Dmitry Ksenia Siobhan Aaliyah
Figma FigJam CorelDRAW Photoshop Illustrator InDesign Lightroom Premiere AfterEffects DaVinci CapCut Blender Cinema4D Procreate Affinity Inkscape Krita Canva Behance Dribbble Pinterest
Ableton Cubase Nuendo FLStudio Reaper Audacity Ozone Kontakt Serum Vital Nexus Omnisphere Waves FabFilter iZotope Melodyne Splice Landr SoundCloud Bandcamp DistroKid
YouTube TikTok Instagram Telegram WhatsApp Viber Discord Twitch Reddit Threads LinkedIn Snapchat WeChat Spotify Shazam Netflix Kinopoisk Yandex VKontakte
Notion Trello Asana Slack Zoom Jira Miro Obsidian Evernote Dropbox OneDrive iCloud
GitHub GitLab Bitbucket Supabase Firebase Vercel Netlify Cloudflare Heroku Render Kubernetes Docker nginx Apache PostgreSQL MySQL SQLite MongoDB Redis
Python PySide PyQt FastAPI Django Flask NumPy pandas pytest pip webpack Vite React Vue Svelte Angular TypeScript JavaScript Kotlin Swift Golang Rust Flutter Electron Tauri Qt Node npm
ChatGPT OpenAI Anthropic Claude Gemini Midjourney DeepSeek Copilot Perplexity Qwen Llama Mistral Grok Whisper Suno Udio Runway Kling Sora Veo ElevenLabs HeyGen Flux Krea Ideogram Leonardo
localhost stdout stderr frontend backend fullstack devops changelog readme dataset chatbot plugin addon popup dropdown checkbox tooltip
Behringer Focusrite Scarlett Yamaha Korg Casio Kawai Steinway Shure Rode Sennheiser AKG Sony JBL Marshall Zoom Tascam
Envato Freepik Shutterstock Unsplash Pexels Artlist Motionarray Epidemic Audiojungle Videohive Placeit
AnyDesk TeamViewer WinRAR qBittorrent OBS Streamlabs Handbrake FFmpeg VLC Winamp AIMP Foobar Audition Audacity
Punto Switcher Chrome Firefox Safari Opera Edge Brave Windows Ubuntu Android
Xiaomi Huawei Honor Samsung Lenovo Asus Acer Dell Logitech Razer Nvidia Radeon Ryzen Snapdragon MediaTek AirPods iPad iPhone iMac MacBook iOS macOS iPadOS PlayStation Xbox Nintendo GoPro
Mimaki Roland Epson Canon Nikon Fujifilm Oracal Orajet Pantone Wacom
Kaspi Halyk Wildberries Ozon AliExpress Aliexpress Temu Avito Kolesa Krisha
rizz sus yeet gyat delulu skibidi mewing sigma ghosting stan simp yolo fomo lmao rofl ngl gg wp afk
bro bruh dude vibe cringe crush hype cozy lowkey highkey slay bestie selfie emoji meme hashtag livestream podcast reels shorts stories unboxing giveaway collab crossfade
hoodie merch sneakers outfit oversize streetwear
lofi phonk synthwave vaporwave hyperpop boombap trap drill grime breakbeat ambient techno mixdown mastering sidechain reverb chorus flanger phaser vocoder autotune arpeggiator sequencer sampler synth bassline drumkit preset
kerning tracking leading ligature glyph serif sans vector raster bleed dieline mockup moodboard wireframe gradient bokeh upscale inpaint outpaint retouch keyframe timecode lightbox rollup signage
manicure pedicure gelpolish cuticle nailart LOVI VOOB""".split()


def _soft(word):
    """Юля, Настя, Алия."""
    if word.endswith("ия"):
        return [word[:-1] + e for e in ("я", "и", "ю", "ей", "ею")]
    return [word[:-1] + e for e in ("я", "и", "е", "ю", "ей", "ею", "ям", "ями", "ях", "ь")]


# современные рабочие слова: в больших словарях их нет или есть не во всех падежах
RU_NEW_MEN = """пресейл ретаргет лидген оффбординг онбординг бэклог таймлайн роадмап гайдбук баннерорезчик тайпсеттер принтшоп копицентр лайтпостер видеоборд промостенд тейбл-тент воблер шелфтокер хенгер топпер ценникодержатель ланъярд автокликер ремастер даунгрейд фулскрин кейлоггер фаервол дэшборд сайдбар тамбнейл вотермарк апскейлер денойзер ротоскопинг липсинк войсовер саундбар маркап кэшфлоу охватник шэдоубан репостер админчик термотрансфер ризография кастомизация таргетолог маркетолог инстаграмщик тиктокер ютубер блогер стример инфлюенсер копирайтер фрилансер монтажер моушн-дизайнер веб-дизайнер контентмейкер рилсмейкер сторисмейкер
мерчендайзер байер промоутер баннер биллборд лайтбокс ситиборд штендер прайс-лист чек-лист плейлист подкаст клип сниппет тизер трейлер превью бриф дедлайн апдейт релиз патч билд
скриншот скринкаст стикер эмодзи аккаунт контент репост лайк фолловер охват прогрев автопостинг маркетплейс кешбэк промокод вебсайт плагин интерфейс функционал виджет тултип
дашборд трекер таймер лаунчер инсталлятор апскейл рендер мокап шрифт градиент пресет футаж саундтрек ремикс мэшап семпл вокал бэк-вокал дубль автотюн"""
RU_NEW_WOMEN = "блогерша вовлеченка амбассадорка нарезка озвучка раскадровка цветокоррекшка рассылка воронка подписка доставка предоплата рассрочка накрутка прокачка сборка верстка отрисовка визитка листовка наклейка вывеска растяжка"
RU_SIGN = "нейросеть узнаваемость кликабельность окупаемость посещаемость вовлеченность читаемость контрастность прозрачность резкость"     # «сеть»: сеть, сети, сетью

RU_SOFT = "настя катя юля оля таня даша саша паша женя лёша лёха серёга серёжа кирюха алия динария асия".split()


@functools.lru_cache(maxsize=1)
def ru():
    """Все формы, с «ё» и без неё."""
    made = set(RU_AS_IS)
    for group, grow in ((RU_MEN, _man), (RU_WOMEN, _woman), (RU_DO, _verb), (RU_SUCH, _such)):
        for word in group:
            made.update(grow(word))
    for words, grow in ((RU_NEW_MEN, _man), (RU_NEW_WOMEN, _woman)):
        for word in words.split():
            made.update(grow(word))
    for word in RU_SIGN.split():
        made.update(word[:-1] + e for e in ("ь", "и", "ью", "ей", "ям", "ями", "ях"))
    for word in RU_SOFT:
        made.update(_soft(word) if word.endswith("я") else _woman(word))
    return frozenset(w for one in made if len(one) > 2 for w in (one, one.replace("ё", "е")))


@functools.lru_cache(maxsize=1)
def en():
    return frozenset(w.lower() for w in EN)


@functools.lru_cache(maxsize=1)
def cased():
    """Как владелец пишет своё имя: «youtube» → «YouTube». Только там, где заглавная стоит внутри слова: такое само не напишешь."""
    return frozenset(w for w in EN if any(c.isupper() for c in w[1:]) and not w.isupper())
