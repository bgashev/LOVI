"""Звук партитуры: сэмплы настоящего рояля (Salamander Grand, CC BY 3.0), сведение на numpy."""
import subprocess
from pathlib import Path

import numpy as np

from ... import engine, toolwork

RATE = 44100
FOLDER = Path(__file__).resolve().parents[2] / "piano"
SEMITONES = {"C": 0, "Ds": 3, "Fs": 6, "A": 9}
# слой — сила удара при записи: (от какой силы ноты берётся, громкость записи, сила, для которой записан)
LAYERS = {3: (0, .133, .30), 6: (.38, .269, .46), 9: (.54, .335, .62), 13: (.71, .495, .80)}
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
    fade = min(40, length)
    out[:, :fade] *= np.linspace(0, 1, fade)
    return (out * (.45 / recorded * velocity ** 1.4)).astype(np.float32)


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


def room(audio, seconds=1.5, wet=.13, seed=3):
    """Небольшой зал: ранние отражения от стен и хвост, в котором верх гаснет раньше низа."""
    rng = np.random.default_rng(seed)
    n = int(seconds * RATE)
    time = np.arange(n) / RATE
    noise = rng.standard_normal((2, n))
    dark = np.cumsum(noise, axis=1)
    dark = (dark - np.concatenate([np.zeros((2, 14)), dark[:, :-14]], axis=1)) / 14 ** .5
    tail = noise * .35 * np.exp(-time * 9) + dark * np.exp(-time * 6.9 / seconds)
    first = int(.018 * RATE)                    # прямой звук отдельно, зал чуть позже: не мутит удар
    tail[:, :first] = 0
    tail[:, first:first + 900] *= np.linspace(0, 1, 900)
    tail /= np.sqrt((tail ** 2).sum(axis=1, keepdims=True))
    for side, spots in enumerate(((.011, .023, .037), (.014, .027, .043))):
        for spot, loud in zip(spots, (.5, .36, .25)):
            tail[side, int(spot * RATE)] += loud
    # низ в зал почти не пускаем: басы остаются чёткими
    size = 1 << int(np.ceil(np.log2(2 * n)))
    freq = np.fft.rfftfreq(size, 1 / RATE)
    tail = np.fft.irfft(np.fft.rfft(tail, size) * (freq / 180) ** 2 / (1 + (freq / 180) ** 2), size)[:, :n]
    out = audio.copy()
    block = 1 << 17
    size = 1 << int(np.ceil(np.log2(block + n)))
    spectrum = np.fft.rfft(tail, size)
    for a in range(0, audio.shape[1], block):
        piece = audio[:, a:a + block]
        wave = np.fft.irfft(np.fft.rfft(piece, size) * spectrum, size)[:, :piece.shape[1] + n]
        stop = min(out.shape[1], a + wave.shape[1])
        out[:, a:stop] += wave[:, :stop - a].astype(np.float32) * wet
    return out


def render(score, progress=lambda *_: None, cancelled=lambda: False, hands=(True, True), live=None):
    """Score → (звук (2, N), начала тактов в секундах). live — см. events."""
    bank = available()
    if not bank:
        raise toolwork.Failed("звуки рояля не найдены")
    notes, starts = events(score, live, hands)
    out = np.zeros((2, int((starts[-1] + 3) * RATE)), np.float32)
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
    out = room(out)          # педаль держит струны, а не добавляет эхо: комната всегда одна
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


def with_voice(score, voice, progress=lambda *_: None, cancelled=lambda: False, hands=(True, True), under=.75):
    """Голос из песни и рояль вместе, по часам записи. voice — (2, N), длина как у песни."""
    played, _ = render(score, progress, cancelled, hands, live=True)
    out = np.zeros_like(voice)
    a = int(max(0.0, score.begin) * RATE)
    size = min(played.shape[1], out.shape[1] - a)
    if size > 0:
        level = loudness(played)
        out[:, a:a + size] = played[:, :size] * (loudness(voice) * under / level if level else 1)
    out += voice
    peak = float(np.abs(out).max())
    return out * (.89 / peak) if peak else out
