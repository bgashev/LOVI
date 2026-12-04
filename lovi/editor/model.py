"""Проект видеоредактора: дорожки, клипы, маркеры, правки и отмена.

Здесь нет ни Qt, ни FFmpeg. Исходные файлы не трогаются: клип только помнит,
какой кусок файла показывать и где он стоит на ленте. Все времена кратны кадру,
поэтому после сотни разрезов не набегают щели в тысячные доли секунды."""
import json
import os
from dataclasses import asdict, dataclass, field, fields

FPS = 30
FORMATS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "led": (1280, 720)}
TRACKS = ("text", "over", "main", "sound")  # сверху вниз, как на экране
SPEEDS = (.25, .5, 1.0, 1.5, 2.0, 4.0)
STILL = 4.0       # сколько секунд стоит картинка, пока её не растянули
LEAST = 3 / FPS   # короче трёх кадров клип не делаем
VERSION = 1


def q(seconds):
    """Время, округлённое до кадра."""
    return round(round(float(seconds) * FPS) / FPS, 6)


def accepts(track, kind):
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

    @property
    def end(self):
        return q(self.start + self.dur)

    @property
    def name(self):
        return os.path.basename(self.path)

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
        start = q(max(0.0, start))
        spots = [start, 0.0]
        for c in others:
            spots += [c.end, q(c.start - dur)]
        fits = [s for s in spots if s >= 0 and all(
            s + dur <= c.start + 1e-6 or s >= c.end - 1e-6 for c in others)]
        return q(min(fits, key=lambda s: abs(s - start)))

    # --- правки -------------------------------------------------------------
    def add(self, media, track=None, at=None, src=0.0, dur=None):
        """media: словарь из media.probe. Без at клип встаёт в конец дорожки."""
        kind = media["kind"]
        track = track or {"audio": "sound", "text": "text"}.get(kind, "main")
        if not accepts(track, kind):
            raise ValueError("такой клип на эту дорожку не кладётся")
        still = kind in ("image", "text")
        length = 0.0 if still else float(media["length"])
        src = 0.0 if still else q(max(0.0, min(src, length - LEAST)))
        whole = STILL if still else length - src
        dur = q(whole if dur is None else min(dur, whole if not still else dur))
        if not still:  # округление вверх не должно вылезти за конец файла
            while src + dur > length + 1e-6 and dur > LEAST:
                dur = q(dur - 1 / FPS)
        dur = max(dur, q(LEAST))
        end = max((c.end for c in self.on(track)), default=0.0)
        start = self.free_start(track, end if at is None else at, dur)
        self.last_id += 1
        clip = Clip(self.last_id, track, media["path"], kind, start, dur, src, length,
                    media.get("width", 0), media.get("height", 0), bool(media.get("sound")),
                    media.get("hdr", ""))
        if track == "over":
            clip.scale = .5
        self.clips.append(clip)
        return clip

    def split(self, ident, t):
        """Разрезать клип в момент t. Возвращает правую половину или None."""
        clip = self.get(ident)
        t = q(t)
        if not clip or t - clip.start < LEAST - 1e-6 or clip.end - t < LEAST - 1e-6:
            return None
        self.last_id += 1
        right = Clip(**asdict(clip))
        right.id, right.start, right.dur = self.last_id, t, q(clip.end - t)
        if not clip.still:
            right.src = q(clip.src + (t - clip.start) * clip.speed)
        clip.dur = q(t - clip.start)
        right.fade_in, clip.fade_out = 0.0, 0.0
        right.anim_in, clip.anim_out = "", ""
        self.clips.append(right)
        return right

    def delete(self, ident, ripple=False):
        """ripple: всё, что правее на этой же дорожке, подтягивается на место удалённого."""
        clip = self.get(ident)
        if not clip:
            return False
        self.clips.remove(clip)
        if ripple:
            for other in self.on(clip.track):
                if other.start >= clip.start:
                    other.start = q(other.start - clip.dur)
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
            new = q(min(max(t, wall), clip.end - LEAST))
            if new < wall - 1e-6:
                new = q(new + 1 / FPS)
            end = clip.end
            if not still:
                clip.src = max(0.0, q(clip.src + (new - clip.start) * clip.speed))
            clip.start, clip.dur = new, q(end - new)
        else:
            wall = min((c.start for c in others if c.start >= clip.end - 1e-6), default=1e9)
            if not still:
                wall = min(wall, clip.start + (clip.length - clip.src) / clip.speed)
            new = q(max(min(t, wall), clip.start + LEAST))
            if new > wall + 1e-6:
                new = q(new - 1 / FPS)
            clip.dur = q(new - clip.start)

    def freeze(self, t, still, seconds=2.0):
        """Стоп-кадр: клип режется в точке t, между половинами встаёт картинка.

        still: словарь картинки (см. media.probe), снятой из этого клипа."""
        clip = self.at("main", q(t))
        if not clip or clip.kind != "video":
            return None
        t, seconds = q(t), q(seconds)
        if clip.end - t < LEAST:
            t = clip.end
        elif t - clip.start < LEAST:
            t = clip.start
        else:
            self.split(clip.id, t)
        for other in self.on("main"):
            if other.start >= t - 1e-6:
                other.start = q(other.start + seconds)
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
        dur = max(q(span / speed), q(LEAST))
        while clip.length and clip.src + dur * speed > clip.length + 1e-6 and dur > LEAST:
            dur = q(dur - 1 / FPS)
        later = [c for c in self.on(clip.track) if c.id != clip.id and c.start >= end - 1e-6]
        clip.speed, clip.dur = speed, dur
        for other in later:
            other.start = q(other.start + dur - before)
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
        t = q(t)
        for marker in self.markers:
            if abs(marker[0] - t) < .5 / FPS:
                self.markers.remove(marker)  # повторное нажатие снимает маркер
                return False
        self.markers.append([t, text])
        self.markers.sort()
        return True

    # --- магнит -------------------------------------------------------------
    def stops(self, skip=None, playhead=None):
        points = {0.0, *(m[0] for m in self.markers)}
        for c in self.clips:
            if c.id != skip:
                points |= {c.start, c.end}
        if playhead is not None:
            points.add(q(playhead))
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
        return (q(max(0.0, best[1])), best[2]) if best else (q(max(0.0, t)), None)

    # --- сохранение ----------------------------------------------------------
    def to_json(self):
        return json.dumps({"version": VERSION, "fmt": self.fmt, "last_id": self.last_id,
                           "markers": self.markers, "clips": [asdict(c) for c in self.clips]},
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
                          int(data["last_id"]))
            if project.fmt not in FORMATS or any(
                    c.track not in TRACKS or not accepts(c.track, c.kind) or not c.dur > 0
                    or c.start < 0 or c.speed not in SPEEDS or c.rotate not in (0, 90, 180, 270)
                    or not isinstance(c.look, dict) or not 0 < c.anim_in_dur <= 10
                    or not 0 < c.anim_out_dur <= 10 for c in clips):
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
