"""Cookies встроенного браузера в формате cookies.txt (понимают оба загрузчика)."""
import os

from .store import data_dir

# имя, страница входа, домены, cookie, который появляется только после входа
SITES = [
    ("YouTube", "https://accounts.google.com/ServiceLogin?service=youtube"
                "&continue=https%3A%2F%2Fwww.youtube.com%2F", ("youtube.com",), "LOGIN_INFO"),
    ("Instagram", "https://www.instagram.com/accounts/login/", ("instagram.com",), "sessionid"),
    ("TikTok", "https://www.tiktok.com/login", ("tiktok.com",), "sessionid"),
    ("VK", "https://m.vk.com/", ("vk.com", "vk.ru"), "remixsid"),
    ("X", "https://x.com/i/flow/login", ("x.com", "twitter.com"), "auth_token"),
    ("Facebook", "https://www.facebook.com/login/", ("facebook.com",), "c_user"),
    ("Pinterest", "https://www.pinterest.com/login/", ("pinterest.com",), "_auth"),
    ("Reddit", "https://www.reddit.com/login/", ("reddit.com",), "reddit_session"),
]
HEADER = "# Netscape HTTP Cookie File\n"


def folder():
    path = data_dir() / "browser"
    path.mkdir(parents=True, exist_ok=True)
    return path


def path():
    return folder() / "cookies.txt"


def put(jar, domain, cookie_path, name, value, secure, expires):
    cookie_path = cookie_path or "/"
    if not domain or any(c in domain + cookie_path + name + value for c in "\t\r\n"):
        return
    jar[(domain, cookie_path, name)] = (value, bool(secure), max(0, int(expires)))


def load() -> dict:
    jar = {}
    try:
        text = path().read_text(encoding="utf-8")
    except (OSError, ValueError):
        return jar
    for line in text.split("\n"):
        parts = line.split("\t")
        if len(parts) == 7 and parts[4].isdigit():
            domain, _, cookie_path, secure, expires, name, value = parts
            put(jar, domain, cookie_path, name, value, secure == "TRUE", expires)
    return jar


def save(jar):
    lines = [HEADER]
    for (domain, cookie_path, name), (value, secure, expires) in sorted(jar.items()):
        lines.append("\t".join((domain, "TRUE" if domain.startswith(".") else "FALSE", cookie_path,
                                "TRUE" if secure else "FALSE", str(expires), name, value)) + "\n")
    target = path()
    tmp = target.with_suffix(".tmp")
    tmp.write_text("".join(lines), encoding="utf-8", newline="\n")
    os.chmod(tmp, 0o600)
    tmp.replace(target)


def logged_in(jar) -> list:
    done = []
    for title, _, domains, key in SITES:
        for (domain, _, name), (value, _, _) in jar.items():
            host = domain.lstrip(".")
            if (name == key and value not in ("", "0", '""')
                    and any(host == d or host.endswith("." + d) for d in domains)):
                done.append(title)
                break
    return done


def wipe():
    """Удаляет сохранённые куки и их временные копии."""
    for file in [path(), *data_dir().glob("cookies-*.txt")]:
        try:
            file.unlink()
        except OSError:
            pass
