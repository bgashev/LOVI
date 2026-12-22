"""«Удалить голос»: из песни или видео получаются минус и голос отдельно.

Нейросеть UVR-MDX-NET Inst HQ 3 из открытого проекта Ultimate Vocal Remover (MIT).
Она работает на этом компьютере: файлы никуда не отправляются. Модель предсказывает минус,
а голос получаем вычитанием, поэтому две дорожки в сумме дают оригинал.

«Студия» добавляет вторую нейросеть, Kim Vocal 2 из того же проекта: она ищет голос,
и минус получается усреднением двух мнений. Так чище и меньше задевает музыку, но дольше."""
import subprocess
import time
from pathlib import Path

from . import engine, store, toolwork

RATE = 44100
NAME = "UVR-MDX-NET-Inst_HQ_3.onnx"
URL = ("https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/" + NAME)
SIZE = 66759214
SHA = "317554b07fe1ea5279a77f2b1520a41ea4b93432560c4ffd08792c30fddf9adc"
# вторая нейросеть для режима «Студия»: предсказывает голос, спектр у неё свой
EXTRA = "Kim_Vocal_2.onnx"
EXTRA_URL = URL.rsplit("/", 1)[0] + "/" + EXTRA
EXTRA_SIZE = 66759214
EXTRA_SHA = "ce74ef3b6a6024ce44211a07be9cf8bc6d87728cc852a68ab34eb8e58cde9c8b"
EXTRA_FFT, EXTRA_GAIN = 7680, 1.009
# настройки спектра, на которых модель училась
FFT, HOP, BINS, FRAMES = 6144, 1024, 3072, 256
GAIN = 1.022
CHUNK = HOP * (FRAMES - 1)   # около шести секунд за один проход
TRIM = FFT // 2              # края куска модель считает хуже: выбрасываем
FADE = RATE // 2             # соседние куски плавно переходят друг в друга
PAD = TRIM + FADE
STEP = CHUNK - 2 * TRIM - FADE
SLOWER = EXTRA_FFT / FFT + 1  # во сколько раз «Студия» дольше (на глаз для прогресса)
QUIET = 1e-4                 # тишину нейросетью не гоняем
LIMIT = 20 * 60              # дольше не хватит памяти
FORMATS = {"mp3": ["-c:a", "libmp3lame", "-b:a", "320k"], "wav": ["-c:a", "pcm_s16le"]}
PARTS = ("минус", "голос")
_never = toolwork._never


def needed(studio=False):
    """Каких нейросетей ещё не хватает: [(адрес, имя, размер, отпечаток)]."""
    every = [(URL, NAME, SIZE, SHA)]
    if studio:
        every.append((EXTRA_URL, EXTRA, EXTRA_SIZE, EXTRA_SHA))
    return [item for item in every if not toolwork.fetched(item[1], item[2])]


def ready(studio=False) -> bool:
    return not needed(studio)


def fetch(progress=_never, cancelled=_never, opener=None, studio=False):
    missing = needed(studio)
    total, done = sum(item[2] for item in missing), 0
    for url, name, size, sha in missing:
        toolwork.download(url, name, size, sha,
                          lambda v, size=size, done=done: progress((done + v * size) / total),
                          cancelled, opener)
        done += size


def open_model(name=NAME):
    try:
        import onnxruntime
        from .neural import device

        def options():
            made = onnxruntime.SessionOptions()
            made.log_severity_level = 3
            made.enable_cpu_mem_arena = False  # иначе пик памяти заметно выше
            return made

        return device.Net(store.data_dir() / "models" / name, options)
    except Exception as error:
        raise toolwork.Failed("нейросеть не запустилась: " + str(error)[:100]) from None


def _window(fft=FFT):
    import numpy as np
    return (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(fft) / fft)).astype(np.float32)


def stft(audio, fft=FFT):
    """(каналы, CHUNK) → комплексный спектр (каналы, fft//2+1, FRAMES), как torch.stft."""
    import numpy as np
    padded = np.pad(audio, ((0, 0), (fft // 2, fft // 2)), mode="reflect")
    count = 1 + audio.shape[1] // HOP
    frames = np.lib.stride_tricks.sliding_window_view(padded, fft, axis=1)[:, ::HOP][:, :count]
    return np.fft.rfft(frames * _window(fft), axis=2).astype(np.complex64).transpose(0, 2, 1)


def istft(spec, length, fft=FFT):
    import numpy as np
    window = _window(fft)
    frames = np.fft.irfft(spec.transpose(0, 2, 1), n=fft, axis=2).astype(np.float32) * window
    count = frames.shape[1]
    out = np.zeros((spec.shape[0], fft + HOP * (count - 1)), np.float32)
    weight = np.zeros(out.shape[1], np.float32)
    for i in range(count):
        out[:, i * HOP:i * HOP + fft] += frames[:, i]
        weight[i * HOP:i * HOP + fft] += window * window
    cut = slice(fft // 2, fft // 2 + length)
    return out[:, cut] / np.maximum(weight[cut], 1e-8)


def _infer(chunk, model, fft, gain):
    """То, что нейросеть услышала в куске (2, CHUNK): минус или голос, смотря по модели."""
    import numpy as np
    spec = stft(chunk, fft)[:, :BINS]
    data = np.stack([spec[0].real, spec[0].imag, spec[1].real, spec[1].imag])[None]
    data = data.astype(np.float32)
    data[:, :, :3] = 0  # самый низ спектра модель не слышала
    out = model.run(None, {model.get_inputs()[0].name: data})[0][0]
    full = np.zeros((2, fft // 2 + 1, FRAMES), np.complex64)
    full[0, :BINS] = out[0] + 1j * out[1]
    full[1, :BINS] = out[2] + 1j * out[3]
    return istft(full, chunk.shape[1], fft) * gain


def minus_of(chunk, model):
    """Минус из одного куска (2, CHUNK)."""
    return _infer(chunk, model, FFT, GAIN)


def vocal_of(chunk, model):
    """Голос из куска: им пользуется «Студия»."""
    return _infer(chunk, model, EXTRA_FFT, EXTRA_GAIN)


def spans(length, fft=FFT):
    """Начала кусков в дорожке с полями по краям."""
    trim = fft // 2
    step = CHUNK - 2 * trim - FADE
    total = length + 2 * (trim + FADE)
    count = 1 + max(0, -(-(total - CHUNK) // step))
    return [i * step for i in range(count)]


def separate(mix, net, progress=_never, cancelled=_never, fft=FFT):
    """mix (2, N) → то, что вернула нейросеть, сшитое из кусков. net(кусок) → (2, CHUNK)."""
    import numpy as np
    length = mix.shape[1]
    trim, pad = fft // 2, fft // 2 + FADE
    starts = spans(length, fft)
    size = starts[-1] + CHUNK
    padded = np.zeros((2, size), np.float32)
    padded[:, pad:pad + length] = mix
    out = np.zeros_like(padded)
    weight = np.zeros(size, np.float32)
    ramp = (np.arange(FADE, dtype=np.float32) + .5) / FADE
    edge = np.zeros(trim, np.float32)
    shape = np.concatenate([edge, ramp, np.ones(CHUNK - 2 * pad, np.float32), ramp[::-1], edge])
    for number, start in enumerate(starts):
        if cancelled():
            raise toolwork.Cancelled()
        piece = padded[:, start:start + CHUNK]
        if np.abs(piece).max() >= QUIET:
            out[:, start:start + CHUNK] += net(piece) * shape
        weight[start:start + CHUNK] += shape
        progress((number + 1) / len(starts))
    return out[:, pad:pad + length] / np.maximum(weight[pad:pad + length], 1e-8)


def _ffmpeg():
    path = engine.ffmpeg_path()
    if not path:
        raise toolwork.Failed("не найден FFmpeg")
    return path


def read_audio(path):
    import numpy as np
    result = subprocess.run(
        [_ffmpeg(), "-v", "error", "-nostdin", "-i", str(path), "-vn", "-map", "0:a:0",
         "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"], capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode or len(result.stdout) < 8:
        raise toolwork.Failed("в файле нет звука или он повреждён")
    return np.frombuffer(result.stdout, np.float32).reshape(-1, 2).T.copy()


def write_audio(audio, target, kind):
    result = subprocess.run(
        [_ffmpeg(), "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-i", "-",
         *FORMATS[kind], str(target)], input=audio.T.astype("<f4").tobytes(),
        capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise toolwork.Failed("не получилось сохранить: проверь место на диске")


def free_names(folder, stem, kind):
    """Пара имён (минус, голос), которые ничего не затрут."""
    number = 1
    while True:
        tail = "" if number == 1 else f" {number}"
        pair = [Path(folder) / f"{stem} ({name}){tail}.{kind}" for name in PARTS]
        if not any(p.exists() for p in pair):
            return pair
        number += 1


def left_text(seconds):
    if seconds < 90:
        return "Ещё ≈1 мин"
    return f"Ещё ≈{round(seconds / 60)} мин"


def split(path, folder, kind="mp3", progress=_never, cancelled=_never, net=None,
          studio=False, second=None):
    """Две дорожки рядом: [минус, голос]. progress(доля, подпись).
    studio — «Студия»: две нейросети; second(кусок) — замена второй (голосовой) в тестах."""
    if net is None and not ready(studio):
        mb = round(sum(item[2] for item in needed(studio)) / 1048576)
        fetch(lambda v: progress(v, f"Качаю нейросеть ({mb} МБ)"), cancelled, studio=studio)
    progress(0.0, "Читаю звук…")
    targets = free_names(folder, Path(path).stem, kind)
    if net is None and second is None:  # счёт уходит в отдельный процесс: окно не дёргается
        from . import heavy
        from .analysis import apart
        if heavy.outside():
            try:
                return heavy.split(path, targets, kind, studio, progress, cancelled)
            except apart.Unavailable:
                pass
    return make(path, targets, kind, progress, cancelled, net, studio, second)


def make(path, targets, kind, progress=_never, cancelled=_never, net=None, studio=False,
         second=None):
    """Сам счёт: минус и голос в готовые имена targets."""
    import numpy as np
    targets = [Path(t) for t in targets]
    mix = read_audio(path)
    if mix.shape[1] > LIMIT * RATE:
        raise toolwork.Failed(f"слишком длинно: пока не больше {LIMIT // 60} минут")
    if net is None:
        model = open_model()
        net = lambda piece: minus_of(piece, model)
    weight = 1 / SLOWER if studio else 1.0  # доля первой нейросети во всей работе
    began = time.monotonic()

    def report(share):
        spent = time.monotonic() - began
        note = left_text(spent / share * (1 - share)) if share > .03 else "Считаю время"
        progress(share * .98, f"{note} ·")

    progress(0.0, "Считаю время ·")
    music = separate(mix, net, lambda v: report(v * weight), cancelled)
    if studio:  # второе мнение: всё, кроме найденного голоса
        if second is None:
            net = model = None  # первая своё отработала: память нужна второй
            other = open_model(EXTRA)
            second = lambda piece: vocal_of(piece, other)
        sung = separate(mix, second, lambda v: report(weight + v * (1 - weight)), cancelled,
                        EXTRA_FFT)
        music = (music + (mix - sung)) / 2
    voice = mix - music
    # общий множитель, чтобы громкие места не захрипели, а дорожки остались в равновесии
    peak = max(float(np.abs(music).max()), float(np.abs(voice).max()), 1.0)
    try:
        for audio, target in zip((music, voice), targets):
            if cancelled():
                raise toolwork.Cancelled()
            write_audio(audio / peak, target, kind)
    except BaseException:
        for target in targets:
            target.unlink(missing_ok=True)
        raise
    return [str(t) for t in targets]
