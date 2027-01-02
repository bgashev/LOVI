"""Проект видеоредактора: дорожки, клипы, маркеры, правки и отмена.

Здесь нет ни Qt, ни FFmpeg. Исходные файлы не трогаются: клип только помнит,
какой кусок файла показывать и где он стоит на ленте. Все времена кратны кадру,
поэтому после сотни разрезов не набегают щели в тысячные доли секунды."""
import copy
import json
import os
from dataclasses import asdict, dataclass, field, fields, replace
from . import grade, matte
from . import ramp as curve

FPS = 30                       # частота нового проекта, если не выбрана другая
RATES = (24, 25, 30, 50, 60)   # кадров в секунду; у всех кадр — целое число долей по 1/600 с
SOUNDS = (44100, 48000)        # частота звука в готовом файле
BACKS = {"black": "#000000", "graphite": "#1B1917", "white": "#FFFFFF"}   # фон там, где клип не закрывает кадр
TICK = 600
SIDE_MIN, SIDE_MAX = 64, 7680      # свой размер кадра: стороны в этих пределах и чётные (иначе MP4 не соберётся)


def own_size(key):
    """«1920x540» → (1920, 540); не свой размер → None."""
    wide, sep, high = str(key).partition("x")
    if not (sep and wide.isdigit() and high.isdigit()):
        return None
    size = int(wide), int(high)
    return size if all(SIDE_MIN <= v <= SIDE_MAX and not v % 2 for v in size) else None


def own_key(wide, high):
    wide, high = (max(SIDE_MIN, min(SIDE_MAX, int(v))) // 2 * 2 for v in (wide, high))
    return f"{wide}x{high}"


class Formats(dict):
    """Готовые форматы по именам, а свой размер читается из самого ключа."""

    def __missing__(self, key):
        size = own_size(key)
        if size is None:
            raise KeyError(key)
        return size

    def __contains__(self, key):
        return super().__contains__(key) or own_size(key) is not None


FORMATS = Formats({"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "led": (1280, 720)})
TRACKS = ("text2", "text", "over2", "over", "main", "sound", "sound2")  # сверху вниз, как на экране
LAYERS = ("over", "over2", "text", "text2")                               # что поверх главной дорожки, снизу вверх
SPEEDS = (.25, .5, .75, 1.0, 1.25, 1.5, 2.0, 4.0)
STILL = 4.0       # сколько секунд стоит картинка, пока её не растянули
LEAST = 3 / FPS   # короче трёх кадров клип не делаем
VERSION = 1
POSE = ("x", "y", "scale", "opacity")    # что умеют ключевые кадры
CROP = ("crop_l", "crop_t", "crop_r", "crop_b")
CROP_MOST = .9                           # столько долей стороны можно отрезать с двух краёв разом
FLAGS = ("mute", "hide", "lock")         # без звука, скрыта, заперта
TWIN = {"over": "over2", "over2": "over", "text": "text2", "text2": "text", "sound": "sound2", "sound2": "sound"}
FILLERS = {"э", "эм", "ээ", "эээ", "мм", "ммм", "хм", "ам", "um", "uh", "erm", "uhm", "hmm", "әә", "әм"}


def q(seconds, step=TICK):
    """Время на общей сетке 1/600 с; step=частота — округлить до кадра."""
    return round(round(float(seconds) * step) / step, 6)


def sort(track):
    """Вид дорожки: у титров, вставок и звука их по две."""
    return track.rstrip("2")


def accepts(track, kind):
    track = sort(track)
    if track == "text":
        return kind == "text"
    return kind == "audio" if track == "sound" else kind in ("video", "image") or kind == "adjust" and track == "over"


EDGES = ".,!?…:;–—-«»\"'()"


def core(word):
    """Слово без знаков вокруг и без разницы в регистре: по нему ищем такие же."""
    return word.strip(EDGES).lower()


def swap(token, new):
    """Поставить новое слово вместо старого, сохранив знаки вокруг и большую букву."""
    new = new.strip().strip(EDGES)
    old = token.strip(EDGES)
    if not old or not new:
        return token
    head = token[:token.index(old)]
    tail = token[len(head) + len(old):]
    if old[:1].isupper() and new[:1].islower():
        new = new[:1].upper() + new[1:]
    return head + new + tail


@dataclass
class Clip:
    id: int
    track: str
    path: str
    kind: str               # video, image, audio, text (надпись, нарисованная в PNG)
    start: float            # где стоит на ленте
    dur: float              # сколько идёт на ленте
    src: float = 0.0        # с какой секунды файла
    length: float = 0.0     # длина файла (у картинки 0: тянется сколько угодно)
    width: int = 0
    height: int = 0
    sound: bool = False     # есть ли в файле звук
    hdr: str = ""           # передаточная функция HDR-съёмки, если есть
    volume: float = 1.0
    fade_in: float = 0.0
    fade_out: float = 0.0
    scale: float = 1.0
    x: float = 0.0          # сдвиг центра в долях кадра
    y: float = 0.0
    fill: bool = False      # False: вписать целиком, True: заполнить кадр
    speed: float = 1.0
    rotate: int = 0         # 0, 90, 180, 270 по часовой
    mirror: bool = False
    steady: bool = False    # убирать дрожание камеры (в готовом ролике)
    denoise: float = 0.0    # насколько убирать шум из звука (0…1), в готовом ролике
    rev: dict = field(default_factory=dict)  # клип идёт задом наперёд: {path, src, span, length, hdr} оригинала
    anim_in: str = ""       # как появляется (anim.KEYS) и за сколько секунд
    anim_in_dur: float = .6
    anim_out: str = ""
    anim_out_dur: float = .6
    text: str = ""          # что написано в клипе-надписи
    look: dict = field(default_factory=dict)  # оформление надписи (titles.BASE)
    bright: float = 1.0     # цвет: яркость, контраст, насыщенность, теплота (−1…1)
    contrast: float = 1.0
    sat: float = 1.0
    warm: float = 0.0
    grade: dict = field(default_factory=dict)  # цветовая студия (grade.py): Log, колёса, кривые, LUT
    motion: str = ""        # движение внутри кадра и эффект картинки (motion.py)
    fx: str = ""
    fx_power: float = 1.0   # сила стиля из раздела «Эффекты» (fx.py)
    join: str = ""          # переход с прошлого клипа главной дорожки (anim.KEYS) и сколько секунд
    join_dur: float = .5
    opacity: float = 1.0
    blend: str = ""         # режим смешивания наложения с тем, что под ним (BLENDS)
    loud: bool = False      # выровнять громкость до привычной для соцсетей
    voice: bool = False     # сделать речь разборчивее
    fxv: str = ""           # эффект голоса (VOICES)
    ramp: dict = field(default_factory=dict)  # кривая скорости: {path, src, span, length, hdr, points} оригинала
    crop_l: float = 0.0     # сколько отрезано от краёв кадра, в долях стороны (после поворота и отражения)
    crop_t: float = 0.0
    crop_r: float = 0.0
    crop_b: float = 0.0
    keys: list = field(default_factory=list)  # ключевые кадры [[метка, x, y, масштаб, прозрачность]], по метке
    key: dict = field(default_factory=dict)   # хромакей (matte.py): {color, amount, soft, spill}
    mask: dict = field(default_factory=dict)  # маска (matte.py): {shape, x, y, w, h, soft, invert}
    vkeys: list = field(default_factory=list)  # ключи громкости [[метка, громкость]], по метке
    lead: float = 0.0       # для картинок и титров: сдвиг меток, когда клип режут слева (у видео это делает src)

    # --- ключевые кадры ----------------------------------------------------------
    # Метка — место в самом файле, а не на ленте: разрезали, подрезали или ускорили клип,
    # а движение осталось на тех же кадрах.
    def mark_at(self, t):
        return (self.lead if self.still else self.src) + (t - self.start) * self.speed

    def time_of(self, mark):
        return self.start + (mark - (self.lead if self.still else self.src)) / self.speed

    def advance(self, seconds):
        """Отрезали (или вернули) начало клипа длиной seconds по ленте."""
        if self.still:
            self.lead = q(self.lead + seconds)
        else:
            self.src = max(0.0, q(self.src + seconds * self.speed))

    def pose(self, t):
        """{x, y, scale, opacity} в момент t: без ключей это свойства клипа, с ключами — путь между ними."""
        if not self.keys:
            return {name: getattr(self, name) for name in POSE}
        mark, keys = self.mark_at(t), self.keys
        if mark <= keys[0][0]:
            return dict(zip(POSE, keys[0][1:]))
        for a, b in zip(keys, keys[1:]):
            if mark <= b[0]:
                k = (mark - a[0]) / max(1e-9, b[0] - a[0])
                k = k * k * (3 - 2 * k)                       # разгон и торможение
                return {name: a[n] + (b[n] - a[n]) * k for n, name in enumerate(POSE, 1)}
        return dict(zip(POSE, keys[-1][1:]))

    def posed(self, t):
        """Клип таким, каким он виден в момент t."""
        return replace(self, **self.pose(t)) if self.keys else self

    # --- громкость по ключам: метки те же, что у движения, но путь прямой ---
    def level(self, t):
        """Громкость клипа в момент t (без затуханий)."""
        keys = self.vkeys
        if not keys:
            return self.volume
        mark = self.mark_at(t)
        if mark <= keys[0][0]:
            return keys[0][1]
        for a, b in zip(keys, keys[1:]):
            if mark <= b[0]:
                return a[1] + (b[1] - a[1]) * (mark - a[0]) / max(1e-9, b[0] - a[0])
        return keys[-1][1]

    def vkey_near(self, t, fps=FPS):
        mark, reach = self.mark_at(t), .5 / fps * self.speed + 1e-6
        return next((key for key in self.vkeys if abs(key[0] - mark) <= reach), None)

    def set_volume(self, t, value, fps=FPS):
        """Ползунок громкости: с ключами цифра ложится в ключ под головкой."""
        if not self.vkeys:
            self.volume = value
            return
        self.set_vkey(t, fps)[1] = value

    def set_vkey(self, t, fps=FPS):
        key = self.vkey_near(t, fps)
        if key is None:
            key = [round(self.mark_at(t), 6), self.level(t)]
            self.vkeys.append(key)
            self.vkeys.sort()
        return key

    def drop_vkey(self, t, fps=FPS):
        key = self.vkey_near(t, fps)
        if key is None:
            return False
        if len(self.vkeys) == 1:                              # последний ключ: громкость остаётся такой
            self.volume = key[1]
        self.vkeys.remove(key)
        return True

    def clear_vkeys(self, t):
        self.volume, self.vkeys = self.level(t), []

    def key_near(self, t, fps=FPS):
        """Ключ, стоящий на этом кадре, или None."""
        mark, reach = self.mark_at(t), .5 / fps * self.speed + 1e-6
        return next((key for key in self.keys if abs(key[0] - mark) <= reach), None)

    def set_key(self, t, fps=FPS):
        key = self.key_near(t, fps)
        if key is None:
            now = self.pose(t)
            key = [round(self.mark_at(t), 6), *(now[name] for name in POSE)]
            self.keys.append(key)
            self.keys.sort()
        return key

    def drop_key(self, t, fps=FPS):
        key = self.key_near(t, fps)
        if key is None:
            return False
        if len(self.keys) == 1:                               # последний ключ: клип остаётся там, где стоял
            for name, value in zip(POSE, key[1:]):
                setattr(self, name, value)
        self.keys.remove(key)
        return True

    def clear_keys(self, t):
        for name, value in self.pose(t).items():
            setattr(self, name, value)
        self.keys = []

    def set_pose(self, t, name, value, fps=FPS):
        """Двинули ползунок или картинку: с ключами правка ложится в ключ под головкой."""
        if not self.keys:
            setattr(self, name, value)
        else:
            self.set_key(t, fps)[POSE.index(name) + 1] = value

    def key_times(self):
        return [t for t in (self.time_of(key[0]) for key in self.keys) if self.start - 1e-6 <= t <= self.end + 1e-6]

    @property
    def cropped(self):
        return any(getattr(self, name) > 0 for name in CROP)

    @property
    def end(self):
        return q(self.start + self.dur)

    @property
    def name(self):
        return os.path.basename(self.path) if self.path else "Коррекция"

    @property
    def tinted(self):
        """Меняли ли цвет."""
        return bool(self.grade) or (self.bright, self.contrast, self.sat, self.warm) != (1.0, 1.0, 1.0, 0.0)

    @property
    def still(self):
        return self.kind in ("image", "text", "adjust")

    def covers(self, t):
        return self.start - 1e-6 <= t < self.end - 1e-6

    def source_at(self, t):
        """Какая секунда файла видна в момент t."""
        return 0.0 if self.still else \
            self.src + min(max(t - self.start, 0), self.dur) * self.speed


def place(clip, wide, high):
    """Где на холсте лежит картинка клипа: (ширина, высота, слева, сверху).

    Одной этой функцией пользуются и предпросмотр, и экспорт: расходиться им негде."""
    sw, sh = clip.width or wide, clip.height or high
    if clip.rotate in (90, 270):
        sw, sh = sh, sw
    if clip.cropped:
        sw, sh = sw * (1 - clip.crop_l - clip.crop_r), sh * (1 - clip.crop_t - clip.crop_b)
    # надпись уже нарисована в пикселях кадра: её под кадр не растягиваем
    fit = clip.scale if clip.kind == "text" else \
        (max if clip.fill else min)(wide / sw, high / sh) * clip.scale
    w, h = max(2, round(sw * fit / 2) * 2), max(2, round(sh * fit / 2) * 2)
    return w, h, round((wide - w) / 2 + clip.x * wide), round((high - h) / 2 + clip.y * high)


# ключ, слово, режим FFmpeg, цвет «ничего не меняет»
BLENDS = (("", "Обычное", "", ""), ("screen", "Экран (светлое поверх)", "screen", "black"), ("add", "Сложение (ярче)", "addition", "black"),
          ("lighten", "Замена светлым", "lighten", "black"), ("multiply", "Умножение (тени)", "multiply", "white"),
          ("darken", "Замена тёмным", "darken", "white"), ("overlay", "Перекрытие (контраст)", "overlay", "0x808080"),
          ("softlight", "Мягкий свет", "softlight", "0x808080"))
BLEND_KEYS = tuple(row[0] for row in BLENDS)
# эффекты голоса: (ключ, слово, цепочка FFmpeg; {r} — частота ролика)
_PITCH = "asetrate={{r}}*{0},aresample={{r}},atempo={1}"
VOICES = (("", "Как есть", ""),
          ("low", "Низкий", _PITCH.format(.8, 1.25)),
          ("giant", "Великан", _PITCH.format(.66, "1.51515") + ",aecho=0.8:0.6:40:0.25,volume=1.8"),
          ("high", "Высокий", _PITCH.format(1.25, .8)),
          ("chip", "Бурундук", _PITCH.format(1.6, .625)),
          ("phone", "Телефон", "highpass=f=350,lowpass=f=3000,acompressor=threshold=0.1:ratio=4:makeup=2"),
          ("radio", "Рация", "highpass=f=500,lowpass=f=2600,acrusher=bits=8:mode=log:mix=0.6,acompressor=threshold=0.08:ratio=8:makeup=3"),
          ("echo", "Эхо", "aecho=0.8:0.75:260|520:0.4|0.2"),
          ("hall", "Зал", "aecho=0.8:0.8:43|71|113|179:0.35|0.28|0.2|0.14,volume=2"),
          ("robot", "Робот", "afftfilt=real='hypot(re,im)':imag='0':win_size=512:overlap=0.75,volume=3.5,alimiter=limit=0.9:level=disabled"),
          ("water", "Под водой", "lowpass=f=600,vibrato=f=5:d=0.4,volume=1.6"))
VOICE_KEYS = tuple(row[0] for row in VOICES)
# что переносится при «скопировать настройки»
PICTURE = ("bright", "contrast", "sat", "warm", "grade", "motion", "fx", "fx_power", "key", "mask", "mirror", "crop_l", "crop_t", "crop_r", "crop_b")
PLACE = ("scale", "x", "y")
COMMON = ("opacity", "blend", "anim_in", "anim_in_dur", "anim_out", "anim_out_dur")
SOUND = ("volume", "fade_in", "fade_out", "denoise", "loud", "voice", "fxv")


def transfer(source, target):
    """Перенести настройки с клипа на клип: только то, что подходит по виду."""
    def family(c):
        return "text" if c.kind == "text" else "made" if c.look.get("made") else "sound" if c.kind == "audio" else "adjust" if c.kind == "adjust" else "film"
    a, b, names = family(source), family(target), []
    if a != "sound" and b not in ("sound", "adjust"):
        names += COMMON
    if a == b == "film":
        names += PICTURE + PLACE
    elif a == b and a in ("text", "made"):
        names += PLACE + (("look",) if a == "text" else ())
    elif a == b == "adjust":
        names += ("bright", "contrast", "sat", "warm", "grade", "opacity")
    if (source.sound or a == "sound") and (target.sound or b == "sound"):
        names += SOUND
    for name in names:
        setattr(target, name, copy.deepcopy(getattr(source, name)))
    return bool(names)


@dataclass
class Project:
    fmt: str = "9:16"
    clips: list = field(default_factory=list)
    markers: list = field(default_factory=list)  # [секунда, подпись]
    last_id: int = 0
    speech: dict = field(default_factory=dict)   # файл → [[слово, начало, конец]] в секундах файла
    beats: dict = field(default_factory=dict)    # файл → [секунды долей]
    captions: dict = field(default_factory=dict)  # субтитры: {"on", "style", "y"}
    fps: int = FPS
    rate: int = 48000
    back: str = "black"
    tracks: dict = field(default_factory=dict)  # {дорожка: ["mute", "hide", "lock"]}
    in_point: float = None                       # отметки отрезка для экспорта
    out_point: float = None

    # --- дорожки ------------------------------------------------------------
    def flag(self, track, name):
        return name in self.tracks.get(track, ())

    def set_flag(self, track, name, on):
        flags = [f for f in FLAGS if (on if f == name else self.flag(track, f))]
        if flags:
            self.tracks[track] = flags
        else:
            self.tracks.pop(track, None)

    def locked(self, clip):
        return self.flag(clip.track, "lock")

    def fixed(self, clip):
        """Не едет следом за правками соседей: музыка и всё на запертых дорожках."""
        return self.music(clip) or self.locked(clip)

    def open_track(self, track):
        """Эта дорожка или соседняя того же вида, если эта заперта. None — класть некуда."""
        return next((name for name in (track, TWIN.get(track)) if name and not self.flag(name, "lock")), None)

    # --- отрезок для экспорта -------------------------------------------------
    def set_point(self, side, t):
        """side: "in" или "out". t=None — снять. Вторая отметка, оказавшаяся не с той стороны, снимается."""
        if t is not None:
            t = self.q(min(max(0.0, t), self.duration()))
        setattr(self, side + "_point", t)
        if self.in_point is not None and self.out_point is not None and self.out_point - self.in_point < LEAST:
            setattr(self, "out_point" if side == "in" else "in_point", None)

    def span(self):
        """(начало, конец) отрезка для экспорта или None, если отметок нет."""
        if self.in_point is None and self.out_point is None:
            return None
        total = self.duration()
        a, b = min(self.in_point or 0.0, total), min(total if self.out_point is None else self.out_point, total)
        return (a, b) if b - a >= LEAST - 1e-6 else None

    def _move_points(self, move):
        for name in ("in_point", "out_point"):
            if getattr(self, name) is not None:
                setattr(self, name, self.q(move(getattr(self, name))))

    def q(self, seconds):
        """Время, округлённое до кадра этого проекта."""
        return q(seconds, self.fps)

    def set_fps(self, fps):
        """Другая частота: стыки встают на новые кадры, соседние клипы остаются встык."""
        if fps == self.fps or fps not in RATES:
            return
        self.fps, step = fps, TICK // fps

        def snap(t):
            # сначала в целые доли: стык на полпути между кадрами округляется у обоих соседей одинаково
            return round((round(t * TICK) + step // 2) // step * step / TICK, 6)

        for clip in self.clips:
            start, end = snap(clip.start), snap(clip.start + clip.dur)
            clip.start, clip.dur = start, max(q(end - start), self.q(1 / fps))
        self.markers = [[snap(t), name] for t, name in self.markers]
        for name in ("in_point", "out_point"):
            if getattr(self, name) is not None:
                setattr(self, name, snap(getattr(self, name)))

    # --- чтение ------------------------------------------------------------
    @property
    def size(self):
        return FORMATS[self.fmt]

    def duration(self):
        return max((c.end for c in self.clips), default=0.0)

    def get(self, ident):
        return next((c for c in self.clips if c.id == ident), None)

    def on(self, track):
        return sorted((c for c in self.clips if c.track == track), key=lambda c: c.start)

    def at(self, track, t):
        return next((c for c in self.clips if c.track == track and c.covers(t)), None)

    # --- свободное место ----------------------------------------------------
    def free_start(self, track, start, dur, skip=None):
        """Ближайшее к start место, где клип длиной dur никого не накроет."""
        others = [c for c in self.on(track) if c.id != skip]
        start = self.q(max(0.0, start))
        spots = [start, 0.0]
        for c in others:
            spots += [c.end, self.q(c.start - dur)]
        fits = [s for s in spots if s >= 0 and all(
            s + dur <= c.start + 1e-6 or s >= c.end - 1e-6 for c in others)]
        return self.q(min(fits, key=lambda s: abs(s - start)))

    # --- правки -------------------------------------------------------------
    def add(self, media, track=None, at=None, src=0.0, dur=None):
        """media: словарь из media.probe. Без at клип встаёт в конец дорожки."""
        kind = media["kind"]
        track = track or {"audio": "sound", "text": "text"}.get(kind, "main")
        if not accepts(track, kind):
            raise ValueError("такой клип на эту дорожку не кладётся")
        if self.flag(track, "lock"):
            raise ValueError("дорожка заперта")
        still = kind in ("image", "text")
        length = 0.0 if still else float(media["length"])
        src = 0.0 if still else self.q(max(0.0, min(src, length - LEAST)))
        whole = STILL if still else length - src
        dur = self.q(whole if dur is None else min(dur, whole if not still else dur))
        if not still:  # округление вверх не должно вылезти за конец файла
            while src + dur > length + 1e-6 and dur > LEAST:
                dur = self.q(dur - 1 / self.fps)
        dur = max(dur, self.q(LEAST))
        end = max((c.end for c in self.on(track)), default=0.0)
        start = self.free_start(track, end if at is None else at, dur)
        self.last_id += 1
        clip = Clip(self.last_id, track, media["path"], kind, start, dur, src, length,
                    media.get("width", 0), media.get("height", 0), bool(media.get("sound")),
                    media.get("hdr", ""))
        if sort(track) == "over":
            clip.scale = .5
        self.clips.append(clip)
        return clip

    def adjust(self, t, dur=5.0):
        """Корректирующий слой: его цвет ложится на всё, что под ним. None, если дорожки заперты."""
        length = self.duration()
        dur = self.q(max(LEAST, min(dur, length - t if length - t > 1 else dur)))
        spot = self.q(max(0.0, t))
        track = next((name for name in ("over", "over2") if not self.flag(name, "lock") and self.free_start(name, spot, dur) == spot), None)
        if track is None:
            track = self.open_track("over")
            if track is None:
                return None
            spot = self.free_start(track, spot, dur)
        self.last_id += 1
        clip = Clip(self.last_id, track, "", "adjust", spot, dur)
        self.clips.append(clip)
        return clip

    def split(self, ident, t):
        """Разрезать клип в момент t. Возвращает правую половину или None."""
        clip = self.get(ident)
        t = self.q(t)
        if not clip or self.locked(clip) or t - clip.start < LEAST - 1e-6 or clip.end - t < LEAST - 1e-6:
            return None
        self.last_id += 1
        right = Clip(**asdict(clip))
        right.id, right.start, right.dur = self.last_id, t, self.q(clip.end - t)
        right.advance(t - clip.start)
        clip.dur = self.q(t - clip.start)
        right.fade_in, clip.fade_out = 0.0, 0.0
        right.anim_in, clip.anim_out, right.join = "", "", ""
        self.clips.append(right)
        return right

    # --- магнитная главная дорожка: клипы держатся вместе --------------------
    def joints(self):
        """Стыки главной дорожки вместе с началом и концом."""
        return sorted({0.0, *(c.start for c in self.on("main")), *(c.end for c in self.on("main"))})

    def music(self, clip):
        """Подложка под весь ролик: её правки речи не режут."""
        return sort(clip.track) == "sound" and clip.path not in self.speech

    def insert(self, media, t, src=0.0, dur=None):
        """Умная вставка: в ближайший к t стык, остальное раздвигается вместе с титрами и вставками."""
        at = min(self.joints(), key=lambda j: abs(j - t))
        clip = self.add(media, "main", None, src, dur)  # запертую дорожку add не примет
        self.clips.remove(clip)
        self.push(at, clip.dur)
        clip.start = at
        self.clips.append(clip)
        return clip

    def push(self, at, dur):
        for other in self.clips:
            if other.start >= at - 1e-6 and not self.fixed(other):
                other.start = self.q(other.start + dur)
        self.markers = [[self.q(m + dur) if m >= at - 1e-6 else m, n] for m, n in self.markers]
        self._move_points(lambda m: m + dur if m >= at - 1e-6 else m)

    def pack(self):
        """Убрать дыры главной дорожки. Прицепленное к клипам едет вместе с ними."""
        now = 0.0
        for clip in self.on("main"):
            gap = self.q(clip.start - now)
            if gap > .5 / self.fps:
                self.ripple(now, clip.start)
            now = self.q(clip.end if clip.start <= now + 1e-6 else now + clip.dur)

    def ripple(self, a, b):
        """Вырезать промежуток из всего, кроме музыки и запертых дорожек, и сомкнуть. Сколько секунд убрали."""
        if self.flag("main", "lock"):
            return 0.0
        a, b = self.q(max(0.0, a)), self.q(b)
        for clip in self.on("main"):                        # обрезок в пару кадров не оставляем: он стал бы дырой
            if clip.start < a < clip.start + LEAST - 1e-6:
                a = clip.start
            if clip.end - LEAST + 1e-6 < b < clip.end:
                b = clip.end
        long = self.q(b - a)
        if long < .5 / self.fps:
            return 0.0
        for clip in list(self.clips):
            if self.fixed(clip) or clip.end <= a + 1e-6:
                continue
            if clip.start >= b - 1e-6:
                clip.start = self.q(clip.start - long)
                continue
            left, right = self.q(a - clip.start), self.q(clip.end - b)
            if left >= LEAST - 1e-6 and right >= LEAST - 1e-6:
                self.last_id += 1
                other = Clip(**asdict(clip))
                other.id, other.start, other.dur = self.last_id, a, right
                other.advance(b - clip.start)
                other.fade_in, other.anim_in, other.join = 0.0, "", ""
                clip.dur, clip.fade_out, clip.anim_out = left, 0.0, ""
                self.clips.append(other)
            elif left >= LEAST - 1e-6:
                clip.dur = left
            elif right >= LEAST - 1e-6:
                clip.advance(b - clip.start)
                clip.start, clip.dur = a, right
            else:
                self.clips.remove(clip)
        self.markers = [[self.q(m - long) if m >= b else m, n] for m, n in self.markers if not a < m < b]
        self._move_points(lambda m: m - long if m >= b else min(m, a))
        total = max((c.end for c in self.clips if not self.music(c)), default=0.0)
        for clip in list(self.clips):                       # музыка не звучит дольше ролика
            if total and self.music(clip) and not self.locked(clip) and clip.end > total:
                if clip.start >= total - LEAST:
                    self.clips.remove(clip)
                else:
                    clip.dur = self.q(total - clip.start)
        return long

    def trim_main(self, ident, edge, t):
        """Потянули край клипа главной дорожки: остальное едет следом, дыр не бывает. t — куда привели край."""
        clip = self.get(ident)
        if not clip or self.locked(clip):
            return
        end = clip.end
        if edge == "b":
            most = 1e9 if clip.still else (clip.length - clip.src) / clip.speed
            dur = self.q(max(LEAST, min(t - clip.start, most)))
            while not clip.still and clip.src + dur * clip.speed > clip.length + 1e-6 and dur > LEAST:
                dur = self.q(dur - 1 / self.fps)
        else:
            least = -1e9 if clip.still else -clip.src / clip.speed
            cut = self.q(max(least, min(t - clip.start, clip.dur - LEAST)))
            if not clip.still:
                while clip.src + cut * clip.speed < -1e-6:
                    cut = self.q(cut + 1 / self.fps)
            clip.advance(cut)
            dur = self.q(clip.dur - cut)
        shift = self.q(dur - clip.dur)
        clip.dur = max(dur, self.q(LEAST))
        for other in self.clips:
            if other is not clip and not self.fixed(other) and other.start >= end - 1e-6:
                other.start = self.q(max(0.0, other.start + shift))

    def reorder(self, ident, t):
        """Перенести клип главной дорожки на другое место: остальные смыкаются и расступаются.
        Титры и вставки, стоявшие над ним, едут с ним."""
        clip = self.get(ident)
        if not clip or clip.track != "main" or self.locked(clip):
            return False
        start, end = clip.start, clip.end
        riders = [c for c in self.clips if c.track in LAYERS and not self.locked(c) and start - 1e-6 <= c.start < end - 1e-6]
        away = [c for c in self.clips if c is not clip and c not in riders and not self.fixed(c) and c.start >= end - 1e-6]
        places = [j for j in self.joints() if not start + 1e-6 < j < end - 1e-6]
        at = min(places, key=lambda j: abs(j - t))
        if at in (start, end) or abs(at - start) < 1e-6 or abs(at - end) < 1e-6:
            return False
        for other in away:
            other.start = self.q(other.start - clip.dur)
        at = self.q(at - clip.dur) if at > start else at
        rest = [c for c in self.clips if c is not clip and c not in riders and not self.fixed(c) and c.start >= at - 1e-6]
        for other in rest:
            other.start = self.q(other.start + clip.dur)
        for rider in riders:
            rider.start = self.q(rider.start - start + at)
        clip.start = at
        first = next(iter(self.on("main")), None)
        if first is not None:
            first.join = ""                                 # у первого клипа переходить не с чего
        return True

    # --- слова ------------------------------------------------------------------
    def words(self):
        """Слова речи на ленте: [(слово, начало, конец)]. Вырезали кусок клипа — слова из него ушли сами."""
        out = []
        for clip in self.clips:
            if clip.kind == "text" or clip.kind == "image" or clip.volume <= 0 and clip.kind == "video" and not clip.sound:
                continue
            for word, a, b in self.speech.get(clip.path, ()):
                x, y = clip.start + (a - clip.src) / clip.speed, clip.start + (b - clip.src) / clip.speed
                middle = (x + y) / 2
                if clip.start <= middle < clip.end:
                    out.append((word, max(x, clip.start), min(y, clip.end)))
        return sorted(out, key=lambda w: w[1])

    def rename(self, at, new, everywhere=False):
        """Исправить расслышанное слово, стоящее на ленте в момент at. everywhere — и все такие же.
        Знаки вокруг слова остаются. Возвращает, сколько слов поменялось."""
        target = None
        for clip in self.clips:
            for n, (word, a, b) in enumerate(self.speech.get(clip.path, ())):
                x = max(clip.start + (a - clip.src) / clip.speed, clip.start)
                if clip.kind not in ("text", "image") and abs(x - at) < 1e-6:
                    target = clip.path, n, core(word)
        if target is None or not core(new):
            return 0
        path, index, old = target
        places = [(p, n) for p, rows in self.speech.items() for n, row in enumerate(rows)
                  if (p, n) == (path, index) or everywhere and core(row[0]) == old]
        for p, n in places:
            self.speech[p][n] = [swap(self.speech[p][n][0], new), *self.speech[p][n][1:]]
        return len(places)

    def pauses(self, least=.45, leave=.12):
        """Тишина между словами и слова-паразиты: [(начало, конец)], с конца к началу."""
        found, last = [], None
        for word, a, b in self.words():
            if last is not None and a - last >= least:
                found.append((last + leave, a - leave))
            if word.lower().strip(".,!?…-–—") in FILLERS:
                found.append((a, b))
            last = b
        return sorted(found, reverse=True)

    def tighten(self):
        """Убрать паузы и «эм». (сколько мест, сколько секунд)."""
        found = self.pauses()
        return len(found), sum(self.ripple(a, b) for a, b in found)

    def beat_times(self):
        """Доли музыки на ленте."""
        out = set()
        for clip in self.clips:
            for beat in self.beats.get(clip.path, ()) if clip.kind != "text" else ():
                t = clip.start + (beat - clip.src) / clip.speed
                if clip.start <= t < clip.end:
                    out.add(self.q(t))
        return sorted(out)

    def to_beat(self):
        """Стыки главной дорожки переехать на ближайшие доли. Сколько сдвинули."""
        beats, moved = self.beat_times(), 0
        if len(beats) < 2:
            return 0
        reach = (beats[-1] - beats[0]) / (len(beats) - 1)
        for ident in [] if self.flag("main", "lock") else [c.id for c in self.on("main")]:
            clip = self.get(ident)
            most = 1e9 if clip.still else (clip.length - clip.src) / clip.speed
            fits = [b for b in beats if LEAST <= b - clip.start <= most + 1e-6]
            if not fits:
                continue
            goal = min(fits, key=lambda b: abs(b - clip.end))
            long = self.q(goal - clip.start)
            if abs(goal - clip.end) > reach or abs(goal - clip.end) < .5 / self.fps:
                continue
            shift, end = self.q(long - clip.dur), clip.end
            clip.dur = long
            for other in self.clips:
                if other is not clip and not self.fixed(other) and other.start >= end - 1e-6:
                    other.start = self.q(other.start + shift)
            moved += 1
        return moved

    def delete(self, ident, ripple=False):
        """ripple: всё, что правее на этой же дорожке, подтягивается на место удалённого."""
        clip = self.get(ident)
        if not clip or self.locked(clip):
            return False
        self.clips.remove(clip)
        if ripple:
            for other in self.on(clip.track):
                if other.start >= clip.start:
                    other.start = self.q(other.start - clip.dur)
        return True

    def move(self, ident, start, track=None):
        clip = self.get(ident)
        if not clip or self.locked(clip):
            return
        track = track if track and accepts(track, clip.kind) and not self.flag(track, "lock") else clip.track
        clip.start = self.free_start(track, start, clip.dur, clip.id)
        clip.track = track

    def trim(self, ident, edge, t):
        """Потянули край клипа (edge: 'a' левый, 'b' правый) к моменту t."""
        clip = self.get(ident)
        if not clip or self.locked(clip):
            return
        others = [c for c in self.on(clip.track) if c.id != clip.id]
        still = clip.still
        if edge == "a":
            wall = max((c.end for c in others if c.end <= clip.start + 1e-6), default=0.0)
            if not still:
                wall = max(wall, clip.start - clip.src / clip.speed)
            new = self.q(min(max(t, wall), clip.end - LEAST))
            if new < wall - 1e-6:
                new = self.q(new + 1 / self.fps)
            end = clip.end
            clip.advance(new - clip.start)
            clip.start, clip.dur = new, self.q(end - new)
        else:
            wall = min((c.start for c in others if c.start >= clip.end - 1e-6), default=1e9)
            if not still:
                wall = min(wall, clip.start + (clip.length - clip.src) / clip.speed)
            new = self.q(max(min(t, wall), clip.start + LEAST))
            if new > wall + 1e-6:
                new = self.q(new - 1 / self.fps)
            clip.dur = self.q(new - clip.start)

    def freeze(self, t, still, seconds=2.0):
        """Стоп-кадр: клип режется в точке t, между половинами встаёт картинка.

        still: словарь картинки (см. media.probe), снятой из этого клипа."""
        clip = self.at("main", self.q(t))
        if not clip or clip.kind != "video" or self.locked(clip):
            return None
        t, seconds = self.q(t), self.q(seconds)
        if clip.end - t < LEAST:
            t = clip.end
        elif t - clip.start < LEAST:
            t = clip.start
        else:
            self.split(clip.id, t)
        look = clip.posed(t)
        for other in self.on("main"):
            if other.start >= t - 1e-6:
                other.start = self.q(other.start + seconds)
        frozen = self.add(still, "main", at=t, dur=seconds)
        frozen.scale, frozen.x, frozen.y, frozen.fill, frozen.opacity = look.scale, look.x, look.y, clip.fill, look.opacity
        for name in ("rotate", "mirror", "bright", "contrast", "sat", "warm", "grade", *CROP):  # кадр выглядит так же, как в клипе
            setattr(frozen, name, getattr(clip, name))
        return frozen

    def reversed_clip(self, ident, path, span):
        """Клип переезжает на файл, где его отрезок записан задом наперёд."""
        clip = self.get(ident)
        mirror = clip.src + span
        clip.rev = {"path": clip.path, "src": clip.src, "span": span, "length": clip.length, "hdr": clip.hdr}
        clip.path, clip.src, clip.length, clip.hdr = path, 0.0, span, ""
        clip.keys = sorted([q(max(0.0, mirror - k[0]), self.fps), *k[1:]] for k in clip.keys)
        clip.vkeys = sorted([q(max(0.0, mirror - k[0]), self.fps), k[1]] for k in clip.vkeys)
        return clip

    def forward_clip(self, ident):
        """Вернуть обычный ход: те же кадры из оригинала, даже если клип успели подрезать."""
        clip = self.get(ident)
        was, used = clip.rev, clip.dur * clip.speed
        mirror = was["src"] + was["span"]
        clip.keys = sorted([max(0.0, round(mirror - k[0], 6)), *k[1:]] for k in clip.keys)
        clip.vkeys = sorted([max(0.0, round(mirror - k[0], 6)), k[1]] for k in clip.vkeys)
        clip.path, clip.length, clip.hdr = was["path"], was["length"], was["hdr"]
        clip.src = self.q(max(0.0, was["src"] + was["span"] - (clip.src + used)))
        clip.rev = {}
        return clip

    def set_speed(self, ident, speed):
        """Ускорить или замедлить: кусок файла тот же, меняется длина на ленте.

        Всё, что правее на той же дорожке, сдвигается следом: щелей и наложений не будет."""
        clip = self.get(ident)
        if not clip or clip.still or self.locked(clip) or speed not in SPEEDS or speed == clip.speed:
            return False
        span = clip.dur * clip.speed
        dur = max(self.q(span / speed), self.q(LEAST))
        while clip.length and clip.src + dur * speed > clip.length + 1e-6 and dur > LEAST:
            dur = self.q(dur - 1 / self.fps)
        clip.speed = speed
        self._retime(clip, dur)
        return True

    def _retime(self, clip, dur):
        """Новая длина клипа: всё правее на той же дорожке едет следом."""
        before, end = clip.dur, clip.end
        later = [c for c in self.on(clip.track) if c.id != clip.id and not self.locked(c) and c.start >= end - 1e-6]
        clip.dur = dur
        for other in later:
            other.start = self.q(other.start + dur - before)
        clip.fade_in, clip.fade_out = min(clip.fade_in, dur), min(clip.fade_out, dur)

    def segment(self, ident):
        """Какой кусок какого файла показывает клип без кривой скорости: (путь, начало, длина)."""
        clip = self.get(ident)
        used = clip.dur * clip.speed
        if not clip.ramp:
            return clip.path, clip.src, round(used, 6)
        was = clip.ramp
        way = curve.Map(was["points"], was["span"])
        edge = clip.src + used
        if way.total - edge < 1.5 / self.fps:                   # округление до кадра не должно понемногу съедать хвост
            edge = way.total
        a, b = way.back(clip.src), way.back(edge)
        return was["path"], round(was["src"] + a, 6), round(b - a, 6)

    def ramped_clip(self, ident, path, total, points):
        """Клип переезжает на файл, где его отрезок идёт по кривой скорости."""
        self.plain_clip(ident)                                  # новая кривая ложится на оригинал, а не на старую
        clip = self.get(ident)
        span = clip.dur * clip.speed
        way = curve.Map(points, span)
        moved = lambda mark: way.out(mark - clip.src)
        for table, rows in ((self.speech, lambda found: [[w, moved(a), moved(b), *rest] for w, a, b, *rest in found
                                                         if clip.src <= (a + b) / 2 <= clip.src + span]),
                            (self.beats, lambda found: [moved(at) for at in found if clip.src <= at <= clip.src + span])):
            if clip.path in table:
                table[path] = rows(table[clip.path])            # субтитры и доли остаются на своих местах
        clip.keys = sorted([q(moved(k[0]), self.fps), *k[1:]] for k in clip.keys)
        clip.vkeys = sorted([q(moved(k[0]), self.fps), k[1]] for k in clip.vkeys)
        clip.ramp = {"path": clip.path, "src": clip.src, "span": span, "length": clip.length, "hdr": clip.hdr, "points": points}
        clip.path, clip.src, clip.length, clip.hdr, clip.speed = path, 0.0, total, "", 1.0
        dur = self.q(total)
        self._retime(clip, dur - 1 / self.fps if dur > total + 1e-6 else dur)
        return clip

    def plain_clip(self, ident):
        """Убрать кривую: тот же видимый кусок оригинала с обычной скоростью."""
        clip = self.get(ident)
        if not clip.ramp:
            return clip
        was = clip.ramp
        way = curve.Map(was["points"], was["span"])
        _, src, span = self.segment(ident)
        back = lambda mark: was["src"] + way.back(mark)
        clip.keys = sorted([round(back(k[0]), 6), *k[1:]] for k in clip.keys)
        clip.vkeys = sorted([round(back(k[0]), 6), k[1]] for k in clip.vkeys)
        clip.path, clip.src, clip.length, clip.hdr, clip.speed, clip.ramp = was["path"], self.q(src), was["length"], was["hdr"], 1.0, {}
        dur = max(self.q(span), self.q(LEAST))
        while clip.length and clip.src + dur > clip.length + 1e-6 and dur > LEAST:
            dur = self.q(dur - 1 / self.fps)
        self._retime(clip, dur)
        return clip

    def duplicate(self, ident):
        """Копия сразу после оригинала (или в ближайшем свободном месте)."""
        clip = self.get(ident)
        if not clip or self.locked(clip):
            return None
        self.last_id += 1
        copy = Clip(**asdict(clip))
        copy.id = self.last_id
        copy.start = self.free_start(clip.track, clip.end, clip.dur)
        self.clips.append(copy)
        return copy

    def detach_sound(self, ident):
        """Звук видео переезжает на звуковую дорожку: его можно резать и двигать отдельно.
        None, если у клипа нет звука или место на дорожке занято."""
        clip = self.get(ident)
        if not clip or clip.kind != "video" or not clip.sound or self.locked(clip) or self.flag("sound", "lock") \
                or self.free_start("sound", clip.start, clip.dur) != clip.start:
            return None
        self.last_id += 1
        sound = Clip(self.last_id, "sound", clip.path, "audio", clip.start, clip.dur, clip.src, clip.length, sound=True, volume=clip.volume,
                     fade_in=clip.fade_in, fade_out=clip.fade_out, speed=clip.speed, vkeys=[list(k) for k in clip.vkeys], denoise=clip.denoise, loud=clip.loud, voice=clip.voice, fxv=clip.fxv)
        clip.sound, clip.volume, clip.fade_in, clip.fade_out, clip.vkeys = False, 0.0, 0.0, 0.0, []
        self.clips.append(sound)
        return sound

    # --- несколько клипов разом ----------------------------------------------
    def remove(self, idents):
        """Убрать выбранные. Главная дорожка смыкается. Сколько убрали."""
        rows = [c for c in (self.get(i) for i in idents) if c and not self.locked(c)]
        spans = sorted(((c.start, c.end) for c in rows if c.track == "main"), reverse=True)
        for clip in rows:
            self.clips.remove(clip)
        for a, b in spans:                                   # с конца: начала ещё не резаных кусков не съезжают
            self.ripple(a, b)
        return len(rows)

    def copy(self, idents):
        """Снимок выбранных клипов для вставки: по порядку на ленте."""
        rows = [c for c in (self.get(i) for i in idents) if c]
        return [asdict(c) for c in sorted(rows, key=lambda c: (c.start, TRACKS.index(c.track)))]

    def paste(self, rows, t):
        """Вставить скопированное у t. Клипы главной дорожки встают в ближайший стык подряд,
        остальные — с теми же отступами друг от друга. Номера новых клипов."""
        if not rows:
            return []
        first = min(row["start"] for row in rows)
        main = [] if self.flag("main", "lock") else [row for row in rows if row["track"] == "main"]
        base = self.q(min(self.joints(), key=lambda j: abs(j - t)) if main else max(0.0, t))
        made = []

        def born(row):
            self.last_id += 1
            clip = Clip(**json.loads(json.dumps(row)))
            clip.id, clip.dur = self.last_id, max(self.q(clip.dur), self.q(LEAST))
            return clip
        if main:
            self.push(base, self.q(sum(self.q(row["dur"]) for row in main)))
            now = base
            for row in main:
                clip = born(row)
                clip.start = now
                if clip.start <= 0:
                    clip.join = ""
                now = clip.end
                self.clips.append(clip)
                made.append(clip.id)
        for row in rows:
            if row["track"] == "main":
                continue
            clip = born(row)
            at = self.q(base + row["start"] - first)
            open_ = [n for n in (row["track"], TWIN[row["track"]]) if not self.flag(n, "lock")]
            if not open_:
                continue
            clip.track = next((n for n in open_ if self.free_start(n, at, clip.dur) == at), open_[0])
            clip.start = self.free_start(clip.track, at, clip.dur)
            self.clips.append(clip)
            made.append(clip.id)
        return made

    def lift(self, ident):
        """С главной дорожки на слой поверх: клип остаётся на своём месте со всеми настройками,
        а главная дорожка смыкается под ним. None, если нельзя."""
        clip = self.get(ident)
        if not clip or clip.track != "main" or len(self.on("main")) < 2 or self.locked(clip):
            return None
        a, b, long = clip.start, clip.end, clip.dur

        def free(track, skip=()):
            return not self.flag(track, "lock") and all(
                c.end <= a + 1e-6 or c.start >= b - 1e-6 for c in self.on(track) if c.id not in skip)
        track = "over" if free("over") else None
        if track is None:                                     # поднятый клип ложится под то, что уже было поверх него
            above = [c for c in self.on("over") if c.start < b - 1e-6 and c.end > a + 1e-6]
            if not self.flag("over", "lock") and free("over2") and all(a - 1e-6 <= c.start and c.end <= b + 1e-6 for c in above):
                for other in above:
                    other.track = "over2"
                track = "over"
            elif free("over2"):
                track = "over2"
            else:
                return None
        self.clips.remove(clip)
        later = [c for c in self.clips if not self.fixed(c) and c.start >= b - 1e-6]
        for other in sorted(later, key=lambda c: c.start):
            other.start = self.q(other.start - long)
        clip.track, clip.join = track, ""
        clip.scale = clip.scale * .5
        clip.keys = [[k[0], k[1], k[2], k[3] * .5, k[4]] for k in clip.keys]
        self.clips.append(clip)
        for other in sorted(later, key=lambda c: c.start):  # титры и вставки, наехавшие на оставшихся, — на свободное место
            if other.track == "main":
                continue
            names = [n for n in (other.track, TWIN[other.track]) if not self.flag(n, "lock")]
            fit = next((n for n in names if self.free_start(n, other.start, other.dur, other.id) == other.start), None)
            if fit:
                other.track = fit
            else:
                other.start = self.free_start(other.track, other.start, other.dur, other.id)
        first = next(iter(self.on("main")), None)
        if first is not None and first.start <= 0:
            first.join = ""
        self.markers = [[self.q(m - long) if m >= b else m, n] for m, n in self.markers]
        self._move_points(lambda m: m - long if m >= b else m)
        total = max((c.end for c in self.clips if not self.music(c)), default=0.0)
        for other in list(self.clips):                        # музыка не звучит дольше ролика
            if self.music(other) and not self.locked(other) and other.end > total:
                if other.start >= total - LEAST:
                    self.clips.remove(other)
                else:
                    other.dur = self.q(total - other.start)
        return clip

    def replace(self, ident, media, every=False):
        """Другой файл в тот же клип: место, длина и настройки остаются. every — во всех клипах с прежним файлом
        (перепривязка пропавшего). Сколько клипов переехало."""
        clip = self.get(ident)
        if not clip or clip.kind == "text":
            return 0
        old = clip.path
        kind = media["kind"]
        rows = [c for c in self.clips if c.path == old] if every else [clip]
        rows = [c for c in rows if accepts(c.track, kind) and not self.locked(c)]
        for row in sorted(rows, key=lambda c: c.start, reverse=True):
            still = kind == "image"
            length = 0.0 if still else float(media["length"])
            row.path, row.kind, row.length = media["path"], kind, length
            row.width, row.height, row.hdr = media.get("width", 0), media.get("height", 0), media.get("hdr", "")
            row.sound = bool(media.get("sound")) and (row.sound or row.volume > 0)   # отцеплённый звук не возвращается
            if still:
                row.src, row.speed = 0.0, 1.0
                continue
            need = row.dur * row.speed
            if row.src + need > length + 1e-6:
                row.src = max(0.0, self.q(length - need))
            if row.src + row.dur * row.speed > length + 1e-6:      # файл короче клипа: клип укорачивается
                end, before = row.end, row.dur
                dur = max(self.q(LEAST), self.q((length - row.src) / row.speed))
                while row.src + dur * row.speed > length + 1e-6 and dur > LEAST:
                    dur = self.q(dur - 1 / self.fps)
                row.dur = dur
                row.fade_in, row.fade_out = min(row.fade_in, dur), min(row.fade_out, dur)
                if row.track == "main":
                    for other in self.clips:
                        if other is not row and not self.fixed(other) and other.start >= end - 1e-6:
                            other.start = self.q(other.start + dur - before)
        if rows and every and os.path.basename(old) == os.path.basename(media["path"]):
            for table in (self.speech, self.beats):               # тот же файл в другой папке: слова и доли при нём
                if old in table:
                    table[media["path"]] = table.pop(old)
        return len(rows)

    # --- что уходит в готовый ролик ------------------------------------------
    def slice(self, a, b):
        """Отдельный проект из куска a..b — для экспорта отрезка."""
        out = Project.from_json(self.to_json())
        a, b = out.q(a), out.q(b)
        for clip in list(out.clips):
            start, end = max(clip.start, a), min(clip.end, b)
            if end - start < .5 / out.fps:
                out.clips.remove(clip)
                continue
            head, tail = start > clip.start + 1e-6, end < clip.end - 1e-6
            clip.advance(start - clip.start)
            clip.start, clip.dur = out.q(start - a), out.q(end - start)
            if head:
                clip.fade_in, clip.anim_in, clip.join = 0.0, "", ""
            if tail:
                clip.fade_out, clip.anim_out = 0.0, ""
        out.markers = [[out.q(m - a), n] for m, n in out.markers if a <= m < b]
        out.in_point = out.out_point = None
        return out

    def ready(self):
        """Проект для экспорта: скрытые дорожки не видны, выключенные не слышны."""
        if not any(self.flag(t, f) for t in self.tracks for f in ("mute", "hide")):
            return self
        out = Project.from_json(self.to_json())
        for clip in out.clips:
            if out.flag(clip.track, "mute"):
                clip.volume = 0.0
            if out.flag(clip.track, "hide"):
                clip.opacity, clip.keys, clip.anim_in, clip.anim_out, clip.join = 0.0, [], "", "", ""
        return out

    def mark(self, t, text=""):
        t = self.q(t)
        for marker in self.markers:
            if abs(marker[0] - t) < .5 / self.fps:
                self.markers.remove(marker)  # повторное нажатие снимает маркер
                return False
        self.markers.append([t, text])
        self.markers.sort()
        return True

    # --- магнит -------------------------------------------------------------
    def stops(self, skip=None, playhead=None):
        points = {0.0, *(m[0] for m in self.markers), *(self.beat_times() if self.captions.get("beat", True) else ())}
        for c in self.clips:
            if c.id != skip:
                points |= {c.start, c.end}
        if playhead is not None:
            points.add(self.q(playhead))
        return sorted(points)

    def snap(self, t, reach, skip=None, playhead=None, tail=0.0):
        """Прилипнуть к ближайшей точке не дальше reach секунд.

        tail: длина того, что двигаем, чтобы прилипал и правый край. Возвращает
        (новое время, точка, к которой прилипли, или None)."""
        best = None
        for point in self.stops(skip, playhead):
            for shift in (0.0, tail) if tail else (0.0,):
                gap = abs(t + shift - point)
                if gap <= reach and (best is None or gap < best[0]):
                    best = (gap, point - shift, point)
        return (self.q(max(0.0, best[1])), best[2]) if best else (self.q(max(0.0, t)), None)

    # --- сохранение ----------------------------------------------------------
    def to_json(self):
        return json.dumps({"version": VERSION, "fmt": self.fmt, "last_id": self.last_id,
                           "markers": self.markers, "clips": [asdict(c) for c in self.clips],
                           "speech": self.speech, "beats": self.beats, "captions": self.captions,
                           "fps": self.fps, "rate": self.rate, "back": self.back,
                           "tracks": self.tracks, "in_point": self.in_point, "out_point": self.out_point},
                          ensure_ascii=False)

    @classmethod
    def from_json(cls, text):
        """Чужие или испорченные данные дают ValueError, а не падение где-то потом."""
        try:
            data = json.loads(text)
            known = {f.name for f in fields(Clip)}
            clips = [Clip(**{k: v for k, v in item.items() if k in known})
                     for item in data["clips"]]
            project = cls(data["fmt"], clips, [[float(t), str(n)] for t, n in data["markers"]],
                          int(data["last_id"]),
                          {str(k): [[str(w), float(a), float(b)] for w, a, b in v] for k, v in (data.get("speech") or {}).items()},
                          {str(k): [float(b) for b in v] for k, v in (data.get("beats") or {}).items()},
                          dict(data.get("captions") or {}),
                          int(data.get("fps") or FPS), int(data.get("rate") or 48000), str(data.get("back") or "black"),
                          {str(k): [f for f in FLAGS if f in v] for k, v in (data.get("tracks") or {}).items() if k in TRACKS},
                          *(None if data.get(k) is None else float(data[k]) for k in ("in_point", "out_point")))
            for c in project.clips:
                c.keys = sorted([float(v) for v in key] for key in c.keys)
                if any(len(k) != 5 or not 0 < k[3] <= 8 or not 0 <= k[4] <= 1 for k in c.keys) or not 0 <= c.opacity <= 1 \
                        or not all(0 <= getattr(c, n) <= CROP_MOST for n in CROP) \
                        or c.crop_l + c.crop_r > CROP_MOST + 1e-6 or c.crop_t + c.crop_b > CROP_MOST + 1e-6:
                    raise ValueError
                c.vkeys = sorted([float(v) for v in key] for key in c.vkeys)
                if any(len(k) != 2 or not 0 <= k[1] <= 4 for k in c.vkeys):
                    raise ValueError
                c.lead = float(c.lead)
                c.grade = grade.clean(c.grade)
                c.key, c.mask = matte.clean_key(c.key), matte.clean_mask(c.mask)
                if not isinstance(c.rev, dict) or c.rev and not {"path", "src", "span", "length", "hdr"} <= c.rev.keys() \
                        or not 0 <= c.denoise <= 1 or c.blend not in BLEND_KEYS or c.fxv not in VOICE_KEYS \
                        or not isinstance(c.ramp, dict) or c.ramp and not {"path", "src", "span", "length", "hdr", "points"} <= c.ramp.keys():
                    raise ValueError
            if project.fps not in RATES or project.rate not in SOUNDS or project.back not in BACKS:
                raise ValueError
            if project.fmt not in FORMATS or any(
                    c.track not in TRACKS or not accepts(c.track, c.kind) or not c.dur > 0
                    or c.start < 0 or c.speed not in SPEEDS or c.rotate not in (0, 90, 180, 270)
                    or not isinstance(c.look, dict) or not 0 < c.anim_in_dur <= 10
                    or not 0 < c.anim_out_dur <= 10 or not 0 < c.join_dur <= 10 or not 0 <= c.fx_power <= 1
                    or not all(0 <= v <= 4 for v in (c.bright, c.contrast, c.sat)) or not -1 <= c.warm <= 1 for c in clips):
                raise ValueError
        except (KeyError, TypeError, AttributeError, ValueError):
            raise ValueError("файл проекта повреждён") from None
        return project

    def missing(self):
        # надписи не считаются: их картинку всегда можно нарисовать заново
        return sorted({c.path for c in self.clips
                       if c.kind not in ("text", "adjust") and not os.path.isfile(c.path)})


def write(path, text):
    """Запись без риска оставить половину файла при сбое."""
    part = path + ".part"
    with open(part, "w", encoding="utf-8") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    os.replace(part, path)


class History:
    """Отмена и повтор: снимки проекта целиком. Они маленькие, зато не врут."""
    DEPTH = 100

    def __init__(self, project):
        self.project = project
        self.past, self.future, self.now = [], [], project.to_json()

    def commit(self):
        """Вызывать после правки. False, если ничего не изменилось."""
        state = self.project.to_json()
        if state == self.now:
            return False
        self.past = (self.past + [self.now])[-self.DEPTH:]
        self.now, self.future = state, []
        return True

    def _apply(self, state):
        self.now = state
        fresh = Project.from_json(state)
        self.project.__dict__.update(fresh.__dict__)

    def undo(self):
        if not self.past:
            return False
        self.future.append(self.now)
        self._apply(self.past.pop())
        return True

    def redo(self):
        if not self.future:
            return False
        self.past.append(self.now)
        self._apply(self.future.pop())
        return True
