"""«Удалить голос»: из песни или видео получаются минус и голос отдельно.

Нейросеть UVR-MDX-NET Inst HQ 3 из открытого проекта Ultimate Vocal Remover (MIT).
Она работает на этом компьютере: файлы никуда не отправляются. Модель предсказывает минус,
а голос получаем вычитанием, поэтому две дорожки в сумме дают оригинал."""
import subprocess
import time
from pathlib import Path

from . import engine, store, toolwork

RATE = 44100
NAME = "UVR-MDX-NET-Inst_HQ_3.onnx"
URL = ("https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/" + NAME)
SIZE = 66759214
SHA = "317554b07fe1ea5279a77f2b1520a41ea4b93432560c4ffd08792c30fddf9adc"
# настройки спектра, на которых модель училась
FFT, HOP, BINS, FRAMES = 6144, 1024, 3072, 256
GAIN = 1.022
CHUNK = HOP * (FRAMES - 1)   # около шести секунд за один проход
TRIM = FFT // 2              # края куска модель считает хуже: выбрасываем
FADE = RATE // 2             # соседние куски плавно переходят друг в друга
PAD = TRIM + FADE
STEP = CHUNK - 2 * TRIM - FADE
QUIET = 1e-4                 # тишину нейросетью не гоняем
LIMIT = 20 * 60              # дольше не хватит памяти
FORMATS = {"mp3": ["-c:a", "libmp3lame", "-b:a", "320k"], "wav": ["-c:a", "pcm_s16le"]}
PARTS = ("минус", "голос")
_never = toolwork._never


def ready() -> bool:
    return toolwork.fetched(NAME, SIZE)


def fetch(progress=_never, cancelled=_never, opener=None):
    toolwork.download(URL, NAME, SIZE, SHA, progress, cancelled, opener)


def open_model():
    try:
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        options.enable_cpu_mem_arena = False  # иначе пик памяти заметно выше
        return onnxruntime.InferenceSession(str(store.data_dir() / "models" / NAME), options,
                                            providers=["CPUExecutionProvider"])
    except Exception as error:
        raise toolwork.Failed("нейросеть не запустилась: " + str(error)[:100]) from None


def _window():
    import numpy as np
    return (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(FFT) / FFT)).astype(np.float32)


def stft(audio):
    """(каналы, CHUNK) → комплексный спектр (каналы, FFT//2+1, FRAMES), как torch.stft."""
    import numpy as np
    padded = np.pad(audio, ((0, 0), (FFT // 2, FFT // 2)), mode="reflect")
    count = 1 + audio.shape[1] // HOP
    frames = np.lib.stride_tricks.sliding_window_view(padded, FFT, axis=1)[:, ::HOP][:, :count]
    return np.fft.rfft(frames * _window(), axis=2).astype(np.complex64).transpose(0, 2, 1)


def istft(spec, length):
    import numpy as np
    window = _window()
    frames = np.fft.irfft(spec.transpose(0, 2, 1), n=FFT, axis=2).astype(np.float32) * window
    count = frames.shape[1]
    out = np.zeros((spec.shape[0], FFT + HOP * (count - 1)), np.float32)
    weight = np.zeros(out.shape[1], np.float32)
    for i in range(count):
        out[:, i * HOP:i * HOP + FFT] += frames[:, i]
        weight[i * HOP:i * HOP + FFT] += window * window
    cut = slice(FFT // 2, FFT // 2 + length)
    return out[:, cut] / np.maximum(weight[cut], 1e-8)


def minus_of(chunk, model):
    """Минус из одного куска (2, CHUNK)."""
    import numpy as np
    spec = stft(chunk)[:, :BINS]
    data = np.stack([spec[0].real, spec[0].imag, spec[1].real, spec[1].imag])[None]
    data = data.astype(np.float32)
    data[:, :, :3] = 0  # самый низ спектра модель не слышала
    out = model.run(None, {model.get_inputs()[0].name: data})[0][0]
    full = np.zeros((2, FFT // 2 + 1, FRAMES), np.complex64)
    full[0, :BINS] = out[0] + 1j * out[1]
    full[1, :BINS] = out[2] + 1j * out[3]
    return istft(full, chunk.shape[1]) * GAIN


def spans(length):
    """Начала кусков в дорожке с полями по FADE с обеих сторон."""
    total = length + 2 * PAD
    count = 1 + max(0, -(-(total - CHUNK) // STEP))
    return [i * STEP for i in range(count)]


def separate(mix, net, progress=_never, cancelled=_never):
    """mix (2, N) → то, что вернула нейросеть, сшитое из кусков. net(кусок) → (2, CHUNK)."""
    import numpy as np
    length = mix.shape[1]
    starts = spans(length)
    size = starts[-1] + CHUNK
    padded = np.zeros((2, size), np.float32)
    padded[:, PAD:PAD + length] = mix
    out = np.zeros_like(padded)
    weight = np.zeros(size, np.float32)
    ramp = (np.arange(FADE, dtype=np.float32) + .5) / FADE
    edge = np.zeros(TRIM, np.float32)
    shape = np.concatenate([edge, ramp, np.ones(CHUNK - 2 * PAD, np.float32), ramp[::-1], edge])
    for number, start in enumerate(starts):
        if cancelled():
            raise toolwork.Cancelled()
        piece = padded[:, start:start + CHUNK]
        if np.abs(piece).max() >= QUIET:
            out[:, start:start + CHUNK] += net(piece) * shape
        weight[start:start + CHUNK] += shape
        progress((number + 1) / len(starts))
    return out[:, PAD:PAD + length] / np.maximum(weight[PAD:PAD + length], 1e-8)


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


def split(path, folder, kind="mp3", progress=_never, cancelled=_never, net=None):
    """Две дорожки рядом: [минус, голос]. progress(доля, подпись)."""
    import numpy as np
    if net is None and not ready():
        mb = round(SIZE / 1048576)
        fetch(lambda v: progress(v, f"Качаю нейросеть ({mb} МБ)"), cancelled)
    progress(0.0, "Читаю звук…")
    mix = read_audio(path)
    if mix.shape[1] > LIMIT * RATE:
        raise toolwork.Failed(f"слишком длинно: пока не больше {LIMIT // 60} минут")
    if net is None:
        model = open_model()
        net = lambda piece: minus_of(piece, model)
    began = time.monotonic()

    def report(share):
        spent = time.monotonic() - began
        note = left_text(spent / share * (1 - share)) if share > .03 else "Считаю время"
        progress(share * .98, f"{note} ·")

    progress(0.0, "Считаю время ·")
    music = separate(mix, net, report, cancelled)
    voice = mix - music
    # общий множитель, чтобы громкие места не захрипели, а дорожки остались в равновесии
    peak = max(float(np.abs(music).max()), float(np.abs(voice).max()), 1.0)
    targets = free_names(folder, Path(path).stem, kind)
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
