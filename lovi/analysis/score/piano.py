"""Звук партитуры: сэмплы настоящего рояля (Salamander Grand, CC BY 3.0), сведение на numpy."""
import subprocess
from pathlib import Path

import numpy as np

from ... import engine, toolwork

RATE = 44100
FOLDER = Path(__file__).resolve().parents[2] / "piano"
SEMITONES = {"C": 0, "Ds": 3, "Fs": 6, "A": 9}
RELEASE = .28
cache = {}


def available():
    """{midi: файл} — какие ноты записаны."""
    out = {}
    for path in FOLDER.glob("*.mp3"):
        name, octave = path.stem[:-1], path.stem[-1]
        if name in SEMITONES and octave.isdigit():
            out[SEMITONES[name] + 12 * (int(octave) + 1)] = path
    return out


def sample(midi, path):
    if midi not in cache:
        done = subprocess.run(
            [engine.ffmpeg_path(), "-v", "error", "-nostdin", "-i", str(path), "-t", "9",
             "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"], capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if done.returncode or len(done.stdout) < 800:
            raise toolwork.Failed("не читаются звуки рояля")
        audio = np.frombuffer(done.stdout, np.float32).reshape(-1, 2).T.copy()
        start = int(np.argmax(np.abs(audio).max(axis=0) > .004))  # без тишины перед ударом
        cache[midi] = audio[:, max(0, start - 40):]
    return cache[midi]


def tone(midi, seconds, velocity, bank):
    """Одна нота (2, N): ближайший записанный тон, подтянутый по высоте."""
    near = min(bank, key=lambda m: abs(m - midi))
    source = sample(near, bank[near])
    ratio = 2 ** ((midi - near) / 12)
    length = min(int((seconds + RELEASE) * RATE), int((source.shape[1] - 1) / ratio))
    where = np.arange(length) * ratio
    index = where.astype(int)
    part = where - index
    out = source[:, index] * (1 - part) + source[:, np.minimum(index + 1, source.shape[1] - 1)] * part
    if velocity < .85 and length > 64:      # тише — значит и мягче: молоточек не возбуждает верхние обертоны
        edge = max(900 * 2 ** (velocity * 5), 440 * 2 ** ((midi - 69) / 12) * 2)
        size = 1 << int(np.ceil(np.log2(length)))
        freq = np.fft.rfftfreq(size, 1 / RATE)
        out = np.fft.irfft(np.fft.rfft(out, size) / (1 + (freq / edge) ** 2), size)[:, :length]
    release = max(0, length - int(seconds * RATE))
    if release:
        out[:, -release:] *= np.exp(-np.linspace(0, 5, release))
    fade = min(48 + int(max(0, .6 - velocity) * 500), length)     # тихий удар не щёлкает
    out[:, :fade] *= np.linspace(0, 1, fade)
    return out.astype(np.float32) * velocity ** 1.4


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
                        lead = n == (0 if line % 2 else len(note.pitches) - 1)
                        loud *= 1 if lead else .8
                    out.append((begin + late, seconds, midi, loud))
    return sorted(out), starts


def room(audio, seconds=1.1, wet=.16, seed=3):
    """Лёгкий зал: свёртка с затухающим шумом."""
    rng = np.random.default_rng(seed)
    n = int(seconds * RATE)
    tail = rng.standard_normal((2, n)) * np.exp(-np.linspace(0, 7, n))
    tail = np.cumsum(tail, axis=1)
    tail -= np.concatenate([np.zeros((2, 24)), tail[:, :-24]], axis=1)   # без гула снизу
    tail /= np.sqrt((tail ** 2).sum(axis=1, keepdims=True))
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


def render(score, progress=lambda *_: None, cancelled=lambda: False, hands=(True, True)):
    """Score → (звук (2, N), начала тактов в секундах)."""
    bank = available()
    if not bank:
        raise toolwork.Failed("звуки рояля не найдены")
    notes, starts = events(score, hands=hands)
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
