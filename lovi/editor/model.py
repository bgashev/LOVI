"""Проект видеоредактора: дорожки, клипы, маркеры, правки и отмена.

Здесь нет ни Qt, ни FFmpeg. Исходные файлы не трогаются: клип только помнит,
какой кусок файла показывать и где он стоит на ленте. Все времена кратны кадру,
поэтому после сотни разрезов не набегают щели в тысячные доли секунды."""
import json
import os
from dataclasses import asdict, dataclass, field, fields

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
    return kind == "audio" if track == "sound" else kind in ("video", "image")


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
    join: str = ""          # переход с прошлого клипа главной дорожки (anim.KEYS) и сколько секунд
    join_dur: float = .5

    @property
    def end(self):
        return q(self.start + self.dur)

    @property
    def name(self):
        return os.path.basename(self.path)

    @property
    def tinted(self):
        """Меняли ли цвет."""
        return (self.bright, self.contrast, self.sat, self.warm) != (1.0, 1.0, 1.0, 0.0)

    @property
    def still(self):
        return self.kind in ("image", "text")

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
    # надпись уже нарисована в пикселях кадра: её под кадр не растягиваем
    fit = clip.scale if clip.kind == "text" else \
        (max if clip.fill else min)(wide / sw, high / sh) * clip.scale
    w, h = max(2, round(sw * fit / 2) * 2), max(2, round(sh * fit / 2) * 2)
    return w, h, round((wide - w) / 2 + clip.x * wide), round((high - h) / 2 + clip.y * high)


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

    def split(self, ident, t):
        """Разрезать клип в момент t. Возвращает правую половину или None."""
        clip = self.get(ident)
        t = self.q(t)
        if not clip or t - clip.start < LEAST - 1e-6 or clip.end - t < LEAST - 1e-6:
            return None
        self.last_id += 1
        right = Clip(**asdict(clip))
        right.id, right.start, right.dur = self.last_id, t, self.q(clip.end - t)
        if not clip.still:
            right.src = self.q(clip.src + (t - clip.start) * clip.speed)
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
        clip = self.add(media, "main", None, src, dur)
        self.clips.remove(clip)
        self.push(at, clip.dur)
        clip.start = at
        self.clips.append(clip)
        return clip

    def push(self, at, dur):
        for other in self.clips:
            if other.start >= at - 1e-6 and not self.music(other):
                other.start = self.q(other.start + dur)
        self.markers = [[self.q(m + dur) if m >= at - 1e-6 else m, n] for m, n in self.markers]

    def pack(self):
        """Убрать дыры главной дорожки. Прицепленное к клипам едет вместе с ними."""
        now = 0.0
        for clip in self.on("main"):
            gap = self.q(clip.start - now)
            if gap > .5 / self.fps:
                self.ripple(now, clip.start)
            now = self.q(clip.end if clip.start <= now + 1e-6 else now + clip.dur)

    def ripple(self, a, b):
        """Вырезать промежуток из всего, кроме музыки, и сомкнуть. Сколько секунд убрали."""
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
            if self.music(clip) or clip.end <= a + 1e-6:
                continue
            if clip.start >= b - 1e-6:
                clip.start = self.q(clip.start - long)
                continue
            left, right = self.q(a - clip.start), self.q(clip.end - b)
            if left >= LEAST - 1e-6 and right >= LEAST - 1e-6:
                self.last_id += 1
                other = Clip(**asdict(clip))
                other.id, other.start, other.dur = self.last_id, a, right
                other.src = clip.src if clip.still else self.q(clip.src + (b - clip.start) * clip.speed)
                other.fade_in, other.anim_in, other.join = 0.0, "", ""
                clip.dur, clip.fade_out, clip.anim_out = left, 0.0, ""
                self.clips.append(other)
            elif left >= LEAST - 1e-6:
                clip.dur = left
            elif right >= LEAST - 1e-6:
                if not clip.still:
                    clip.src = self.q(clip.src + (b - clip.start) * clip.speed)
                clip.start, clip.dur = a, right
            else:
                self.clips.remove(clip)
        self.markers = [[self.q(m - long) if m >= b else m, n] for m, n in self.markers if not a < m < b]
        total = max((c.end for c in self.clips if not self.music(c)), default=0.0)
        for clip in list(self.clips):                       # музыка не звучит дольше ролика
            if total and self.music(clip) and clip.end > total:
                if clip.start >= total - LEAST:
                    self.clips.remove(clip)
                else:
                    clip.dur = self.q(total - clip.start)
        return long

    def trim_main(self, ident, edge, t):
        """Потянули край клипа главной дорожки: остальное едет следом, дыр не бывает. t — куда привели край."""
        clip = self.get(ident)
        if not clip:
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
                clip.src = max(0.0, self.q(clip.src + cut * clip.speed))
            dur = self.q(clip.dur - cut)
        shift = self.q(dur - clip.dur)
        clip.dur = max(dur, self.q(LEAST))
        for other in self.clips:
            if other is not clip and not self.music(other) and other.start >= end - 1e-6:
                other.start = self.q(max(0.0, other.start + shift))

    def reorder(self, ident, t):
        """Перенести клип главной дорожки на другое место: остальные смыкаются и расступаются.
        Титры и вставки, стоявшие над ним, едут с ним."""
        clip = self.get(ident)
        if not clip or clip.track != "main":
            return False
        start, end = clip.start, clip.end
        riders = [c for c in self.clips if c.track in LAYERS and start - 1e-6 <= c.start < end - 1e-6]
        away = [c for c in self.clips if c is not clip and c not in riders and not self.music(c) and c.start >= end - 1e-6]
        places = [j for j in self.joints() if not start + 1e-6 < j < end - 1e-6]
        at = min(places, key=lambda j: abs(j - t))
        if at in (start, end) or abs(at - start) < 1e-6 or abs(at - end) < 1e-6:
            return False
        for other in away:
            other.start = self.q(other.start - clip.dur)
        at = self.q(at - clip.dur) if at > start else at
        rest = [c for c in self.clips if c is not clip and c not in riders and not self.music(c) and c.start >= at - 1e-6]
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
        for ident in [c.id for c in self.on("main")]:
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
                if other is not clip and not self.music(other) and other.start >= end - 1e-6:
                    other.start = self.q(other.start + shift)
            moved += 1
        return moved

    def delete(self, ident, ripple=False):
        """ripple: всё, что правее на этой же дорожке, подтягивается на место удалённого."""
        clip = self.get(ident)
        if not clip:
            return False
        self.clips.remove(clip)
        if ripple:
            for other in self.on(clip.track):
                if other.start >= clip.start:
                    other.start = self.q(other.start - clip.dur)
        return True

    def move(self, ident, start, track=None):
        clip = self.get(ident)
        if not clip:
            return
        track = track if track and accepts(track, clip.kind) else clip.track
        clip.start = self.free_start(track, start, clip.dur, clip.id)
        clip.track = track

    def trim(self, ident, edge, t):
        """Потянули край клипа (edge: 'a' левый, 'b' правый) к моменту t."""
        clip = self.get(ident)
        if not clip:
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
            if not still:
                clip.src = max(0.0, self.q(clip.src + (new - clip.start) * clip.speed))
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
        if not clip or clip.kind != "video":
            return None
        t, seconds = self.q(t), self.q(seconds)
        if clip.end - t < LEAST:
            t = clip.end
        elif t - clip.start < LEAST:
            t = clip.start
        else:
            self.split(clip.id, t)
        for other in self.on("main"):
            if other.start >= t - 1e-6:
                other.start = self.q(other.start + seconds)
        frozen = self.add(still, "main", at=t, dur=seconds)
        frozen.scale, frozen.x, frozen.y, frozen.fill = clip.scale, clip.x, clip.y, clip.fill
        return frozen

    def set_speed(self, ident, speed):
        """Ускорить или замедлить: кусок файла тот же, меняется длина на ленте.

        Всё, что правее на той же дорожке, сдвигается следом: щелей и наложений не будет."""
        clip = self.get(ident)
        if not clip or clip.still or speed not in SPEEDS or speed == clip.speed:
            return False
        span, before, end = clip.dur * clip.speed, clip.dur, clip.end
        dur = max(self.q(span / speed), self.q(LEAST))
        while clip.length and clip.src + dur * speed > clip.length + 1e-6 and dur > LEAST:
            dur = self.q(dur - 1 / self.fps)
        later = [c for c in self.on(clip.track) if c.id != clip.id and c.start >= end - 1e-6]
        clip.speed, clip.dur = speed, dur
        for other in later:
            other.start = self.q(other.start + dur - before)
        clip.fade_in, clip.fade_out = min(clip.fade_in, dur), min(clip.fade_out, dur)
        return True

    def duplicate(self, ident):
        """Копия сразу после оригинала (или в ближайшем свободном месте)."""
        clip = self.get(ident)
        if not clip:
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
        if not clip or clip.kind != "video" or not clip.sound \
                or self.free_start("sound", clip.start, clip.dur) != clip.start:
            return None
        self.last_id += 1
        sound = Clip(self.last_id, "sound", clip.path, "audio", clip.start, clip.dur, clip.src,
                     clip.length, sound=True, volume=clip.volume, fade_in=clip.fade_in,
                     fade_out=clip.fade_out, speed=clip.speed)
        clip.sound, clip.volume, clip.fade_in, clip.fade_out = False, 0.0, 0.0, 0.0
        self.clips.append(sound)
        return sound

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
                           "fps": self.fps, "rate": self.rate, "back": self.back},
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
                          int(data.get("fps") or FPS), int(data.get("rate") or 48000), str(data.get("back") or "black"))
            if project.fps not in RATES or project.rate not in SOUNDS or project.back not in BACKS:
                raise ValueError
            if project.fmt not in FORMATS or any(
                    c.track not in TRACKS or not accepts(c.track, c.kind) or not c.dur > 0
                    or c.start < 0 or c.speed not in SPEEDS or c.rotate not in (0, 90, 180, 270)
                    or not isinstance(c.look, dict) or not 0 < c.anim_in_dur <= 10
                    or not 0 < c.anim_out_dur <= 10 or not 0 < c.join_dur <= 10
                    or not all(0 <= v <= 4 for v in (c.bright, c.contrast, c.sat)) or not -1 <= c.warm <= 1 for c in clips):
                raise ValueError
        except (KeyError, TypeError, AttributeError, ValueError):
            raise ValueError("файл проекта повреждён") from None
        return project

    def missing(self):
        # надписи не считаются: их картинку всегда можно нарисовать заново
        return sorted({c.path for c in self.clips
                       if c.kind != "text" and not os.path.isfile(c.path)})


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
