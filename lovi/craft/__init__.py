"""LOVI PDF, LOVI Word и LOVI Grid (PdfCraft, WordCraft, GridCraft от ArtCraft, MIT / Apache 2.0)
и LOVI Cut (видеоредактор Concat, AGPL-3.0).

LOVI не переделывает их, а скачивает официальную сборку по кнопке, сверяет отпечаток,
открывает и управляет командной строкой. Версии и отпечатки закреплены здесь."""
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from .. import store, toolwork

MAC = sys.platform == "darwin"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SITE = "https://github.com/storytold/{repo}/releases/download/v{version}/{asset}"


def _app(key, name, hint, version, kinds, win, mac, cli):
    return {"key": key, "name": name, "hint": hint, "version": version, "kinds": kinds,
            "win": win, "mac": (mac, cli)}


APPS = {app["key"]: app for app in (
    _app("pdfcraft", "LOVI PDF", "Читать, править, соединять, защищать", "0.23.2", (".pdf",),
         ("pdfcraft-{v}-windows-x64-portable.zip", 165738879,
          "8ff837be2c27953da6e22eea943915e491352eb0c7e70440850d88712ab17f4d"),
         ("pdfcraft-{v}-macos-universal.dmg", 207670216,
          "26aefff5acf556411ba715586a4e299290466a6e45c9950c98b2806b977ac564"),
         ("pdfcraft-cli-{v}-macos-universal.zip", 103536584,
          "f071830bfe1db6511787296131abba08a6ba450a1871da2c10fe7b6377141bf4")),
    _app("wordcraft", "LOVI Word", "Документы: стили, таблицы, правки", "0.21.0",
         (".docx", ".doc", ".odt", ".rtf", ".md", ".txt", ".html", ".tex"),
         ("wordcraft-{v}-windows-x64-portable.zip", 174731870,
          "84a967c288c661a6ed08575501e33608cc975da788725a1a3fce170a714b66e0"),
         ("wordcraft-{v}-macos-universal.dmg", 352929542,
          "e08639baa1e45eed3341e4a91bab37e76b5cfbc259dd856bf2881a0264823cfa"),
         ("wordcraft-cli-{v}-macos-universal.zip", 120870652,
          "10affbdc798ba17bd5d136422ac94d460fe006fa738412f2d0fcc76b387dcfd0")),
    _app("gridcraft", "LOVI Grid", "Таблицы, формулы, диаграммы", "0.20.0",
         (".xlsx", ".xlsm", ".xls", ".csv", ".tsv", ".ods", ".xlsb"),
         ("gridcraft-{v}-windows-x64-portable.zip", 63113797,
          "947fc02b71b3b9a7ee69fa4e3f3c769427349f2e2da588a2c06bf471021563ca"),
         ("gridcraft-{v}-macos-universal.dmg", 104461070,
          "219bb77ca8dcd1a32d05db241c3ffef5dcfa263740c53dbdd44a235e4c59a098"),
         ("gridcraft-cli-{v}-macos-universal.zip", 21049868,
          "bc35bdc767ee4e058688d4c96b70946163bfb2ed5aea009af6d9521d2b14f9cd")))}

# Concat: у Windows только установщик .msi (распаковываем без установки), у macOS образ под свой чип.
# Размеры приблизительные (для полоски), отпечатки точные. Файлы он с запуска не принимает.
CUT_SITE = "https://github.com/jub0t/Concat/releases/download/v{version}/{asset}"
APPS["concat"] = {
    "key": "concat", "name": "LOVI Cut", "hint": "Монтаж: дорожки, титры, эффекты", "version": "0.2.14",
    "kinds": (), "site": CUT_SITE,
    "win": ("Concat-{v}-windows-x86_64.msi", 121 << 20,
            "796dc379ea7baba401d49c49ed2916c11162cad467463b7f9ec044d93f0a5e37"),
    "mac_arm": ("Concat-{v}-macos-arm64.dmg", 81 << 20,
                "528de446a27c7933ab1109072c708a9cbcb66bcc93cc6f6a518e2e049ae84948"),
    "mac_intel": ("Concat-{v}-macos-x86_64.dmg", 109 << 20,
                  "d7f8751ad238ad785f429d6a7213d39112826fd4358d627bc01b825dc7ca6e80")}

# что во что переводит каждая: программа, откуда, куда
CONVERTS = (
    ("wordcraft", (".docx", ".doc", ".odt", ".rtf", ".md", ".txt", ".html", ".tex"),
     ("pdf", "docx", "odt", "rtf", "md", "html", "txt")),
    ("gridcraft", (".xlsx", ".xlsm", ".xls", ".csv", ".tsv", ".ods", ".xlsb"),
     ("xlsx", "csv", "tsv", "json", "html")))


Failed, Cancelled = toolwork.Failed, toolwork.Cancelled   # фоновая работа знает именно их


def suits(path):
    """Какая из трёх открывает этот файл, или None."""
    ext = os.path.splitext(path)[1].lower()
    return next((key for key, app in APPS.items() if ext in app["kinds"]), None)


def assets(key):
    """[(имя файла, размер, отпечаток)] для этой системы."""
    app = APPS[key]
    if MAC and "mac_arm" in app:
        wanted = (app["mac_arm" if platform.machine() == "arm64" else "mac_intel"],)
    else:
        wanted = app["mac"] if MAC else (app["win"],)
    return [(name.format(v=app["version"]), size, sha) for name, size, sha in wanted]


def size(key):
    return sum(item[1] for item in assets(key))


def root():
    return Path(store.data_dir()) / "craft"


def home(key):
    return root() / f"{key}-{APPS[key]['version']}"


def program(key, cli=False):
    """Путь к установленной программе (или её командной строке) либо None."""
    base = home(key)
    if not (base / "ready").is_file():
        return None
    if MAC:
        if cli:
            found = sorted(base.rglob(f"{key}-cli"))
            return found[0] if found else None
        found = sorted(base.glob("*.app"))
        return found[0] if found else None
    name = f"{key}-cli.exe" if cli else f"{key}.exe"
    found = sorted(base.rglob(name))
    return found[0] if found else None


def installed(key):
    return program(key) is not None


def supported():
    return sys.platform in ("win32", "darwin")


def _fetch(url, target, expected, sha, progress, cancelled, opener):
    digest, done = hashlib.sha256(), 0
    try:
        with opener(url) as answer, open(target, "wb") as file:
            while True:
                if cancelled():
                    raise Cancelled()
                chunk = answer.read(1 << 18)
                if not chunk:
                    break
                file.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                progress(min(done, expected))
    except OSError as error:
        if "No space" in str(error):
            raise Failed("на диске кончилось место") from None
        raise Failed("не скачалось: проверь интернет") from None
    if digest.hexdigest() != sha:
        raise Failed("файл скачался не целиком, попробуй ещё раз")


def unpack(archive, folder):
    """Zip без выхода за свою папку."""
    folder = Path(folder).resolve()
    with zipfile.ZipFile(archive) as packed:
        for item in packed.infolist():
            target = (folder / item.filename).resolve()
            if folder != target and folder not in target.parents:
                raise Failed("в архиве подозрительные пути, ставить не буду")
        packed.extractall(folder)
        if os.name == "posix":
            for item in packed.infolist():
                if (item.external_attr >> 16) & 0o111:
                    os.chmod(folder / item.filename, 0o755)


def _mount(image, folder):
    point = tempfile.mkdtemp(prefix="lovi-dmg-")
    try:
        subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", point,
                        str(image)], check=True, capture_output=True, timeout=300)
        try:
            for found in Path(point).glob("*.app"):
                shutil.copytree(found, Path(folder) / found.name, symlinks=True)
        finally:
            subprocess.run(["hdiutil", "detach", point], capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        raise Failed("образ не открылся, попробуй ещё раз") from None
    finally:
        try:
            os.rmdir(point)
        except OSError:
            pass


def _msi(package, folder):
    """Распаковать установщик Windows в папку: без прав администратора и записей в систему."""
    try:
        subprocess.run(f'msiexec /a "{package}" /qn TARGETDIR="{folder}"', check=True, timeout=600,
                       creationflags=FLAGS)
    except (OSError, subprocess.SubprocessError):
        raise Failed("установщик не распаковался, попробуй ещё раз") from None
    for copy in Path(folder).glob("*.msi"):
        copy.unlink(missing_ok=True)


def install(key, progress=lambda share: None, cancelled=lambda: False, opener=None):
    if installed(key):
        return
    if opener is None:
        from .. import appupdate
        opener = getattr(appupdate, "_open", urllib.request.urlopen)
    final = home(key)
    root().mkdir(parents=True, exist_ok=True)
    draft = Path(tempfile.mkdtemp(prefix=f".{key}-", dir=root()))
    total, before = size(key), 0
    try:
        for name, expected, sha in assets(key):
            archive = draft / name
            url = APPS[key].get("site", SITE).format(repo=key, version=APPS[key]["version"], asset=name)
            _fetch(url, archive, expected, sha,
                   lambda done, before=before: progress((before + done) / total), cancelled, opener)
            before += expected
            if name.endswith(".dmg"):
                _mount(archive, draft)
            elif name.endswith(".msi"):
                _msi(archive, draft / "app")
            else:
                unpack(archive, draft)
            archive.unlink()
        (draft / "ready").write_text("ok", encoding="utf-8")
        shutil.rmtree(final, ignore_errors=True)
        os.replace(draft, final)
    except zipfile.BadZipFile:
        raise Failed("архив повреждён, попробуй ещё раз") from None
    finally:
        if draft.exists():
            shutil.rmtree(draft, ignore_errors=True)
    if not installed(key):
        shutil.rmtree(final, ignore_errors=True)
        raise Failed("в сборке не нашлась сама программа")


def remove(key):
    for old in root().glob(f"{key}-*"):
        shutil.rmtree(old, ignore_errors=True)
    if home(key).exists():
        raise Failed(f"{APPS[key]['name']} открыта: закрой её и повтори")


def launch(key, path=None):
    target = program(key)
    if target is None:
        raise Failed(f"{APPS[key]['name']} ещё не скачана")
    if MAC:
        command = ["open", "-a", str(target)] + ([str(path)] if path else [])
    else:
        command = [str(target)] + ([str(path)] if path else [])
    try:
        subprocess.Popen(command, cwd=str(Path(target).parent), close_fds=True)
    except OSError:
        raise Failed("программа не запустилась") from None


TOOL = {"viewpdf": "pdfcraft", "wordcraft": "wordcraft", "gridcraft": "gridcraft",
        "editor": "concat"}  # ключ инструмента


def open_files(key, files):
    """Открыть программу: с файлами (не больше пяти окон за раз) или пустую."""
    if not APPS[key]["kinds"]:   # эта файлы с запуска не берёт
        files = []
    for path in list(files)[:5] or [None]:
        launch(key, path)


def run(key, args, timeout=600):
    """Командная строка программы; вернёт то, что она напечатала."""
    tool = program(key, cli=True)
    if tool is None:
        raise Failed(f"{APPS[key]['name']} ещё не скачана: открой её в «Инструментах» и нажми «Скачать»")
    try:
        done = subprocess.run([str(tool), *map(str, args)], capture_output=True, timeout=timeout,
                              creationflags=FLAGS)
    except subprocess.TimeoutExpired:
        raise Failed("программа не ответила вовремя") from None
    except OSError:
        raise Failed("программа не запустилась") from None
    if done.returncode:
        tail = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Failed(f"{APPS[key]['name']}: " + (tail[-1][:200] if tail else "не получилось"))
    return done.stdout.decode("utf-8", "replace")


def converter(path, target):
    """Кто переведёт этот файл в нужный формат."""
    ext = os.path.splitext(path)[1].lower()
    return next((key for key, sources, targets in CONVERTS
                 if ext in sources and target in targets and ext != "." + target), None)
