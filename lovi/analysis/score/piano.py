"""Звук партитуры: сэмплы настоящего рояля (Salamander Grand, CC BY 3.0), сведение на numpy."""
import subprocess
from pathlib import Path

import numpy as np

from ... import engine, toolwork

RATE = 44100
FOLDER = Path(__file__).resolve().parents[2] / "piano"
SEMITONES = {"C": 0, "Ds": 3, "Fs": 6, "A": 9}
# слой — сила удара при записи: (от какой силы ноты берётся, громкость записи, сила, для которой записан)
LAYERS = {3: (0, .133, .28), 6: (.36, .269, .42), 9: (.49, .335, .54), 11: (.60, .417, .66), 13: (.72, .495, .78),
          16: (.85, .851, .92)}
KNOCK = .02                  # как слышно возврат молоточка и демпфера
DEFAULT = "hall"
ROOMS = {"dry": "Студия", "room": "Комната", "salon": "Салон", "hall": "Зал", "church": "Собор", "arena": "Арена"}
MAIN = ("dry", "room", "hall", "church")
# как звучит без настройки: всё в процентах, яркость от −100 до 100
PLAIN = {"space": DEFAULT, "echo": 100, "length": 100, "bright": 0, "wide": 100, "strings": 100, "knock": 100}
# эхо убывает на 60 дБ за столько секунд; сколько его; когда приходит; ранние отражения (мс)
SPACES = {"dry": (.25, .05, 4, (7, 12, 19)), "room": (.75, .15, 9, (9, 15, 23, 31)),
          "salon": (1.25, .19, 14, (12, 19, 29, 41)), "arena": (3.3, .27, 62, (48, 73, 99, 137, 171)),
          "hall": (2.1, .22, 24, (17, 26, 38, 55, 71)), "church": (4.6, .32, 40, (31, 47, 68, 92, 120))}
STRINGS = .018               # насколько подпевают свободные струны, пока нажата педаль
cache = {}


def available():
    """{midi: {слой: файл}} — какие ноты записаны."""
    out = {}
    for path in FOLDER.glob("*v*.ogg"):
        name, _, layer = path.stem.partition("v")
        name, octave = name[:-1], name[-1]
        if name in SEMITONES and octave.isdigit() and layer.isdigit() and int(layer) in LAYERS:
            out.setdefault(SEMITONES[name] + 12 * (int(octave) + 1), {})[int(layer)] = path
    return out


def sample(path):
    """Запись одного удара, int16 (2, N): слоёв много, память бережём."""
    if path not in cache:
        done = subprocess.run(
            [engine.ffmpeg_path(), "-v", "error", "-nostdin", "-i", str(path),
             "-ac", "2", "-ar", str(RATE), "-f", "s16le", "-"], capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if done.returncode or len(done.stdout) < 800:
            raise toolwork.Failed("не читаются звуки рояля")
        audio = np.frombuffer(done.stdout, np.int16).reshape(-1, 2).T.copy()
        loud = np.abs(audio[:, :RATE].astype(np.int32)).max(axis=0)
        start = int(np.argmax(loud > .03 * loud.max()))  # без тишины перед ударом
        cache[path] = audio[:, max(0, start - 60):]
    return cache[path]


def release_of(midi):
    """Сколько струна гаснет под демпфером: басы дольше, у самых верхних демпферов нет вовсе."""
    return 1.6 if midi >= 90 else float(np.interp(midi, (28, 48, 66, 89), (.42, .32, .24, .2)))


def tone(midi, seconds, velocity, bank):
    """Одна нота (2, N): удар подходящей силы из записанных, ближайший тон подтянут по высоте."""
    near = min(bank, key=lambda m: abs(m - midi))
    wanted = max(k for k, (least, _, _) in LAYERS.items() if velocity >= least)
    layer = min(bank[near], key=lambda k: abs(k - wanted))
    _, recorded, meant = LAYERS[layer]
    source = sample(bank[near][layer])
    ratio = 2 ** ((midi - near) / 12)
    tail = release_of(midi)
    length = min(int((seconds + tail) * RATE), int((source.shape[1] - 1) / ratio))
    where = np.arange(length) * ratio
    index = where.astype(int)
    part = (where - index).astype(np.float32)
    out = (source[:, index] * (1 - part) + source[:, np.minimum(index + 1, source.shape[1] - 1)] * part) / 32768
    if velocity < meant and length > 64:    # между слоями тембр меняется плавно, а не ступенькой
        edge = max(14000 * (velocity / meant) ** 2.5, 440 * 2 ** ((midi - 69) / 12) * 4)
        size = 1 << int(np.ceil(np.log2(length)))
        freq = np.fft.rfftfreq(size, 1 / RATE)
        out = np.fft.irfft(np.fft.rfft(out, size) / (1 + (freq / edge) ** 2), size)[:, :length]
    release = min(length, max(0, length - int(seconds * RATE)))
    if release:
        out[:, -release:] *= np.exp(-np.linspace(0, 6, release))
        end = min(release, 400)
        out[:, -end:] *= np.linspace(1, 0, end)     # до самого нуля: без щелчка
    if length >= int((source.shape[1] - 1) / ratio):          # запись кончилась раньше ноты: уходит плавно
        end = min(length, RATE)
        out[:, -end:] *= np.linspace(1, 0, end) ** 1.5
    fade = min(40, length)
    out[:, :fade] *= np.linspace(0, 1, fade)
    out = (out * (.45 / recorded * velocity ** 1.4)).astype(np.float32)
    knock = FOLDER / f"rel{midi - 20}.ogg"                    # клавишу отпустили: механика тоже слышна
    at = int(seconds * RATE)
    if midi < 90 and at < length and knock.exists():
        noise = sample(knock)
        size = min(noise.shape[1], length - at)
        out[:, at:at + size] += noise[:, :size].astype(np.float32) / 32768 * KNOCK * (.5 + velocity * .5)
    return out


def clock(score, live):
    """(место в такте → секунды от начала, начала тактов). live — доли длятся, как в записи."""
    even, marks, starts = 60 / score.bpm, [0.0], []
    for m in score.measures:
        starts.append(len(marks) - 1)
        spans = m.spans if live and len(m.spans) == m.beats else [even] * m.beats
        for span in spans:
            marks.append(marks[-1] + span)

    def when(index, spot):
        beat = min(starts[index] + spot / score.unit, len(marks) - 1)
        whole = min(int(beat), len(marks) - 2)
        part = beat - whole
        if score.swing and part:             # записано ровно, звучит «длинная-короткая»
            part = part * 4 / 3 if part < .5 else 2 / 3 + (part - .5) * 2 / 3
        return marks[whole] + (marks[whole + 1] - marks[whole]) * part
    return when, [marks[k] for k in starts] + [marks[-1]]


def events(score, live=None, hands=(True, True)):
    """[(секунда, длительность, midi, сила)] и начала тактов в секундах.
    live=False — ровно по метроному, как нужно для MIDI. hands — играть ли левую и правую."""
    when, starts = clock(score, score.live if live is None else live)
    out = []
    for index, m in enumerate(score.measures):
        changes = sorted(m.pedal) + [m.beats * score.unit]
        for line, hand in enumerate(m.lines):
            if not hands[line % 2]:
                continue
            for spot, note in enumerate(hand):
                if not note.pitches or note.tie_from:
                    continue
                length = sum(score.measures[i].lines[line][k].length for i, k in score.chain(index, line, spot))
                if m.pedal:     # педаль держит звук до своей смены
                    until = next((p for p in changes if p > note.start), changes[-1])
                    if score.hall < 3:           # не до смены гармонии, а на долю («чуть») или две («средне»)
                        until = min(until, note.start + score.unit * score.hall)
                    length = max(length, until - note.start)
                begin = when(index, note.start)
                seconds = (when(index, note.start + length) - begin) * (1.8 if note.fermata else .98)
                for n, (midi, _, _) in enumerate(sorted(note.pitches)):
                    late = n * .045 if note.roll else n * .004
                    loud = note.velocity
                    if score.level in (5, 6) and len(note.pitches) > 1:     # ведёт верх в правой и бас в левой
                        lead = n == (len(note.pitches) - 1 if line % 2 else 0)       # линии: левая, правая
                        loud *= 1 if lead else .8
                    out.append((begin + late, seconds, midi, loud))
    return sorted(out), starts


def touch(line):
    """Живые руки: аккорд берётся не одним щелчком, доли не под линейку. Всегда одинаково для одной пьесы."""
    out, last, k = [], None, 0
    for n, (begin, seconds, midi, loud) in enumerate(line):
        k = k + 1 if last is not None and begin - last < .002 else 0
        last = begin
        drift = ((n * 7919 + midi * 104729) % 101 / 50 - 1) * .0045
        out.append((max(0.0, begin + k * .0032 + drift), seconds, midi, loud * (1 + ((n * 31 + midi * 17) % 21 - 10) * .004)))
    return sorted(out)


def _walls(space, length=1.0):
    """Отклик помещения (2, n): отражения от стен, потом хвост, где верх гаснет раньше низа."""
    fall, _, late, early = SPACES[space]
    fall *= length
    rng = np.random.default_rng(11)
    n = int(min(4.8, fall * 1.15 + .1) * RATE)
    time = np.arange(n) / RATE
    size = 1 << int(np.ceil(np.log2(n)))
    freq = np.fft.rfftfreq(size, 1 / RATE)
    tail = np.zeros((2, n))
    for centre, share, level in ((160, 1.1, .5), (320, 1.12, .9), (640, 1.0, 1.0), (1300, .92, .95), (2600, .74, .75),
                                 (5200, .5, .5), (10400, .3, .26)):
        band = np.exp(-(np.log2(np.maximum(freq, 1) / centre) ** 2) * 2.2)
        noise = np.fft.irfft(np.fft.rfft(rng.standard_normal((2, size))) * band)[:, :n]
        noise /= noise.std()
        tail += noise * level * np.exp(-6.9 * time / (fall * share))
    start = int(late / 1000 * RATE)
    tail[:, :start] = 0
    ramp = min(n - start, int((.012 + fall * .02) * RATE))
    tail[:, start:start + ramp] *= np.linspace(0, 1, ramp) ** 1.4
    tail /= np.sqrt((tail ** 2).sum(axis=1).mean())
    for k, ms in enumerate(early):                            # отражения приходят то слева, то справа
        for side in (0, 1):
            at = int((ms + side * 1.7 * (-1) ** k) / 1000 * RATE)
            if at + 3 < n:
                tail[side, at:at + 3] += np.array((.25, .5, .25)) * .62 ** k * (1.15 if (k + side) % 2 else .8)
    return tail


def _strings():
    """Отклик открытых струн: каждая отзывается на свою высоту и её обертоны."""
    rng = np.random.default_rng(5)
    n = int(2.8 * RATE)
    time = np.arange(n) / RATE
    out = np.zeros((2, n))
    for midi in range(26, 90):
        base = 440 * 2 ** ((midi - 69) / 12)
        for part in (1, 2, 3):
            pitch = base * part * (1 + .0004 * part * part)
            if pitch > 7000:
                break
            life = np.interp(midi, (26, 60, 89), (1.15, .75, .28)) / part ** .6
            place = np.interp(midi, (26, 89), (.32, .68))     # басы левее, верх правее — как за клавишами
            for side, gain in ((0, 1 - place), (1, place)):
                out[side] += gain / part * np.exp(-time / life) * np.sin(2 * np.pi * pitch * time + rng.uniform(0, 6.28))
    out[:, :900] *= np.linspace(0, 1, 900)
    return out / np.sqrt((out ** 2).sum(axis=1).mean())


answers = {}


def answer(space=DEFAULT, pedal=False, look=None):
    """Всё, что добавляется к прямому звуку, одним откликом (2, n)."""
    look = {**PLAIN, **(look or {})}
    key = space if space in SPACES else DEFAULT, bool(pedal), look["echo"], look["length"], look["strings"] if pedal else 0
    if key not in answers:
        walls = _walls(key[0], look["length"] / 100) * SPACES[key[0]][1] * look["echo"] / 100
        size = 1 << int(np.ceil(np.log2(walls.shape[1] * 2)))
        freq = np.fft.rfftfreq(size, 1 / RATE)                # самый низ в зал не пускаем: басы остаются чёткими
        out = np.fft.irfft(np.fft.rfft(walls, size) * (freq / 150) ** 2 / (1 + (freq / 150) ** 2), size)[:, :walls.shape[1]]
        if pedal:
            strings = _strings() * STRINGS * look["strings"] / 100
            wide = np.zeros((2, max(out.shape[1], strings.shape[1])))
            wide[:, :out.shape[1]] += out
            wide[:, :strings.shape[1]] += strings
            out = wide
        while len(answers) > 6:                               # ползунок оставляет за собой много откликов
            answers.pop(next(iter(answers)))
        answers[key] = out.astype(np.float32)
    return answers[key]


class Polish:
    """Яркость и ширина поверх готового звука. Помнит прошлый кусок, поэтому годится и на ходу."""
    EDGE = 900.0                                              # ниже — тело, выше — блеск

    def __init__(self, look=None):
        self.look, self.state = {**PLAIN, **(look or {})}, None

    def __call__(self, audio):
        bright, wide = self.look["bright"] / 100, self.look["wide"] / 100
        if bright:
            from scipy.signal import lfilter
            k = 1 - np.exp(-2 * np.pi * self.EDGE / RATE)
            state = self.state if self.state is not None else np.zeros((2, 1))
            low, self.state = lfilter([k], [1, k - 1], audio, axis=1, zi=state)
            audio = low * (1 - .16 * bright) + (audio - low) * 10 ** (bright * (9 if bright < 0 else 5.5) / 20)
        if wide != 1:
            middle, side = (audio[0] + audio[1]) / 2, (audio[0] - audio[1]) / 2 * wide
            audio = np.stack([middle + side, middle - side])
        return audio.astype(np.float32)


def room(audio, space=DEFAULT, pedal=False, look=None):
    """Рояль в помещении: прямой звук и всё, что на него отозвалось."""
    tail = answer(space, pedal, look)
    out = audio.copy()
    block = 1 << 17
    size = 1 << int(np.ceil(np.log2(block + tail.shape[1])))
    spectrum = np.fft.rfft(tail, size)
    for a in range(0, audio.shape[1], block):
        piece = audio[:, a:a + block]
        wave = np.fft.irfft(np.fft.rfft(piece, size) * spectrum, size)
        stop = min(out.shape[1], a + piece.shape[1] + tail.shape[1])
        out[:, a:stop] += wave[:, :stop - a].astype(np.float32)
    return out


def press(at, up=False, loud=1.0):
    """Звук самой педали: (начало, звук (2, N))."""
    path = FOLDER / ("pedalU1.ogg" if up else "pedalD2.ogg")
    if not path.exists():
        return at, np.zeros((2, 1), np.float32)
    return at, sample(path).astype(np.float32) / 32768 * .16 * loud


def render(score, progress=lambda *_: None, cancelled=lambda: False, hands=(True, True), live=None, space=DEFAULT):
    """Score → (звук (2, N), начала тактов в секундах). live — см. events."""
    bank = available()
    if not bank:
        raise toolwork.Failed("звуки рояля не найдены")
    notes, starts = events(score, live, hands)
    notes = touch(notes)
    tail = 2.6 + min(4.0, SPACES.get(space, SPACES[DEFAULT])[0])
    out = np.zeros((2, int((starts[-1] + tail) * RATE)), np.float32)
    made = {}
    for n, (at, seconds, midi, velocity) in enumerate(notes):
        if n % 40 == 0:
            if cancelled():
                raise toolwork.Cancelled()
            progress(n / len(notes) * .9)
        key = (midi, round(seconds, 2), round(velocity, 2))
        if key not in made:
            made[key] = tone(midi, seconds, velocity, bank)
        piece = made[key]
        a = int(at * RATE)
        stop = min(out.shape[1], a + piece.shape[1])
        out[:, a:stop] += piece[:, :stop - a]
    out = room(out, space, score.hall == 3)
    peak = float(np.abs(out).max())
    if peak > 0:
        out *= .89 / peak
    progress(1.0)
    return out, starts


def loudness(audio):
    """Громкость громких мест: по ней голос и рояль ставятся рядом."""
    size = RATE // 5
    count = audio.shape[1] // size
    if not count:
        return 0.0
    power = np.square(audio[:, :count * size].reshape(2, count, size)).mean(axis=(0, 2))
    return float(np.sqrt(np.percentile(power, 85)))


def with_voice(score, voice, progress=lambda *_: None, cancelled=lambda: False, hands=(True, True), under=.75, space=DEFAULT):
    """Голос из песни и рояль вместе, по часам записи. voice — (2, N), длина как у песни."""
    played, _ = render(score, progress, cancelled, hands, True, space)
    out = np.zeros_like(voice)
    a = int(max(0.0, score.begin) * RATE)
    size = min(played.shape[1], out.shape[1] - a)
    if size > 0:
        level = loudness(played)
        out[:, a:a + size] = played[:, :size] * (loudness(voice) * under / level if level else 1)
    out += voice
    peak = float(np.abs(out).max())
    return out * (.89 / peak) if peak else out
